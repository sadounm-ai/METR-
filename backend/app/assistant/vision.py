"""Lecture d'un plan scanné par un modèle de vision (action explicite de l'utilisateur, LLM_ENABLED requis).

Envoie l'image réduite du plan (recadrée sur le dessin) et reçoit, en sortie structurée, les noms des pièces avec
leur position et l'échelle écrite. Ces textes complètent l'OCR ; la géométrie reste calculée localement.
"""
from __future__ import annotations

import base64
import hashlib
import io
import json
import time
from pathlib import Path

from PIL import Image, ImageOps

from app.assistant.llm import ErreurLLM
from app.core.config import Settings

COTE_MAX_PX = 1568
SCHEMA = {
    "type": "object",
    "properties": {
        "echelle": {"type": ["string", "null"], "description": "Échelle écrite sur le plan, ex. « 1/50 », sinon null"},
        "pieces": {"type": "array", "items": {
            "type": "object",
            "properties": {"nom": {"type": "string"}, "x": {"type": "number"}, "y": {"type": "number"},
                           "surface_affichee": {"type": ["string", "null"]}},
            "required": ["nom", "x", "y", "surface_affichee"], "additionalProperties": False}},
    },
    "required": ["echelle", "pieces"], "additionalProperties": False,
}
CONSIGNE = ("Voici un plan d'architecte scanné. Relève uniquement ce qui est écrit : pour chaque étiquette de pièce, "
            "son nom exact et la position de son centre en fraction de la largeur (x) et de la hauteur (y) de "
            "l'image (0 en haut à gauche), et la surface écrite à côté si elle existe ; puis l'échelle écrite "
            "(cartouche). N'invente rien : si un texte est illisible, ne le mets pas.")


def preparer_image(chemin_png: Path) -> tuple[bytes, tuple[int, int, int, int], tuple[int, int]]:
    """Image recadrée sur le dessin et réduite ; renvoie (PNG, cadre dans l'image d'origine, taille d'origine)."""
    with Image.open(chemin_png) as im:
        gris = im.convert("L")
        cadre = ImageOps.invert(gris).point(lambda v: 255 if v > 60 else 0).getbbox() or (0, 0, *gris.size)
        x0, y0, x1, y1 = cadre
        marge = 10
        cadre = (max(0, x0 - marge), max(0, y0 - marge), min(gris.width, x1 + marge), min(gris.height, y1 + marge))
        crop = gris.crop(cadre)
        crop.thumbnail((COTE_MAX_PX, COTE_MAX_PX))
        tampon = io.BytesIO()
        crop.save(tampon, format="PNG", optimize=True)
        return tampon.getvalue(), cadre, gris.size


def lire_plan(cfg: Settings, png: bytes, client=None) -> tuple[dict, dict]:
    """Renvoie (résultat, consommation). Cache sur disque par empreinte de l'image et du modèle."""
    if not cfg.llm_enabled:
        raise ErreurLLM("Assistant IA désactivé (LLM_ENABLED=false) : aucune image n'est envoyée")
    fournisseur = (cfg.llm_provider or "anthropic").lower()
    modele = cfg.ollama_model if fournisseur == "ollama" else (cfg.llm_model or "claude-opus-5-5")
    empreinte = hashlib.sha256(png + f"{fournisseur}|{modele}|{CONSIGNE}".encode()).hexdigest()
    cache = cfg.data_dir / "cache" / "llm" / f"vision_{empreinte}.json"
    if cache.exists():
        return json.loads(cache.read_text(encoding="utf-8")), {"fournisseur": fournisseur, "modele": modele,
                                                                "empreinte": empreinte, "depuis_cache": True}
    debut = time.perf_counter()
    b64 = base64.standard_b64encode(png).decode()
    if fournisseur == "ollama":
        import httpx
        try:
            r = httpx.post(f"{cfg.ollama_url or 'http://localhost:11434'}/api/chat", timeout=600, json={
                "model": modele, "stream": False, "format": SCHEMA,
                "messages": [{"role": "user", "content": CONSIGNE, "images": [b64]}]})
            r.raise_for_status()
        except httpx.HTTPError as exc:
            raise ErreurLLM(f"Ollama injoignable ou en erreur : {exc}") from exc
        d = r.json()
        resultat = json.loads(d["message"]["content"])
        conso = {"jetons_entree": d.get("prompt_eval_count", 0), "jetons_sortie": d.get("eval_count", 0)}
    else:
        import anthropic
        client = client or (anthropic.Anthropic(api_key=cfg.anthropic_api_key) if cfg.anthropic_api_key
                            else anthropic.Anthropic())
        try:
            rep = client.beta.messages.create(
                model=modele, max_tokens=16000, thinking={"type": "adaptive"},
                output_config={"effort": cfg.llm_effort or "medium",
                               "format": {"type": "json_schema", "schema": SCHEMA}},
                betas=["server-side-fallback-2026-07-01"], fallbacks="default",
                messages=[{"role": "user", "content": [
                    {"type": "image", "source": {"type": "base64", "media_type": "image/png", "data": b64}},
                    {"type": "text", "text": CONSIGNE}]}])
        except anthropic.APIError as exc:
            raise ErreurLLM(f"Erreur de l'API Anthropic : {exc}") from exc
        if rep.stop_reason == "refusal":
            raise ErreurLLM("Le modèle a décliné la lecture de ce plan")
        if rep.stop_reason == "max_tokens":
            raise ErreurLLM("Réponse tronquée : plan trop chargé")
        texte = next(b.text for b in rep.content if b.type == "text")
        resultat = json.loads(texte)
        conso = {"jetons_entree": rep.usage.input_tokens or 0, "jetons_sortie": rep.usage.output_tokens or 0}
    cache.parent.mkdir(parents=True, exist_ok=True)
    cache.write_text(json.dumps(resultat, ensure_ascii=False), encoding="utf-8")
    return resultat, conso | {"fournisseur": fournisseur, "modele": modele, "empreinte": empreinte,
                             "depuis_cache": False, "duree_s": round(time.perf_counter() - debut, 3)}


def textes_depuis_vision(resultat: dict, cadre, taille, largeur_pt: float, hauteur_pt: float) -> list[dict]:
    """Convertit la réponse en textes du plan (repère de page en points)."""
    x0, y0, x1, y1 = cadre
    l_img, h_img = taille
    kx, ky = largeur_pt / l_img, hauteur_pt / h_img
    textes = []
    for p in resultat.get("pieces", []):
        if not p.get("nom") or not (0 <= p.get("x", -1) <= 1 and 0 <= p.get("y", -1) <= 1):
            continue
        cx = (x0 + p["x"] * (x1 - x0)) * kx
        cy = (y0 + p["y"] * (y1 - y0)) * ky
        taille_pt = 8.0
        textes.append({"texte": p["nom"], "x0": cx - 20, "y0": cy - taille_pt / 2, "x1": cx + 20,
                       "y1": cy + taille_pt / 2, "taille": taille_pt, "angle": 0.0})
        if p.get("surface_affichee"):
            textes.append({"texte": p["surface_affichee"], "x0": cx - 15, "y0": cy + taille_pt, "x1": cx + 15,
                           "y1": cy + 2 * taille_pt, "taille": 6.0, "angle": 0.0})
    if resultat.get("echelle"):
        textes.append({"texte": f"Échelle {resultat['echelle']}", "x0": 0, "y0": 0, "x1": 60, "y1": 8, "taille": 8.0,
                       "angle": 0.0})
    return textes
