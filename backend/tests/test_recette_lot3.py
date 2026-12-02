"""Recette du lot 3 (CDC §8) :
1. une correction sur le plan met à jour l'Excel ;
2. chaque total de l'Excel se recalcule depuis le détail."""
import sys
from collections import defaultdict
from pathlib import Path

import openpyxl
import pytest

from app.exports.excel import FEUILLE_DETAIL, FEUILLE_RECAP, LIGNE_TITRES

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "samples" / "pdf"))


def exporter(client, pid, chemin):
    chemin.write_bytes(client.get(f"/api/projets/{pid}/export/excel").content)
    return chemin


def totaux_recap(wb):
    return {(r[0].value, r[1].value): r[3].value for r in wb[FEUILLE_RECAP].iter_rows(min_row=6)
            if r[0].value and r[2].value}


def somme_detail(wb):
    sommes = defaultdict(float)
    for r in wb[FEUILLE_DETAIL].iter_rows(min_row=LIGNE_TITRES + 1):
        if isinstance(r[0].value, int):
            sommes[(r[4].value, r[5].value)] += r[16].value
    return sommes


def test_recette_lot3(client, tmp_path, recalculer):
    import generer_plans_reference as g
    plan = tmp_path / "logement.pdf"
    g.plan_logement(plan)
    pid = client.post("/api/projets", json={"nom": "Recette 3", "lots": ["peinture"]}).json()["id"]
    with open(plan, "rb") as fh:
        page_id = client.post(f"/api/projets/{pid}/fichiers", files=[("fichiers", ("l.pdf", fh.read(), "application/pdf"))]
                              ).json()["importes"][0]["pages"][0]["id"]
    for q in client.get(f"/api/projets/{pid}/questions").json():
        client.post(f"/api/questions/{q['id']}/repondre", json={"valeur": q["valeur_proposee"]})
    client.post(f"/api/projets/{pid}/metre/calculer")
    avant = recalculer(exporter(client, pid, tmp_path / "avant.xlsx"))

    # 1. Correction sur le plan : la Chambre 2 (3,20 × 3,00) s'agrandit de 0,50 m vers l'ouest, où elle n'a
    #    aucune baie : + 0,50 × 3,00 m² de plafond, + 2 × 0,50 m de périmètre × HSP 2,50 de murs.
    geo = client.get(f"/api/pages/{page_id}/geometries").json()
    ch2 = next(p for p in geo["pieces"] if p["nom"] == "Chambre 2")
    gauche = min(x for x, _ in ch2["contour"])
    contour = [[x - 0.5 if x < gauche + 0.01 else x, y] for x, y in ch2["contour"]]
    assert client.patch(f"/api/pieces/{ch2['id']}", json={"contour": contour}).status_code == 200
    apres = recalculer(exporter(client, pid, tmp_path / "apres.xlsx"))
    cle_p = ("09.03.01", "Peinture plafonds pièces sèches")
    cle_m = ("09.02.01", "Peinture murs pièces sèches")
    # tolérance 0,01 % : les cotes lues dans le PDF ne sont exactes qu'au centième de millimètre près
    assert totaux_recap(apres)[cle_p] - totaux_recap(avant)[cle_p] == pytest.approx(0.50 * 3.00, rel=1e-4)
    assert totaux_recap(apres)[cle_m] - totaux_recap(avant)[cle_m] == pytest.approx(2 * 0.50 * 2.50, rel=1e-4)
    moteur = {l["id"]: l["quantite"] for l in client.get(f"/api/projets/{pid}/metre").json()}
    detail = {r[0].value: r[16].value for r in apres[FEUILLE_DETAIL].iter_rows(min_row=LIGNE_TITRES + 1)
              if isinstance(r[0].value, int)}
    assert detail.keys() == moteur.keys()
    ecarts = {i: (detail[i], moteur[i]) for i in moteur if detail[i] != pytest.approx(moteur[i], abs=1e-6)}
    assert not ecarts, ecarts

    # 2. Chaque total se recalcule depuis le détail : on modifie le détail dans le classeur (HSP de toutes les
    #    pièces à 2,70 et une quantité forcée) et chaque total du récapitulatif doit égaler la somme du détail.
    wb = openpyxl.load_workbook(tmp_path / "apres.xlsx")
    ws = wb[FEUILLE_DETAIL]
    force = None
    for r in ws.iter_rows(min_row=LIGNE_TITRES + 1):
        if r[0].value is None and r[9].value is not None and r[3].value:
            r[9].value = 2.70
        if force is None and isinstance(r[0].value, int) and r[20].value == "peinture.plafonds.seches":
            r[15].value = 99.0
            force = r[0].value
    wb.save(tmp_path / "modifie.xlsx")
    modifie = recalculer(tmp_path / "modifie.xlsx")
    sommes, totaux = somme_detail(modifie), totaux_recap(modifie)
    assert totaux.keys() == sommes.keys()
    for cle, total in totaux.items():
        assert total == pytest.approx(sommes[cle], abs=1e-6), cle
    assert totaux[cle_m] > totaux_recap(apres)[cle_m]  # HSP plus haute → plus de murs
    assert any(r[16].value == 99.0 for r in modifie[FEUILLE_DETAIL].iter_rows(min_row=LIGNE_TITRES + 1)
               if r[0].value == force)
