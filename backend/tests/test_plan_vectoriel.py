"""Détection sur un plan dessiné à la main (mètres). Cotes intérieures exactes → surfaces exactes."""
import pytest
from shapely.geometry import LineString, box
from shapely.ops import unary_union

from app.detection.plan_vectoriel import EntreePlan, detecter
from app.detection.primitives import Texte


def segments_murs(murs, baies):
    """Contours de (union des murs − baies), découpés en segments, comme un dessin en doubles traits."""
    forme = unary_union([box(*m) for m in murs]).difference(unary_union([box(*b) for b in baies]))
    lignes = []
    for poly in getattr(forme, "geoms", [forme]):
        for anneau in [poly.exterior, *poly.interiors]:
            c = list(anneau.coords)
            lignes += [LineString([c[i], c[i + 1]]) for i in range(len(c) - 1)]
    return lignes


def etiquette(t, x, y, taille=0.25):
    return Texte(t, x - 0.5, y - taille / 2, x + 0.5, y + taille / 2, taille, 0.0)


MURS = [(-0.2, -0.2, 8.3, 0.0), (-0.2, 4.0, 8.3, 4.2), (-0.2, 0.0, 0.0, 4.0), (8.1, 0.0, 8.3, 4.0),
        (4.0, 0.0, 4.1, 4.0)]
PORTE = (4.0, 1.0, 4.1, 1.9)        # 0,90 entre les deux pièces
FENETRE = (1.0, -0.2, 2.2, 0.0)     # 1,20 en façade sud de la chambre


@pytest.fixture()
def resultat(catalogue):
    entree = EntreePlan(
        murs=segments_murs(MURS, [PORTE, FENETRE]),
        autres=[LineString([(1.0, -0.12), (2.2, -0.12)]), LineString([(1.0, -0.08), (2.2, -0.08)]),  # vitrage
                LineString([(0.5, 3.0), (1.5, 3.0)])],                                                 # mobilier
        courbes=[[(4.1, 1.9), (4.6, 1.9), (5.0, 1.4), (5.0, 1.0)]],                                    # battant
        textes=[etiquette("Chambre", 2.0, 2.0), etiquette("16,00 m²", 2.0, 1.6, 0.2),
                etiquette("Séjour", 6.0, 2.0), etiquette("15,00 m²", 6.0, 1.6, 0.2),
                etiquette("HSP 2,60", 6.0, 1.3, 0.2)])
    return detecter(entree, catalogue.commun)


def test_pieces(resultat):
    pieces = {p.nom: p for p in resultat.pieces}
    assert set(pieces) == {"Chambre", "Séjour"}
    assert pieces["Chambre"].polygone.area == pytest.approx(16.00, abs=1e-6)
    assert pieces["Chambre"].polygone.length == pytest.approx(16.00, abs=1e-6)
    assert pieces["Séjour"].polygone.area == pytest.approx(16.00, abs=1e-6)
    assert pieces["Chambre"].surface_affichee == pytest.approx(16.0)
    assert "surface" not in pieces["Chambre"].alertes
    assert pieces["Séjour"].alertes["surface"].startswith("orange")  # 15,00 affichés ≠ 16,00 détectés
    assert pieces["Séjour"].hsp == pytest.approx(2.60)
    assert pieces["Chambre"].hsp is None


def test_ouvertures(resultat):
    assert len(resultat.ouvertures) == 2
    porte = next(o for o in resultat.ouvertures if o.type == "porte")
    fenetre = next(o for o in resultat.ouvertures if o.type == "fenetre")
    assert porte.largeur == pytest.approx(0.90, abs=0.011) and porte.confiance == "vert"
    assert fenetre.largeur == pytest.approx(1.20, abs=0.011) and fenetre.confiance == "vert"
    noms = {id(p): p.nom for p in resultat.pieces}
    liens = {(noms[id(resultat.pieces[i])], resultat.ouvertures[j].type) for i, j, _ in resultat.liens}
    assert liens == {("Chambre", "porte"), ("Séjour", "porte"), ("Chambre", "fenetre")}


def test_murs(resultat):
    types = {m.type for m in resultat.murs}
    assert types == {"Cloison", "Mur"}
    cloisons = [m for m in resultat.murs if m.type == "Cloison"]
    assert all(m.epaisseur == pytest.approx(0.10, abs=0.01) for m in cloisons)


def test_grande_ouverture_non_fermee_fusionne_et_alerte(catalogue):
    baie = (4.0, 0.0, 4.1, 3.5)  # 3,50 m > largeur maximale : les pièces communiquent
    entree = EntreePlan(murs=segments_murs(MURS, [baie]), autres=[], courbes=[],
                        textes=[etiquette("Cuisine", 2.0, 2.0), etiquette("Séjour", 6.0, 2.0)])
    r = detecter(entree, catalogue.commun)
    assert len(r.pieces) == 1
    assert r.pieces[0].alertes["etiquettes"].startswith("orange")


def test_local_sans_etiquette(catalogue):
    entree = EntreePlan(murs=segments_murs(MURS, [PORTE]), autres=[], courbes=[],
                        textes=[etiquette("Chambre", 2.0, 2.0)])
    r = detecter(entree, catalogue.commun)
    sans_nom = [p for p in r.pieces if p.nom.startswith("Local")]
    assert len(sans_nom) == 1 and sans_nom[0].alertes["nom"].startswith("orange")
