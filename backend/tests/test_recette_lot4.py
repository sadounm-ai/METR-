"""Recette du lot 4 (CDC §8) : ≥ 80 % des rattachements proposés sont justes (banc sur les DPGF de référence) ;
le journal de toutes les actions de l'assistant est vérifié dans test_assistant.py."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "benchmark"))


def test_recette_lot4(dpgf_exemples):
    from banc_rattachement import SEUIL_RECETTE_PCT, executer
    dossier, reference = dpgf_exemples
    res = executer(reference, dossier)
    assert res["proposees"] == 15
    assert res["precision_pct"] >= SEUIL_RECETTE_PCT, [l for l in res["lignes"] if not l["juste"]]
