"""Adaptateurs de modèle de langage : Anthropic (Messages API, tool use), Ollama (local), et cache par empreinte.

Format de conversation neutre, converti par chaque adaptateur :
  {"role": "user", "texte": str}
  {"role": "assistant", "texte": str, "appels": [{"id", "nom", "entree"}], "natif": <contenu brut du fournisseur>}
  {"role": "outils", "resultats": [{"id", "nom", "contenu": str, "erreur": bool}]}
Aucun adaptateur n'est construit si LLM_ENABLED est faux (voir service.py).
"""
from __future__ import annotations

import hashlib
import json
import time
import uuid
from dataclasses import asdict, dataclass, field
from pathlib import Path

from app.core.config import Settings


class ErreurLLM(RuntimeError):
    pass


@dataclass
class ReponseLLM:
    texte: str
    appels: list[dict]
    arret: str  # fin, outils, refus, limite, pause
    natif: object = None
    jetons_entree: int = 0
    jetons_sortie: int = 0
    jetons_cache_lus: int = 0
    modele: str = ""
    depuis_cache: bool = False
    infos: dict = field(default_factory=dict)


class Adaptateur:
    fournisseur = "?"
    modele = ""

    def appeler(self, systeme: str, messages: list[dict], outils: list[dict]) -> ReponseLLM:  # pragma: no cover
        raise NotImplementedError


# --- Anthropic ------------------------------------------------------------------------------------------------
class AdaptateurAnthropic(Adaptateur):
    fournisseur = "anthropic"
    REPLI_BETA = "server-side-fallback-2026-07-01"

    def __init__(self, cfg: Settings, client=None):
        import anthropic
        self.modele = cfg.llm_model or "claude-opus-5-5"
        self.effort = cfg.llm_effort or "medium"
        # Sans clé dans .env, le SDK cherche lui-même ses identifiants (variables d'environnement, profil `ant`).
        self.client = client or (anthropic.Anthropic(api_key=cfg.anthropic_api_key) if cfg.anthropic_api_key
                                 else anthropic.Anthropic())

    @staticmethod
    def _messages(messages: list[dict]) -> list[dict]:
        out = []
        for m in messages:
            if m["role"] == "user":
                out.append({"role": "user", "content": m["texte"]})
            elif m["role"] == "assistant":
                # contenu renvoyé tel quel (blocs de réflexion compris), comme l'exige l'API
                out.append({"role": "assistant", "content": m.get("natif") or m["texte"]})
            else:
                out.append({"role": "user", "content": [
                    {"type": "tool_result", "tool_use_id": r["id"], "content": r["contenu"], "is_error": r["erreur"]}
                    for r in m["resultats"]]})
        return out

    def appeler(self, systeme: str, messages: list[dict], outils: list[dict]) -> ReponseLLM:
        import anthropic
        try:
            rep = self.client.beta.messages.create(
                model=self.modele, max_tokens=16000, system=systeme, tools=outils,
                messages=self._messages(messages), thinking={"type": "adaptive"},
                output_config={"effort": self.effort}, cache_control={"type": "ephemeral"},
                betas=[self.REPLI_BETA], fallbacks="default")
        except anthropic.AuthenticationError as exc:
            raise ErreurLLM("Clé API Anthropic absente ou invalide (ANTHROPIC_API_KEY dans .env)") from exc
        except anthropic.RateLimitError as exc:
            raise ErreurLLM("Limite de débit de l'API atteinte : réessayez dans un instant") from exc
        except anthropic.APIConnectionError as exc:
            raise ErreurLLM("API Anthropic injoignable (connexion réseau ?)") from exc
        except anthropic.APIStatusError as exc:
            raise ErreurLLM(f"Erreur de l'API Anthropic ({exc.status_code}) : {exc.message}") from exc
        texte = "".join(b.text for b in rep.content if b.type == "text")
        appels = [{"id": b.id, "nom": b.name, "entree": b.input} for b in rep.content if b.type == "tool_use"]
        arret = {"end_turn": "fin", "tool_use": "outils", "refusal": "refus", "max_tokens": "limite",
                 "pause_turn": "pause"}.get(rep.stop_reason, rep.stop_reason or "fin")
        infos = {}
        if rep.stop_reason == "refusal" and getattr(rep, "stop_details", None):
            infos["refus"] = getattr(rep.stop_details, "category", None)
        u = rep.usage
        return ReponseLLM(texte, appels, arret, natif=[b.to_dict() for b in rep.content],
                          jetons_entree=u.input_tokens or 0, jetons_sortie=u.output_tokens or 0,
                          jetons_cache_lus=getattr(u, "cache_read_input_tokens", 0) or 0, modele=rep.model, infos=infos)


# --- Ollama ---------------------------------------------------------------------------------------------------
class AdaptateurOllama(Adaptateur):
    """Modèle local servi par Ollama (API /api/chat avec outils) : rien ne quitte le poste."""
    fournisseur = "ollama"

    def __init__(self, cfg: Settings, transport=None):
        import httpx
        if not cfg.ollama_model:
            raise ErreurLLM("OLLAMA_MODEL n'est pas renseigné dans .env")
        self.modele = cfg.ollama_model
        self.http = httpx.Client(base_url=cfg.ollama_url or "http://localhost:11434", timeout=300, transport=transport)

    def appeler(self, systeme: str, messages: list[dict], outils: list[dict]) -> ReponseLLM:
        import httpx
        msgs = [{"role": "system", "content": systeme}]
        for m in messages:
            if m["role"] == "user":
                msgs.append({"role": "user", "content": m["texte"]})
            elif m["role"] == "assistant":
                msgs.append({"role": "assistant", "content": m["texte"],
                             "tool_calls": [{"function": {"name": a["nom"], "arguments": a["entree"]}}
                                            for a in m.get("appels", [])]})
            else:
                msgs += [{"role": "tool", "content": r["contenu"], "tool_name": r["nom"]} for r in m["resultats"]]
        corps = {"model": self.modele, "messages": msgs, "stream": False,
                 "tools": [{"type": "function", "function": {"name": o["name"], "description": o["description"],
                                                             "parameters": o["input_schema"]}} for o in outils]}
        try:
            r = self.http.post("/api/chat", json=corps)
            r.raise_for_status()
        except httpx.HTTPError as exc:
            raise ErreurLLM(f"Ollama injoignable ou en erreur : {exc}") from exc
        d = r.json()
        msg = d.get("message", {})
        appels = [{"id": f"ollama_{uuid.uuid4().hex[:8]}", "nom": c["function"]["name"],
                   "entree": c["function"].get("arguments") or {}} for c in msg.get("tool_calls") or []]
        return ReponseLLM(msg.get("content", ""), appels, "outils" if appels else "fin", natif=None,
                          jetons_entree=d.get("prompt_eval_count", 0), jetons_sortie=d.get("eval_count", 0),
                          modele=self.modele)


# --- Cache ----------------------------------------------------------------------------------------------------
class AdaptateurEnCache(Adaptateur):
    """Réponses mises en cache sur disque par empreinte de la requête (fournisseur, modèle, prompt, outils)."""

    def __init__(self, interne: Adaptateur, dossier: Path):
        self.interne, self.dossier = interne, dossier
        self.fournisseur, self.modele = interne.fournisseur, interne.modele
        self.derniere_empreinte = ""

    def empreinte(self, systeme, messages, outils) -> str:
        brut = json.dumps({"f": self.fournisseur, "m": self.modele, "s": systeme, "msg": messages, "o": outils},
                          sort_keys=True, ensure_ascii=False, default=str)
        return hashlib.sha256(brut.encode()).hexdigest()

    def appeler(self, systeme, messages, outils) -> ReponseLLM:
        e = self.empreinte(systeme, messages, outils)
        self.derniere_empreinte = e
        chemin = self.dossier / f"{e}.json"
        if chemin.exists():
            r = ReponseLLM(**json.loads(chemin.read_text(encoding="utf-8")))
            r.depuis_cache, r.jetons_entree, r.jetons_sortie, r.jetons_cache_lus = True, 0, 0, 0
            return r
        r = self.interne.appeler(systeme, messages, outils)
        if r.arret in ("fin", "outils"):  # on ne met pas en cache un refus ou une réponse tronquée
            self.dossier.mkdir(parents=True, exist_ok=True)
            chemin.write_text(json.dumps(asdict(r), ensure_ascii=False, default=str), encoding="utf-8")
        return r


def construire(cfg: Settings) -> Adaptateur:
    if not cfg.llm_enabled:
        raise ErreurLLM("Assistant IA désactivé (LLM_ENABLED=false) : aucun appel n'est fait")
    fournisseur = (cfg.llm_provider or "anthropic").lower()
    interne = AdaptateurOllama(cfg) if fournisseur == "ollama" else AdaptateurAnthropic(cfg)
    return AdaptateurEnCache(interne, cfg.data_dir / "cache" / "llm")


def chronometre():
    debut = time.perf_counter()
    return lambda: round(time.perf_counter() - debut, 3)
