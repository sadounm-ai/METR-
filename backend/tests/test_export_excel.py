"""Export Excel : formules actives, recalcul réel par LibreOffice, cohérence avec le moteur de métré."""
import openpyxl
import pytest

from app.exports.excel import FEUILLE_DETAIL, FEUILLE_RECAP, LIGNE_TITRES, formule_excel


def test_traduction_formules():
    refs = {"perimetre": "I7", "hsp": "J7", "surface": "H7"}
    assert formule_excel("perimetre * hsp", refs) == "(I7*J7)"
    assert formule_excel("max(surface - 0.5, 0) / 2", refs) == "(MAX((H7-0.5),0)/2)"


@pytest.fixture()
def projet(client, ifc_exemple):
    pid = client.post("/api/projets", json={"nom": "Export", "adresse": "1 rue A", "phase": "DCE",
                                            "lots": ["peinture"]}).json()["id"]
    with open(ifc_exemple, "rb") as fh:
        client.post(f"/api/projets/{pid}/fichiers", data={"niveau": "RDC"},
                    files=[("fichiers", ("l.ifc", fh.read(), "application/octet-stream"))])
    client.post(f"/api/projets/{pid}/metre/calculer")
    lignes = client.get(f"/api/projets/{pid}/metre").json()
    sejour = next(l for l in lignes if l["regle_code"] == "peinture.plafonds.seches" and l["piece_nom"] == "Séjour")
    client.patch(f"/api/lignes/{sejour['id']}", json={"quantite": 19.5, "commentaire": "Trémie"})
    client.post(f"/api/projets/{pid}/lignes", json={"regle_code": "peinture.murs.seches", "quantite": 3.0,
                                                    "commentaire": "Gaine hors plan"})
    return pid


def telecharger(client, pid, tmp_path, nom="m.xlsx"):
    r = client.get(f"/api/projets/{pid}/export/excel")
    assert r.status_code == 200
    assert "attachment" in r.headers["content-disposition"]
    chemin = tmp_path / nom
    chemin.write_bytes(r.content)
    return chemin


def lignes_detail(wb):
    ws = wb[FEUILLE_DETAIL]
    return {row[0].value: {c.column_letter: c.value for c in row}
            for row in ws.iter_rows(min_row=LIGNE_TITRES + 1) if isinstance(row[0].value, int)}


def recap(wb):
    ws = wb[FEUILLE_RECAP]
    return {(r[0].value, r[1].value): r[3].value for r in ws.iter_rows(min_row=6) if r[0].value and r[2].value}


def test_formules_presentes(client, projet, tmp_path):
    wb = openpyxl.load_workbook(telecharger(client, projet, tmp_path))
    d = lignes_detail(wb)
    murs = next(v for v in d.values() if v["U"] == "peinture.murs.seches" and "Chambre" in v["D"])
    assert murs["M"].startswith("=") and murs["O"].startswith("=MAX") and murs["Q"].startswith("=IF")
    assert any(str(c.value).startswith("=SUMIFS") for row in wb[FEUILLE_RECAP].iter_rows() for c in row)


def test_valeurs_recalculees_egales_au_moteur(client, projet, tmp_path, recalculer):
    wb = recalculer(telecharger(client, projet, tmp_path))
    d = lignes_detail(wb)
    moteur = {l["id"]: l for l in client.get(f"/api/projets/{projet}/metre").json()}
    assert set(d) == set(moteur)
    for lid, l in moteur.items():
        assert d[lid]["Q"] == pytest.approx(l["quantite"], abs=1e-6), (l["ouvrage"], l["piece_nom"])
        if l["quantite_calculee"] is not None:
            assert d[lid]["O"] == pytest.approx(l["quantite_calculee"], abs=1e-6), (l["ouvrage"], l["piece_nom"])
    totaux = recap(wb)
    for (article, ouvrage), q in totaux.items():
        attendu = sum(l["quantite"] for l in moteur.values()
                      if l["article_dpgf_defaut"] == article and l["ouvrage"] == ouvrage)
        assert q == pytest.approx(attendu, abs=1e-6), ouvrage
    assert totaux[("09.03.01", "Peinture plafonds pièces sèches")] == pytest.approx(12 + 19.5 + 1.71)


def test_modifier_le_detail_recalcule_les_totaux(client, projet, tmp_path, recalculer):
    chemin = telecharger(client, projet, tmp_path)
    avant = recap(recalculer(chemin))
    wb = openpyxl.load_workbook(chemin)
    ws = wb[FEUILLE_DETAIL]
    # HSP de la Chambre 1 (ligne d'en-tête de pièce) : 2,50 → 2,60 ; vide F3 élargi 1,00 → 1,10
    for row in ws.iter_rows(min_row=LIGNE_TITRES + 1):
        if row[0].value is None and row[3].value and "Chambre 1" in row[3].value and row[9].value is not None:
            row[9].value = 2.60
        if row[5].value and "« F3 »" in str(row[5].value):
            row[10].value = 1.10
    chemin2 = tmp_path / "modifie.xlsx"
    wb.save(chemin2)
    apres = recap(recalculer(chemin2))
    cle = ("09.02.01", "Peinture murs pièces sèches")
    # + 14,00 m × 0,10 m de HSP − 0,10 × 1,25 de vide supplémentaire
    assert apres[cle] - avant[cle] == pytest.approx(14.0 * 0.10 - 0.10 * 1.25, abs=1e-6)
    cle_p = ("09.03.01", "Peinture plafonds pièces sèches")
    assert apres[cle_p] == pytest.approx(avant[cle_p])


def test_csv_et_json(client, projet):
    r = client.get(f"/api/projets/{projet}/export/csv")
    texte = r.content.decode("utf-8-sig")
    assert texte.splitlines()[0].startswith("id;niveau;")
    assert ";19,500;" in texte  # quantité forcée, virgule décimale
    j = client.get(f"/api/projets/{projet}/export/json").json()
    assert j["projet"]["nom"] == "Export" and len(j["lignes"]) == len(client.get(f"/api/projets/{projet}/metre").json())
