"""Lot 6 – Visionneuse 3D (EF-63) : volumes extrudés depuis le métré, chaque volume relié à ses lignes."""
import pytest

TOUS = ["peinture", "cloisons", "sols"]


def test_maquette_ifc(client, ifc_exemple):
    pid = client.post("/api/projets", json={"nom": "3D", "lots": TOUS}).json()["id"]
    with open(ifc_exemple, "rb") as fh:
        client.post(f"/api/projets/{pid}/fichiers", data={"niveau": "RDC"}, files=[("fichiers", ("l.ifc", fh.read(), "x"))])
    client.post(f"/api/projets/{pid}/metre/calculer")
    m = client.get(f"/api/projets/{pid}/maquette3d").json()
    lignes = {l["id"]: l for l in client.get(f"/api/projets/{pid}/metre").json()}
    assert len(m["niveaux"]) == 1 and m["niveaux"][0]["altitude"] == 0
    sdb = next(p for p in m["pieces"] if p["nom"] == "Salle de bain")
    assert sdb["hsp"] == pytest.approx(2.40) and len(sdb["contour"]) >= 4
    # clic sur un volume = ses lignes de métré
    assert sdb["lignes"] and all(lignes[i]["piece_id"] == sdb["id"] for i in sdb["lignes"])
    cloisons = [w for w in m["murs"] if w["lignes"]]
    assert len(cloisons) == 3 and all(lignes[i]["mur_id"] == w["id"] for w in cloisons for i in w["lignes"])
    assert all(w["hauteur"] == pytest.approx(2.70) for w in cloisons)
    assert len(m["ouvertures"]) == 6


def test_maquette_vide(client):
    pid = client.post("/api/projets", json={"nom": "Vide", "lots": []}).json()["id"]
    assert client.get(f"/api/projets/{pid}/maquette3d").json() == {"niveaux": [], "pieces": [], "murs": [],
                                                                    "ouvertures": []}
