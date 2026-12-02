"""Critère de recette du lot 2 (CDC §8) : 3 plans vectoriels, ≥ 90 % des pièces détectées, écart ≤ 3 %."""
import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RACINE / "benchmark"))
sys.path.insert(0, str(RACINE / "samples" / "pdf"))


def test_recette_lot2(tmp_path):
    import generer_plans_reference as g
    from banc_precision import executer
    g.DOSSIER = tmp_path / "plans"
    g.RACINE = tmp_path  # reference.xlsx écrit dans tmp_path/benchmark
    (tmp_path / "benchmark").mkdir()
    reference = g.generer()
    resultats = executer(reference, g.DOSSIER)
    assert len(resultats) == 3
    for r in resultats:
        assert r.taux_detection >= 90, (r.fichier, r.lignes)
        assert r.ecart_global <= 3, (r.fichier, r.ecart_global)
        assert not r.calage_manuel, r.fichier  # échelle trouvée seule (cartouche ou cotes)
