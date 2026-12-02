"""Parcours API sur un plan PDF vectoriel : détection, questions par niveau, calage, métré."""
import sys
from pathlib import Path

import pytest

RACINE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RACINE / "samples" / "pdf"))


@pytest.fixture(scope="module")
def plans(tmp_path_factory):
    import generer_plans_reference as g
    d = tmp_path_factory.mktemp("plans")
    return {"logement": g.plan_logement(d / "logement.pdf") and d / "logement.pdf",
            "rehab": g.plan_rehabilitation(d / "rehab.pdf") and d / "rehab.pdf"}


def importer(client, pid, chemin):
    with open(chemin, "rb") as fh:
        r = client.post(f"/api/projets/{pid}/fichiers", data={"niveau": "RDC"},
                        files=[("fichiers", (chemin.name, fh.read(), "application/pdf"))])
    assert r.status_code == 200, r.text
    return r.json()["importes"][0]


def test_parcours_pdf_logement(client, plans):
    pid = client.post("/api/projets", json={"nom": "PDF", "lots": ["peinture"]}).json()["id"]
    f = importer(client, pid, plans["logement"])
    page = f["pages"][0]
    assert page["statut_detection"] == "terminée" and page["echelle"] == 50
    assert page["infos"]["echelle_source"] == "cartouche confirmée par les cotes"
    geo = client.get(f"/api/pages/{page['id']}/geometries").json()
    assert len(geo["pieces"]) == 8 and len(geo["ouvertures"]) == 14
    assert geo["page"]["matrice"][0] == pytest.approx(50 * 0.0254 / 72)
    chambre = next(p for p in geo["pieces"] if p["nom"] == "Chambre 1")
    assert chambre["surface"] == pytest.approx(14.40, abs=0.01)

    objets = {q["objet"].split(":")[-1]: q for q in client.get(f"/api/projets/{pid}/questions").json()}
    assert {"hsp", "hauteur_porte", "hauteur_fenetre", "type"} <= set(objets)  # type : le Cellier
    assert objets["hsp"]["valeur_proposee"] == "2.5"

    client.post(f"/api/projets/{pid}/metre/calculer")
    lignes = client.get(f"/api/projets/{pid}/metre").json()
    murs_ch1 = next(l for l in lignes if l["regle_code"] == "peinture.murs.seches" and l["piece_nom"] == "Chambre 1")
    assert murs_ch1["confiance"] == "rouge"  # HSP et hauteurs de baies encore supposées

    client.post(f"/api/questions/{objets['hsp']['id']}/repondre", json={"valeur": "2,60"})
    client.post(f"/api/questions/{objets['hauteur_porte']['id']}/repondre", json={"valeur": "2,04"})
    client.post(f"/api/questions/{objets['hauteur_fenetre']['id']}/repondre", json={"valeur": "1,25"})
    lignes = client.get(f"/api/projets/{pid}/metre").json()
    murs_ch1 = next(l for l in lignes if l["regle_code"] == "peinture.murs.seches" and l["piece_nom"] == "Chambre 1")
    # 15,20 × 2,60 = 39,52 − porte 0,83 × 2,04 × 2 (vers séjour et chambre 2) − fenêtre 1,20 × 1,25
    attendu = 15.20 * 2.60 - 2 * 0.83 * 2.04 - 1.20 * 1.25
    assert murs_ch1["quantite"] == pytest.approx(attendu, abs=0.02)
    assert murs_ch1["confiance"] == "vert"
    assert "page 1" in murs_ch1["source"].lower() or "Page 1" in murs_ch1["source"]

    calques = client.get(f"/api/pages/{page['id']}/calques").json()
    assert calques["traits_murs"] and calques["traits_autres"] and calques["textes"]
    assert client.get(f"/api/pages/{page['id']}/calques").json() == calques  # cache


def test_calage_echelle_et_redetection(client, plans):
    pid = client.post("/api/projets", json={"nom": "Rehab", "lots": ["peinture"]}).json()["id"]
    page = importer(client, pid, plans["rehab"])["pages"][0]
    assert page["infos"]["echelle_source"] == "cotes"
    # Calage par deux points : la cote « 5,00 » mesure 5 m ; on simule une erreur puis la correction.
    r = client.post(f"/api/pages/{page['id']}/echelle", json={"echelle": 45})
    assert r.status_code == 200
    geo = client.get(f"/api/pages/{page['id']}/geometries").json()
    sejour = next(p for p in geo["pieces"] if p["nom"] == "Séjour")
    assert sejour["surface"] == pytest.approx(19.00 * (45 / 50) ** 2, rel=0.01)  # 1/45 au lieu de 1/50
    lp = 5.0 / (50 * 0.0254 / 72)  # 5 m au 1/50 en points
    r = client.post(f"/api/pages/{page['id']}/echelle", json={"p1": [100, 100], "p2": [100 + lp, 100], "distance_m": 5})
    assert r.json()["echelle"] == pytest.approx(50)
    geo = client.get(f"/api/pages/{page['id']}/geometries").json()
    assert next(p for p in geo["pieces"] if p["nom"] == "Séjour")["surface"] == pytest.approx(19.00, abs=0.01)
    assert geo["page"]["infos"]["echelle_source"] == "calage utilisateur"
    actions = [j["action"] for j in client.get(f"/api/projets/{pid}/journal").json()]
    assert sum(a.startswith("calage de l'échelle") for a in actions) == 2


def test_page_sans_echelle_question(client, tmp_path):
    import pymupdf
    doc = pymupdf.open()
    page = doc.new_page(width=800, height=600)
    for x0, y0, x1, y1 in [(100, 100, 400, 110), (100, 300, 400, 310), (100, 110, 110, 300), (390, 110, 400, 300)]:
        page.draw_rect(pymupdf.Rect(x0, y0, x1, y1), width=0.8)
    page.insert_text((200, 200), "Bureau", fontsize=10)
    chemin = tmp_path / "sans_echelle.pdf"
    doc.save(chemin)
    pid = client.post("/api/projets", json={"nom": "X"}).json()["id"]
    p = importer(client, pid, chemin)["pages"][0]
    assert p["statut_detection"] == "échelle à caler"
    q = next(q for q in client.get(f"/api/projets/{pid}/questions").json() if q["objet"].endswith(":echelle"))
    r = client.post(f"/api/questions/{q['id']}/repondre", json={"valeur": "1/100"})
    assert r.status_code == 200
    geo = client.get(f"/api/pages/{p['id']}/geometries").json()
    assert geo["page"]["statut"] == "terminée"
    (bureau,) = geo["pieces"]
    # intérieur 280 × 190 pt au 1/100
    k = 100 * 0.0254 / 72
    assert bureau["surface"] == pytest.approx(280 * k * 190 * k, rel=1e-3)
