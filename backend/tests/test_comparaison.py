"""Lot 6 – Comparaison DPGF / métré (EF-54) : écart signalé au-delà du seuil de commun.yaml (5 %)."""
import pytest

from test_export_excel import telecharger
from app.exports.excel import FEUILLE_RECAP


@pytest.fixture()
def projet(client, ifc_exemple, tmp_path):
    pid = client.post("/api/projets", json={"nom": "Comparaison", "lots": ["peinture"]}).json()["id"]
    with open(ifc_exemple, "rb") as fh:
        client.post(f"/api/projets/{pid}/fichiers", files=[("fichiers", ("l.ifc", fh.read(), "x"))])
    client.post(f"/api/projets/{pid}/metre/calculer")
    q = {}
    for l in client.get(f"/api/projets/{pid}/metre").json():
        q[l["regle_code"]] = q.get(l["regle_code"], 0) + l["quantite"]
    fr = lambda x: f"{x:.2f}".replace(".", ",")  # noqa: E731
    csv = tmp_path / "dpgf_client.csv"
    csv.write_text(
        "Code;Désignation;U;Quantité;PU\n"
        f"09.2.1;Murs pièces sèches : peinture 2 couches;m2;{fr(q['peinture.murs.seches'] * 1.10)};\n"   # +10 %
        f"09.3.1;Plafonds pièces sèches : peinture;m2;{fr(q['peinture.plafonds.seches'] * 1.03)};\n"     # +3 %
        "09.9.9;Lasure des bardages extérieurs;m2;40,00;\n", encoding="utf-8")
    client.post(f"/api/projets/{pid}/fichiers", files=[("fichiers", (csv.name, csv.read_bytes(), "text/csv"))])
    arts = {a["code"]: a["id"] for a in client.get(f"/api/projets/{pid}/dpgf/articles").json()}
    client.post(f"/api/projets/{pid}/rattachements/peinture.murs.seches/valider", json={"article_id": arts["09.2.1"]})
    client.post(f"/api/projets/{pid}/rattachements/peinture.plafonds.seches/valider",
                json={"article_id": arts["09.3.1"]})
    return pid, q


def test_ecarts_et_seuil(client, projet):
    pid, q = projet
    c = client.get(f"/api/projets/{pid}/comparaison").json()
    assert c["seuil_pct"] == 5.0
    lignes = {l["article"]: l for l in c["lignes"] if l["article"]}
    murs = lignes["09.2.1"]
    assert murs["quantite_metre"] == pytest.approx(q["peinture.murs.seches"])
    assert murs["quantite_dpgf"] == pytest.approx(round(q["peinture.murs.seches"] * 1.10, 2))
    assert murs["ecart_pct"] == pytest.approx((1 / 1.10 - 1) * 100, abs=0.05) and murs["hors_seuil"]
    assert murs["statut"] == "écart hors seuil"
    plafonds = lignes["09.3.1"]
    assert plafonds["ecart_pct"] == pytest.approx((1 / 1.03 - 1) * 100, abs=0.05) and not plafonds["hors_seuil"]
    assert lignes["09.9.9"]["statut"] == "non métré" and lignes["09.9.9"]["quantite_metre"] is None
    absents = {l["ouvrage"] for l in c["lignes"] if l["statut"] == "absent du DPGF"}
    assert "Peinture murs pièces humides" in absents
    assert c["hors_seuil"] == 1


def test_excel_ecarts_en_rouge(client, projet, tmp_path):
    pid, _ = projet
    import openpyxl
    wb = openpyxl.load_workbook(telecharger(client, pid, tmp_path))
    ws = wb[FEUILLE_RECAP]
    regles = [r for cf in ws.conditional_formatting for r in cf.rules]
    assert any("0.05" in f for r in regles for f in r.formula), "écarts > 5 % mis en évidence"
