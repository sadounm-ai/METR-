"""Parcours DPGF : import, propositions, validation, effet sur le métré et l'Excel."""
import openpyxl
import pytest


def importer(client, pid, chemin):
    with open(chemin, "rb") as fh:
        return client.post(f"/api/projets/{pid}/fichiers", files=[("fichiers", (chemin.name, fh.read(), "x"))]
                           ).json()["importes"][0]


@pytest.fixture()
def projet(client, ifc_exemple, dpgf_exemples):
    pid = client.post("/api/projets", json={"nom": "DPGF", "lots": ["peinture"]}).json()["id"]
    importer(client, pid, ifc_exemple)
    client.post(f"/api/projets/{pid}/metre/calculer")
    f = importer(client, pid, dpgf_exemples[0] / "dpgf_peinture_moe.xlsx")
    assert f["type"] == "dpgf" and f["statut"] == "analysé", f
    return pid


def test_propositions_et_validation(client, projet, tmp_path):
    arts = client.get(f"/api/projets/{projet}/dpgf/articles").json()
    assert len(arts) == 10
    rats = {r["regle_code"]: r for r in client.get(f"/api/projets/{projet}/rattachements").json()}
    assert rats["peinture.murs.seches"]["article"]["code"] == "09.2.1"
    assert rats["peinture.murs.seches"]["statut"] == "proposé"
    assert rats["peinture.boiseries.portes"]["article"]["code"] == "09.3.1"
    # rien n'est validé automatiquement : l'article par défaut reste affiché
    lignes = client.get(f"/api/projets/{projet}/metre").json()
    assert all(l["article_dpgf"] == "" for l in lignes)
    # validation de tout ce qui dépasse 0,8, puis choix manuel d'un autre article pour les boiseries
    v = client.post(f"/api/projets/{projet}/rattachements/valider-tout", json={"score_min": 0.8}).json()
    assert "peinture.murs.seches" in v["valides"]
    autre = next(a for a in arts if a["code"] == "09.3.2")
    client.post(f"/api/projets/{projet}/rattachements/peinture.boiseries.portes/valider", json={"article_id": autre["id"]})
    client.post(f"/api/projets/{projet}/rattachements/peinture.plafonds.humides/rejeter")
    lignes = client.get(f"/api/projets/{projet}/metre").json()
    assert {l["article_dpgf"] for l in lignes if l["regle_code"] == "peinture.murs.seches"} == {"09.2.1"}
    # nouvelle proposition : les décisions de l'utilisateur sont conservées
    client.post(f"/api/projets/{projet}/rattachements/proposer")
    rats = {r["regle_code"]: r for r in client.get(f"/api/projets/{projet}/rattachements").json()}
    assert rats["peinture.boiseries.portes"]["article"]["code"] == "09.3.2"
    assert rats["peinture.plafonds.humides"]["statut"] == "rejeté"
    # Excel : désignation du DPGF client, quantité client et écart
    chemin = tmp_path / "e.xlsx"
    chemin.write_bytes(client.get(f"/api/projets/{projet}/export/excel").content)
    ws = openpyxl.load_workbook(chemin)["Récapitulatif DPGF"]
    ligne = next(r for r in ws.iter_rows(min_row=6) if r[0].value == "09.2.1")
    assert ligne[1].value.startswith("Peinture acrylique mate deux couches") and ligne[6].value == pytest.approx(420.5)
    journal = [j["action"] for j in client.get(f"/api/projets/{projet}/journal").json()]
    assert any(a.startswith("rattachement peinture.murs.seches : validé") for a in journal)


def test_dpgf_illisible(client, tmp_path):
    pid = client.post("/api/projets", json={"nom": "X"}).json()["id"]
    f = tmp_path / "vide.csv"
    f.write_text("rien;ici\n", encoding="utf-8")
    assert importer(client, pid, f)["statut"] == "à traiter manuellement"
