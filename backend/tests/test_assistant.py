"""Assistant : outils, journal, garde LLM_ENABLED, cache, adaptateurs (sans aucun appel réseau)."""
import json
from types import SimpleNamespace

import httpx
import pytest

from app.assistant import llm, service
from app.assistant.llm import AdaptateurAnthropic, AdaptateurEnCache, AdaptateurOllama, ReponseLLM
from app.assistant.outils import DEFINITIONS, NOMS


class FauxLLM(llm.Adaptateur):
    fournisseur, modele = "faux", "faux-1"

    def __init__(self, script):
        self.script, self.requetes = list(script), []

    def appeler(self, systeme, messages, outils):
        self.requetes.append(json.loads(json.dumps(messages, default=str)))
        etape = self.script.pop(0)
        return etape(messages) if callable(etape) else etape


def appel(nom, **entree):
    return {"id": f"t_{nom}", "nom": nom, "entree": entree}


@pytest.fixture()
def app_llm(tmp_path, monkeypatch):
    """Application avec LLM_ENABLED=true et un faux adaptateur injecté."""
    from fastapi.testclient import TestClient

    from app.core.config import Settings
    from app.main import creer_app
    from pathlib import Path
    RACINE = Path(__file__).resolve().parents[2]
    cfg = Settings(data_dir=tmp_path, database_url=f"sqlite:///{(tmp_path / 'a.db').as_posix()}",
                   rules_dir=RACINE / "rules", llm_enabled=True, llm_model="claude-opus-5-5")
    etat = {}
    monkeypatch.setattr(service, "construire", lambda c: etat["llm"])
    with TestClient(creer_app(cfg)) as c:
        yield c, etat


def preparer(client, ifc, dpgf):
    pid = client.post("/api/projets", json={"nom": "Assistant", "lots": ["peinture"]}).json()["id"]
    for chemin in (ifc, dpgf):
        with open(chemin, "rb") as fh:
            client.post(f"/api/projets/{pid}/fichiers", files=[("fichiers", (chemin.name, fh.read(), "x"))])
    client.post(f"/api/projets/{pid}/metre/calculer")
    return pid


def test_definitions_strictes():
    assert NOMS == ["lire_metre", "modifier_parametre", "poser_question", "proposer_rattachement", "relancer_calcul"]
    for d in DEFINITIONS:
        assert d["strict"] is True and d["input_schema"]["additionalProperties"] is False
        assert set(d["input_schema"]["required"]) == set(d["input_schema"]["properties"])


def test_conversation_outils_et_journal(app_llm, ifc_exemple, dpgf_exemples):
    client, etat = app_llm
    pid = preparer(client, ifc_exemple, dpgf_exemples[0] / "dpgf_peinture_moe.xlsx")
    cellier = next(l for l in client.get(f"/api/projets/{pid}/metre").json() if l["piece_nom"] == "Cellier")

    def lire_puis_modifier(messages):
        resultat = json.loads(messages[-1]["resultats"][0]["contenu"])
        assert resultat["lignes"] and all("Cellier" in l["piece"] for l in resultat["lignes"])
        return ReponseLLM("", [appel("modifier_parametre", objet="piece", id=cellier["piece_id"], champ="hsp",
                                     valeur="2,40")], "outils")

    etat["llm"] = FauxLLM([
        ReponseLLM("Je regarde.", [appel("lire_metre", rubrique="lignes", piece="Cellier", ouvrage="")], "outils"),
        lire_puis_modifier,
        ReponseLLM("", [appel("poser_question", objet=f"piece:{cellier['piece_id']}:type",
                              question="Le cellier reçoit-il une machine à laver ?", valeur_proposee="humide"),
                        appel("proposer_rattachement", regle_code="peinture.murs.seches", article_code="09.1.1",
                              justification="test"),
                        appel("modifier_parametre", objet="piece", id=999999, champ="hsp", valeur="2,5")], "outils"),
        ReponseLLM("", [appel("relancer_calcul")], "outils"),
        ReponseLLM("HSP du cellier passée à 2,40 m ; murs : 12,01 m².", [], "fin"),
    ])
    r = client.post(f"/api/projets/{pid}/assistant/messages", json={"texte": "Mets la HSP du cellier à 2,40 m"})
    assert r.status_code == 200, r.text
    roles = [m["role"] for m in r.json()]
    assert roles == ["utilisateur"] + ["outil"] * 6 + ["assistant"]
    assert r.json()[-1]["contenu"].startswith("HSP du cellier")
    # le contexte envoyé est un résumé, pas un fichier
    premiere = etat["llm"].requetes[0][-1]["texte"]
    assert premiere.startswith("[Contexte] Projet « Assistant »") and len(premiere) < 1000
    # effets : HSP modifiée et recalculée, question posée, rattachement seulement proposé
    cellier2 = next(l for l in client.get(f"/api/projets/{pid}/metre").json()
                    if l["piece_nom"] == "Cellier" and l["regle_code"] == "peinture.murs.seches")
    assert cellier2["quantite"] == pytest.approx(5.6 * 2.4 - 1.428)
    assert any(q["question"].startswith("Le cellier reçoit") for q in client.get(f"/api/projets/{pid}/questions").json())
    rats = {x["regle_code"]: x for x in client.get(f"/api/projets/{pid}/rattachements").json()}
    assert rats["peinture.murs.seches"]["statut"] == "proposé" and rats["peinture.murs.seches"]["acteur"] == "assistant"
    # erreur d'outil renvoyée au modèle, pas d'exception
    erreur = next(m for m in r.json() if m["role"] == "outil" and m["details"]["erreur"])
    assert "introuvable" in erreur["details"]["resultat"]["erreur"]
    # recette : chaque action de l'assistant est dans le journal
    journal = client.get(f"/api/projets/{pid}/journal").json()
    actions_assistant = [j["action"] for j in journal if j["acteur"] == "assistant"]
    for nom in ["lire_metre", "modifier_parametre", "poser_question", "proposer_rattachement", "relancer_calcul"]:
        assert f"outil {nom}" in actions_assistant, nom
    assert actions_assistant.count("outil modifier_parametre") == 2
    assert "réponse de l'assistant" in actions_assistant
    conso = client.get(f"/api/projets/{pid}/assistant/appels").json()
    assert conso["appels"] == 5 and conso["reponses_depuis_cache"] == 0


def test_assistant_ne_valide_pas(app_llm, ifc_exemple, dpgf_exemples):
    client, etat = app_llm
    pid = preparer(client, ifc_exemple, dpgf_exemples[0] / "dpgf_peinture_moe.xlsx")
    client.post(f"/api/projets/{pid}/rattachements/peinture.murs.seches/valider", json={})
    etat["llm"] = FauxLLM([ReponseLLM("", [appel("proposer_rattachement", regle_code="peinture.murs.seches",
                                                  article_code="09.1.1", justification="x")], "outils"),
                           ReponseLLM("Fait.", [], "fin")])
    client.post(f"/api/projets/{pid}/assistant/messages", json={"texte": "Rattache les murs au lessivage"})
    rats = {x["regle_code"]: x for x in client.get(f"/api/projets/{pid}/rattachements").json()}
    assert rats["peinture.murs.seches"]["statut"] == "validé" and rats["peinture.murs.seches"]["article"]["code"] == "09.2.1"


def test_garde_llm_desactive(client, monkeypatch):
    monkeypatch.setattr(service, "construire", lambda c: pytest.fail("aucun adaptateur ne doit être construit"))
    pid = client.post("/api/projets", json={"nom": "Hors ligne"}).json()["id"]
    r = client.post(f"/api/projets/{pid}/assistant/messages", json={"texte": "bonjour"})
    assert r.status_code == 409 and "LLM_ENABLED" in r.json()["detail"]
    with pytest.raises(llm.ErreurLLM):
        llm.construire(client.app.state.settings)
    assert client.post(f"/api/projets/{pid}/assistant/action", json={"action": "resume"}).status_code == 200


def test_cache_par_empreinte(tmp_path):
    interne = FauxLLM([ReponseLLM("Réponse", [], "fin", jetons_entree=100, jetons_sortie=20)])
    a = AdaptateurEnCache(interne, tmp_path)
    r1 = a.appeler("sys", [{"role": "user", "texte": "q"}], DEFINITIONS)
    r2 = a.appeler("sys", [{"role": "user", "texte": "q"}], DEFINITIONS)
    assert len(interne.requetes) == 1 and not r1.depuis_cache and r2.depuis_cache and r2.texte == "Réponse"
    assert r2.jetons_entree == 0


def test_adaptateur_anthropic_requete(monkeypatch):
    capture = {}

    class Bloc(SimpleNamespace):
        def to_dict(self):
            return dict(self.__dict__)

    def create(**kw):
        capture.update(kw)
        return SimpleNamespace(
            content=[Bloc(type="text", text="Je lis."),
                     Bloc(type="tool_use", id="toolu_1", name="lire_metre",
                          input={"rubrique": "resume", "piece": "", "ouvrage": ""})],
            stop_reason="tool_use", stop_details=None, model="claude-opus-5-5",
            usage=SimpleNamespace(input_tokens=1200, output_tokens=40, cache_read_input_tokens=900))

    faux_client = SimpleNamespace(beta=SimpleNamespace(messages=SimpleNamespace(create=create)))
    from app.core.config import Settings
    cfg = Settings(data_dir=None, database_url="", rules_dir=None, llm_enabled=True, llm_model="claude-opus-5-5")
    a = AdaptateurAnthropic(cfg, client=faux_client)
    messages = [{"role": "user", "texte": "Résume"},
                {"role": "assistant", "texte": "", "natif": [{"type": "tool_use", "id": "toolu_0", "name": "lire_metre",
                                                             "input": {}}]},
                {"role": "outils", "resultats": [{"id": "toolu_0", "nom": "lire_metre", "contenu": "{}", "erreur": False}]}]
    r = a.appeler(service.SYSTEME, messages, DEFINITIONS)
    assert capture["model"] == "claude-opus-5-5" and capture["thinking"] == {"type": "adaptive"}
    assert capture["output_config"] == {"effort": "medium"} and capture["cache_control"] == {"type": "ephemeral"}
    assert capture["fallbacks"] == "default" and capture["betas"] == ["server-side-fallback-2026-07-01"]
    assert all(t["strict"] for t in capture["tools"])
    assert capture["messages"][2]["content"][0] == {"type": "tool_result", "tool_use_id": "toolu_0", "content": "{}",
                                                    "is_error": False}
    assert capture["messages"][1]["content"][0]["id"] == "toolu_0"  # contenu natif renvoyé tel quel
    assert r.arret == "outils" and r.appels[0]["nom"] == "lire_metre" and r.jetons_cache_lus == 900
    assert r.natif[1]["type"] == "tool_use"


def test_adaptateur_ollama():
    vu = {}

    def repondre(req: httpx.Request):
        vu.update(json.loads(req.content))
        return httpx.Response(200, json={"message": {"role": "assistant", "content": "",
                                                     "tool_calls": [{"function": {"name": "relancer_calcul",
                                                                                  "arguments": {}}}]},
                                         "prompt_eval_count": 300, "eval_count": 12})
    from app.core.config import Settings
    cfg = Settings(data_dir=None, database_url="", rules_dir=None, llm_enabled=True, llm_provider="ollama",
                   ollama_model="qwen-test", ollama_url="http://local")
    a = AdaptateurOllama(cfg, transport=httpx.MockTransport(repondre))
    r = a.appeler("sys", [{"role": "user", "texte": "Recalcule"}], DEFINITIONS)
    assert vu["model"] == "qwen-test" and vu["messages"][0] == {"role": "system", "content": "sys"}
    assert vu["tools"][0]["function"]["name"] == "lire_metre"
    assert r.arret == "outils" and r.appels[0]["nom"] == "relancer_calcul" and r.jetons_entree == 300
