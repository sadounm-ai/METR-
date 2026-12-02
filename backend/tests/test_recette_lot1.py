"""Critère de recette du lot 1 (CDC §8) automatisé."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "benchmark"))


def test_recette_lot1():
    from recette_lot1 import executer
    res = executer()
    assert len(res["lignes"]) == 8
    assert res["conformes"] == len(res["lignes"]), res["lignes"]
    assert res["ecart_max_pct"] <= res["tolerance_pct"]
