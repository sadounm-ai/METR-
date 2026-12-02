"""Lot 6 – Chiffrage (EF-53) : PU saisi > bibliothèque (même code, sinon libellé) > PU du DPGF ; montants,
sous-totaux par chapitre et par lot, total HT ; report dans le récapitulatif Excel."""
import openpyxl
import pytest

from test_export_excel import telecharger
from app.chiffrage.service import arrondi_montant
from app.exports.excel import FEUILLE_RECAP


def ecrire_bibliotheque(chemin, lignes):
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(["Code", "Désignation", "U", "PU HT"])
    for l in lignes:
        ws.append(list(l))
    wb.save(chemin)
    return chemin


BIBLIO = [("09.02.01", "Peinture acrylique murs, pièces sèches", "m2", 18.5),        # même code
          ("PX-110", "Peinture des plafonds des pièces sèches", "m²", 20.0),         # libellé
          ("PX-200", "Plinthes bois", "ml", 12.0),                                  # libellé
          ("PX-300", "Peinture murs pièces humides", "m2", 25.0)]                   # libellé


@pytest.fixture()
def projet(client, ifc_exemple, tmp_path):
    pid = client.post("/api/projets", json={"nom": "Chiffrage", "lots": ["peinture", "plinthes"]}).json()["id"]
    with open(ifc_exemple, "rb") as fh:
        client.post(f"/api/projets/{pid}/fichiers", files=[("fichiers", ("l.ifc", fh.read(), "x"))])
    client.post(f"/api/projets/{pid}/metre/calculer")
    biblio = ecrire_bibliotheque(tmp_path / "prix_2026.xlsx", BIBLIO)
    r = client.post(f"/api/projets/{pid}/fichiers", data={"type": "prix"},
                    files=[("fichiers", (biblio.name, biblio.read_bytes(), "x"))])
    assert r.status_code == 200, r.text
    return pid


def par_ouvrage(chiffrage):
    return {l["ouvrage"]: l for l in chiffrage["lignes"]}


def quantites(client, pid):
    q = {}
    for l in client.get(f"/api/projets/{pid}/metre").json():
        q[l["ouvrage"]] = q.get(l["ouvrage"], 0) + l["quantite"]
    return q


def test_bibliotheque_importee(client, projet, tmp_path):
    prix = client.get("/api/prix").json()
    assert len(prix) == 4 and {p["source"] for p in prix} == {"prix_2026.xlsx"}
    assert next(p for p in prix if p["code"] == "PX-110")["unite"] == "m2"
    # réimporter le même fichier remplace ses prix (pas de doublon)
    biblio = ecrire_bibliotheque(tmp_path / "prix_2026.xlsx", BIBLIO[:3])
    client.post(f"/api/projets/{projet}/fichiers", data={"type": "prix"},
                files=[("fichiers", (biblio.name, biblio.read_bytes(), "x"))])
    assert len(client.get("/api/prix").json()) == 3


def test_pu_par_code_puis_libelle(client, projet):
    c = client.get(f"/api/projets/{projet}/chiffrage").json()
    lignes, q = par_ouvrage(c), quantites(client, projet)
    murs = lignes["Peinture murs pièces sèches"]
    assert murs["pu"] == 18.5 and murs["source_pu"] == "bibliothèque" and "code 09.02.01" in murs["detail_pu"]
    assert murs["quantite"] == pytest.approx(q["Peinture murs pièces sèches"])
    assert murs["montant"] == arrondi_montant(murs["quantite"] * 18.5)  # arrondi comme Excel (demi au-dessus)
    plafonds = lignes["Peinture plafonds pièces sèches"]
    assert plafonds["pu"] == 20.0 and "PX-110" in plafonds["detail_pu"]
    assert lignes["Plinthes"]["pu"] == 12.0 and lignes["Peinture murs pièces humides"]["pu"] == 25.0
    # plafonds humides : PX-110 est réservé aux pièces sèches → pas de PU (jamais inventé)
    assert lignes["Peinture plafonds pièces humides"]["pu"] is None
    assert lignes["Peinture plafonds pièces humides"]["source_pu"] == "manquant"
    assert set(c["pu_manquants"]) == {"Peinture plafonds pièces humides",
                                      "Peinture boiseries – portes (une face par pièce)"}
    assert c["total_ht"] == pytest.approx(sum(l["montant"] or 0 for l in c["lignes"]))
    assert sum(x["montant"] for x in c["lots"]) == pytest.approx(c["total_ht"])
    assert sum(x["montant"] for x in c["chapitres"]) == pytest.approx(c["total_ht"])


def test_pu_saisi_prioritaire_et_journalise(client, projet):
    murs = "Peinture murs pièces sèches"
    r = client.put(f"/api/projets/{projet}/chiffrage/prix", json={"article": "09.02.01", "ouvrage": murs, "pu": 19.0})
    assert r.status_code == 200
    l = par_ouvrage(client.get(f"/api/projets/{projet}/chiffrage").json())[murs]
    assert l["pu"] == 19.0 and l["source_pu"] == "saisi"
    assert any("prix" in j["action"] for j in client.get(f"/api/projets/{projet}/journal").json())
    client.put(f"/api/projets/{projet}/chiffrage/prix", json={"article": "09.02.01", "ouvrage": murs, "pu": None})
    assert par_ouvrage(client.get(f"/api/projets/{projet}/chiffrage").json())[murs]["pu"] == 18.5
    assert client.put(f"/api/projets/{projet}/chiffrage/prix",
                      json={"article": "09.02.01", "ouvrage": murs, "pu": -3}).status_code == 422


def test_pu_du_dpgf(client, projet, tmp_path):
    csv = tmp_path / "dpgf.csv"
    csv.write_text("Code;Désignation;U;Quantité;PU\n09.3.2;Plafonds pièces humides : peinture;m2;6,40;22,00\n",
                   encoding="utf-8")
    client.post(f"/api/projets/{projet}/fichiers", files=[("fichiers", (csv.name, csv.read_bytes(), "text/csv"))])
    art = client.get(f"/api/projets/{projet}/dpgf/articles").json()[0]
    client.post(f"/api/projets/{projet}/rattachements/peinture.plafonds.humides/valider", json={"article_id": art["id"]})
    l = par_ouvrage(client.get(f"/api/projets/{projet}/chiffrage").json())["Plafonds pièces humides : peinture"]
    assert l["pu"] == 22.0 and l["source_pu"] == "DPGF" and l["article"] == "09.3.2"


def test_excel_pu_et_montants(client, projet, tmp_path, recalculer):
    c = client.get(f"/api/projets/{projet}/chiffrage").json()
    wb = recalculer(telecharger(client, projet, tmp_path))
    ws = wb[FEUILLE_RECAP]
    lignes = {r[1].value: r for r in ws.iter_rows(min_row=6) if r[2].value}
    for l in c["lignes"]:
        r = lignes[l["ouvrage"]]
        assert (r[4].value or None) == l["pu"]
        assert (r[5].value or 0) == pytest.approx(l["montant"] or 0, abs=0.005)
    total = next(r[5].value for r in ws.iter_rows(min_row=6) if r[1].value == "TOTAL GÉNÉRAL HT")
    assert total == pytest.approx(c["total_ht"], abs=0.01)


def test_pas_de_pu_sans_rapport(client, ifc_exemple, tmp_path):
    """Un article de même unité mais sans aucun mot commun ne donne pas son PU (fenêtres ≠ cloison plâtre)."""
    pid = client.post("/api/projets", json={"nom": "Faux ami", "lots": ["menuiseries_exterieures"]}).json()["id"]
    with open(ifc_exemple, "rb") as fh:
        client.post(f"/api/projets/{pid}/fichiers", files=[("fichiers", ("l.ifc", fh.read(), "x"))])
    client.post(f"/api/projets/{pid}/metre/calculer")
    for nom, lignes in (("prix_cloisons.xlsx", [("06.01.01", "Cloison plâtre 72/48", "m2", 42.0)]),
                        ("prix_menuiseries.xlsx", [("PX-500", "Fenêtre PVC, surface de baie", "m2", 410.0)])):
        biblio = ecrire_bibliotheque(tmp_path / nom, lignes)
        client.post(f"/api/projets/{pid}/fichiers", data={"type": "prix"},
                    files=[("fichiers", (biblio.name, biblio.read_bytes(), "x"))])
        if nom == "prix_cloisons.xlsx":
            l = par_ouvrage(client.get(f"/api/projets/{pid}/chiffrage").json())["Fenêtres (surface de baie)"]
            assert l["pu"] is None and l["source_pu"] == "manquant"
    l = par_ouvrage(client.get(f"/api/projets/{pid}/chiffrage").json())["Fenêtres (surface de baie)"]
    assert l["pu"] == 410.0 and "PX-500" in l["detail_pu"]
