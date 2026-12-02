import pytest

from app.detection.echelle import (PT_EN_M, determiner_echelle, echelle_par_cotes, echelles_dans_textes)
from app.detection.primitives import Primitives, Segment, Texte

COURANTES = [20, 25, 50, 100, 200]


def texte(t, x=0.0, y=0.0, taille=8.0):
    return Texte(t, x - 10, y - taille / 2, x + 10, y + taille / 2, taille, 0.0)


@pytest.mark.parametrize("t,attendu", [
    ("Échelle : 1/50", [50]), ("ECH. 1/100", [100]), ("echelle 1:200", [200]), ("1/50", [50]),
    ("Scale 1/75", [75]), ("1/33", []), ("Plan RDC", []), ("Lot 1/2", []),
])
def test_echelle_cartouche(t, attendu):
    assert echelles_dans_textes([texte(t)], COURANTES) == attendu


def cote(valeur_texte, longueur_m, n, x0=0.0, y=0.0):
    """Ligne de cote horizontale au 1/n et son texte centré au-dessus."""
    lpt = longueur_m / (n * PT_EN_M)
    return (Segment(x0, y, x0 + lpt, y, 0.1), texte(valeur_texte, x0 + lpt / 2, y - 5))


def test_echelle_par_cotes_metres_et_cm():
    segs, txts = [], []
    for i, (t, l) in enumerate([("4,20", 4.2), ("3,10", 3.1), ("2,50", 2.5), ("1,85", 1.85)]):
        s, tx = cote(t, l, 50, x0=i * 200)
        segs.append(s); txts.append(tx)
    n, votes = echelle_par_cotes(segs, txts, votes_min=3, ecart_max_pct=1.5)
    assert n == pytest.approx(50, rel=0.005) and votes == 4
    segs2, txts2 = zip(*[cote(t, l, 100, x0=i * 200) for i, (t, l) in enumerate([("420", 4.2), ("310", 3.1), ("250", 2.5)])])
    n2, _ = echelle_par_cotes(list(segs2), list(txts2), 3, 1.5)
    assert n2 == pytest.approx(100, rel=0.005)


def test_cotes_insuffisantes():
    s, t = cote("4,20", 4.2, 50)
    assert echelle_par_cotes([s], [t], 3, 1.5) is None


def test_determiner_desaccord_cartouche_cotes(catalogue):
    params = catalogue.commun.detection_plan
    segs, txts = zip(*[cote(t, l, 50, x0=i * 200) for i, (t, l) in enumerate([("4,20", 4.2), ("3,10", 3.1), ("2,50", 2.5)])])
    prim = Primitives(1000, 800, list(segs), [], [], list(txts) + [texte("Échelle 1/100", 900, 780)])
    r = determiner_echelle(prim, params)
    assert r.n == pytest.approx(100) and r.confiance == "rouge"  # désaccord → question
    prim_ok = Primitives(1000, 800, list(segs), [], [], list(txts) + [texte("Échelle 1/50", 900, 780)])
    r2 = determiner_echelle(prim_ok, params)
    assert r2.n == pytest.approx(50) and r2.confiance == "vert" and "cotes" in r2.source


def test_aucune_echelle(catalogue):
    r = determiner_echelle(Primitives(100, 100, [], [], [], [texte("Plan RDC")]), catalogue.commun.detection_plan)
    assert r.n is None
