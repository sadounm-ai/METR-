"""Lot 6 : l'export Excel reste recalculable (formules actives) pour tous les lots, y compris murs, emprises,
déductions par largeur (plinthes) et par zone de hauteur (faïence). Recalcul réel par LibreOffice."""
import pytest
from shapely import wkt
from shapely.geometry import Polygon, box
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from conftest import RACINE
from test_export_excel import lignes_detail, recap, telecharger

TOUS = ["peinture", "cloisons", "sols", "plinthes", "faience", "menuiseries_interieures", "menuiseries_exterieures"]


def comparer(client, pid, wb):
    d = lignes_detail(wb)
    moteur = {l["id"]: l for l in client.get(f"/api/projets/{pid}/metre").json()}
    assert set(d) == set(moteur)
    for lid, l in moteur.items():
        assert d[lid]["Q"] == pytest.approx(l["quantite"], abs=1e-6), (l["ouvrage"], l["piece_nom"], d[lid])
    for (article, ouvrage), q in recap(wb).items():
        attendu = sum(l["quantite"] for l in moteur.values()
                      if l["article_dpgf_defaut"] == article and l["ouvrage"] == ouvrage)
        assert q == pytest.approx(attendu, abs=1e-6), ouvrage
    return moteur


def test_excel_tous_lots_ifc_avec_emprise(client, ifc_exemple, tmp_path, recalculer):
    pid = client.post("/api/projets", json={"nom": "Tous lots", "lots": TOUS}).json()["id"]
    with open(ifc_exemple, "rb") as fh:
        client.post(f"/api/projets/{pid}/fichiers", files=[("fichiers", ("l.ifc", fh.read(), "x"))])
    # gaine de 0,60 × 0,50 = 0,30 m² au milieu du séjour (trou du polygone) : déduite des sols (> 0,25 m²)
    from app.models import Piece
    eng = create_engine(f"sqlite:///{(tmp_path / 'test.db').as_posix()}")
    with Session(eng) as s:
        sejour = s.scalars(select(Piece).where(Piece.nom == "Séjour")).one()
        g = wkt.loads(sejour.geometrie)
        c = g.centroid
        sejour.geometrie = Polygon(g.exterior, [box(c.x - 0.3, c.y - 0.25, c.x + 0.3, c.y + 0.25).exterior.coords]).wkt
        s.commit()
    eng.dispose()
    assert client.post(f"/api/projets/{pid}/metre/calculer").json()["non_calculees"] == []
    moteur = comparer(client, pid, recalculer(telecharger(client, pid, tmp_path)))
    sols = {l["piece_nom"]: l["quantite"] for l in moteur.values() if l["regle_code"] == "sols.sol_souple"}
    assert sols["Séjour"] == pytest.approx(20.0 - 0.30)
    codes = {l["regle_code"] for l in moteur.values()}
    assert {"cloisons.distribution", "plinthes.pieces", "faience.murs.salles_d_eau",
            "menuiseries_int.blocs_portes"} <= codes


def test_excel_tous_lots_plan_detecte(client, tmp_path, recalculer):
    """Plan PDF : cloisons détectées (baies rajoutées à la longueur, hauteur = HSP des pièces contiguës)."""
    pid = client.post("/api/projets", json={"nom": "PDF tous lots", "lots": TOUS}).json()["id"]
    pdf = RACINE / "samples" / "pdf" / "reference" / "logement_T3_1-50.pdf"
    client.post(f"/api/projets/{pid}/fichiers", files=[("fichiers", (pdf.name, pdf.read_bytes(), "application/pdf"))])
    client.post(f"/api/projets/{pid}/metre/calculer")
    moteur = comparer(client, pid, recalculer(telecharger(client, pid, tmp_path)))
    cloisons = [l for l in moteur.values() if l["regle_code"] == "cloisons.distribution"]
    assert cloisons and all(l["mur_id"] for l in cloisons)
    assert all("HSP" in l["formule_detail"] for l in cloisons)  # hauteur justifiée
