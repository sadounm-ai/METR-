import sys
from pathlib import Path

import pymupdf

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "samples" / "pdf"))


def importer(client, pid, chemin, mime):
    with open(chemin, "rb") as fh:
        return client.post(f"/api/projets/{pid}/fichiers", data={"niveau": "RDC"},
                           files=[("fichiers", (chemin.name, fh.read(), mime))]).json()["importes"][0]


def test_reperage_ifc_et_pdf(client, ifc_exemple, tmp_path):
    import generer_plans_reference as g
    plan = tmp_path / "logement.pdf"
    g.plan_logement(plan)
    pid = client.post("/api/projets", json={"nom": "Résidence Test", "adresse": "3 rue B", "phase": "DCE",
                                            "lots": ["peinture"]}).json()["id"]
    importer(client, pid, ifc_exemple, "application/octet-stream")
    importer(client, pid, plan, "application/pdf")
    client.post(f"/api/projets/{pid}/metre/calculer")
    r = client.get(f"/api/projets/{pid}/export/reperage")
    assert r.status_code == 200 and r.headers["content-type"] == "application/pdf"
    sortie = tmp_path / "rep.pdf"
    sortie.write_bytes(r.content)
    doc = pymupdf.open(sortie)
    assert doc.page_count == 2  # niveau RDC de l'IFC + page 1 du PDF
    textes = [p.get_text() for p in doc]
    for t in textes:
        assert "PLAN DE REPÉRAGE" in t and "Résidence Test" in t and "09.02.01" in t and "Échelle" in t
    assert "1/50 (plan d'origine)" in textes[0] + textes[1]
    assert "Chambre 1" in textes[0] and "Salle de bain" in textes[1]
    # fond du plan d'origine conservé : cotes du PDF source présentes
    assert "3,60" in textes[1] or "3,60" in textes[0]
