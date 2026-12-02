"""Lot 5 : DXF/DWG, plans scannés, lecture par vision (sans réseau)."""
import json
import stat
import sys
from pathlib import Path
from types import SimpleNamespace

import ezdxf
import pytest

RACINE = Path(__file__).resolve().parents[2]
for d in ("dxf", "scans", "pdf"):
    sys.path.insert(0, str(RACINE / "samples" / d))


def importer(client, pid, chemin):
    with open(chemin, "rb") as fh:
        r = client.post(f"/api/projets/{pid}/fichiers", data={"niveau": "RDC"},
                        files=[("fichiers", (chemin.name, fh.read(), "application/octet-stream"))])
    assert r.status_code == 200, r.text
    return r.json()["importes"][0]


@pytest.fixture(scope="module")
def dxf(tmp_path_factory):
    import generer_dxf_exemple
    return generer_dxf_exemple.generer(tmp_path_factory.mktemp("dxf") / "logement_T3.dxf")


def test_lecteur_dxf(dxf, catalogue):
    from app.importers.dxf.lecteur import lire_dxf
    r = lire_dxf(dxf, catalogue.commun.detection_plan)
    assert r.unite == "mm" and r.unite_confiance == "vert"
    assert r.calques_murs == ["A-MURS"] and "MOBILIER" in r.calques
    assert len(r.prim.courbes) == 7  # arcs des 7 blocs de portes éclatés
    assert any(t.texte == "Chambre 1" for t in r.prim.textes)


def test_import_dxf_api(client, dxf):
    pid = client.post("/api/projets", json={"nom": "DXF", "lots": ["peinture"]}).json()["id"]
    f = importer(client, pid, dxf)
    page = f["pages"][0]
    assert f["type"] == "dxf" and page["infos"]["nature"] == "dxf"
    geo = client.get(f"/api/pages/{page['id']}/geometries").json()
    surfaces = {p["nom"]: p["surface"] for p in geo["pieces"]}
    assert surfaces["Chambre 1"] == pytest.approx(14.40, abs=1e-3) and surfaces["Séjour"] == pytest.approx(30.14, abs=1e-3)
    assert len(geo["ouvertures"]) == 14
    img = client.get(f"/api/pages/{page['id']}/image?zoom=0.5")
    assert img.status_code == 200 and img.content[:4] == b"\x89PNG"


def test_dxf_calques_a_choisir(client, tmp_path):
    doc = ezdxf.new()
    doc.header["$INSUNITS"] = 6  # mètres
    msp = doc.modelspace()
    for x0, y0, x1, y1 in [(-0.2, -0.2, 4.2, 0), (-0.2, 3, 4.2, 3.2), (-0.2, 0, 0, 3), (4, 0, 4.2, 3)]:
        msp.add_lwpolyline([(x0, y0), (x1, y0), (x1, y1), (x0, y1)], close=True, dxfattribs={"layer": "TRAIT-EPAIS"})
    msp.add_text("Bureau", height=0.2, dxfattribs={"layer": "TXT"}).set_placement((2, 1.5))
    chemin = tmp_path / "anonyme.dxf"
    doc.saveas(chemin)
    pid = client.post("/api/projets", json={"nom": "Calques"}).json()["id"]
    page = importer(client, pid, chemin)["pages"][0]
    assert page["statut_detection"] == "calques à choisir"
    q = next(q for q in client.get(f"/api/projets/{pid}/questions").json() if q["objet"].endswith(":calques"))
    assert "TRAIT-EPAIS" in q["question"]
    assert client.post(f"/api/questions/{q['id']}/repondre", json={"valeur": "INCONNU"}).status_code == 422
    assert client.post(f"/api/questions/{q['id']}/repondre", json={"valeur": "TRAIT-EPAIS"}).status_code == 200
    (bureau,) = client.get(f"/api/pages/{page['id']}/geometries").json()["pieces"]
    assert bureau["nom"] == "Bureau" and bureau["surface"] == pytest.approx(12.0, abs=1e-6)


def test_dwg_sans_et_avec_convertisseur(client, dxf, tmp_path, monkeypatch):
    from app.core import config
    dwg = tmp_path / "logement.dwg"
    dwg.write_bytes(dxf.read_bytes())  # contenu DXF : c'est le faux convertisseur qui « convertit »
    pid = client.post("/api/projets", json={"nom": "DWG", "lots": ["peinture"]}).json()["id"]
    monkeypatch.setattr(config.settings, "oda_converter_path", "")
    f = importer(client, pid, dwg)
    assert f["statut"] == "à traiter manuellement" and "ODA File Converter" in f["message"]
    # faux ODA File Converter : mêmes arguments que l'outil réel, copie *.dwg → *.dxf
    faux = tmp_path / "ODAFileConverter"
    faux.write_text(f"""#!{sys.executable}
import sys, shutil, pathlib
entree, sortie, version, type_, recursif, audit = sys.argv[1:7]
assert type_ == "DXF" and version.startswith("ACAD")
for f in pathlib.Path(entree).glob("*.dwg"):
    shutil.copy(f, pathlib.Path(sortie) / (f.stem + ".dxf"))
""")
    faux.chmod(faux.stat().st_mode | stat.S_IEXEC)
    monkeypatch.setattr(config.settings, "oda_converter_path", str(faux))
    f = importer(client, pid, dwg)
    assert f["type"] == "dwg" and f["statut"] == "analysé", f["message"]
    geo = client.get(f"/api/pages/{f['pages'][0]['id']}/geometries").json()
    assert len(geo["pieces"]) == 8


@pytest.fixture(scope="module")
def scan_logement(tmp_path_factory):
    import generer_plans_reference as g
    import generer_scans
    d = tmp_path_factory.mktemp("scan")
    g.plan_logement(d / "logement.pdf")
    generer_scans.scanner(d / "logement.pdf", d / "logement_scan.jpg", d / "logement_scan.pdf", angle=0.6)
    return d / "logement_scan.jpg"


@pytest.mark.skipif(not __import__("shutil").which("tesseract"), reason="Tesseract absent")
def test_import_scan_api(client, scan_logement):
    pid = client.post("/api/projets", json={"nom": "Scan", "lots": ["peinture"]}).json()["id"]
    f = importer(client, pid, scan_logement)
    page = f["pages"][0]
    assert f["type"] == "image" and page["infos"]["nature"] == "scan" and page["echelle"] == 50
    geo = client.get(f"/api/pages/{page['id']}/geometries").json()
    assert len(geo["pieces"]) == 8 and len(geo["ouvertures"]) == 14
    sejour = next(p for p in geo["pieces"] if p["nom"] == "Séjour")
    assert sejour["surface"] == pytest.approx(30.14, rel=0.02)
    assert client.get(f"/api/pages/{page['id']}/image?zoom=0.2").content[:4] == b"\x89PNG"
    # sans LLM, la lecture par l'IA est refusée et rien n'est envoyé
    assert client.post(f"/api/pages/{page['id']}/vision").status_code == 409


def test_vision_faux_client(tmp_path):
    from app.assistant.vision import SCHEMA, lire_plan, textes_depuis_vision
    from app.core.config import Settings
    vu = {}

    def create(**kw):
        vu.update(kw)
        texte = json.dumps({"echelle": "1/50", "pieces": [{"nom": "Chambre 2", "x": 0.25, "y": 0.5,
                                                           "surface_affichee": "9,60 m²"}]})
        return SimpleNamespace(stop_reason="end_turn", content=[SimpleNamespace(type="text", text=texte)],
                               usage=SimpleNamespace(input_tokens=1500, output_tokens=60))
    client = SimpleNamespace(beta=SimpleNamespace(messages=SimpleNamespace(create=create)))
    cfg = Settings(data_dir=tmp_path, database_url="", rules_dir=None, llm_enabled=True, llm_model="claude-opus-5-5")
    res, conso = lire_plan(cfg, b"\x89PNGfaux", client=client)
    assert vu["output_config"]["format"] == {"type": "json_schema", "schema": SCHEMA}
    assert vu["messages"][0]["content"][0]["type"] == "image" and vu["fallbacks"] == "default"
    assert res["pieces"][0]["nom"] == "Chambre 2" and conso["jetons_entree"] == 1500
    res2, conso2 = lire_plan(cfg, b"\x89PNGfaux", client=None)  # même image : cache, aucun appel
    assert conso2["depuis_cache"] and res2 == res
    textes = textes_depuis_vision(res, (100, 0, 500, 400), (600, 400), 600, 400)
    assert textes[0]["texte"] == "Chambre 2" and textes[0]["x0"] + 20 == pytest.approx(200)
    assert any(t["texte"] == "Échelle 1/50" for t in textes)
    with pytest.raises(Exception, match="LLM_ENABLED"):
        lire_plan(Settings(data_dir=tmp_path, database_url="", rules_dir=None, llm_enabled=False), b"x")
