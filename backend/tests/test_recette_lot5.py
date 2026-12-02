"""Recette du lot 5 (CDC §8, §7.1) : banc de précision atteint sur les plans scannés (écart global ≤ 5 % après
correction des alertes rouges, ≥ 90 % des pièces) et sur le DXF."""
import shutil
import sys
from pathlib import Path

import pytest

RACINE = Path(__file__).resolve().parents[2]
for d in ("benchmark", "samples/pdf", "samples/scans", "samples/dxf"):
    sys.path.insert(0, str(RACINE / d))


@pytest.mark.skipif(not shutil.which("tesseract"), reason="Tesseract absent : OCR indisponible")
def test_recette_lot5(tmp_path):
    import generer_dxf_exemple
    import generer_plans_reference as g
    import generer_scans
    from banc_precision import executer
    g.DOSSIER, g.RACINE = tmp_path / "plans", tmp_path
    (tmp_path / "benchmark").mkdir()
    reference = g.generer()
    generer_scans.generer(g.DOSSIER, tmp_path / "scans", reference)
    generer_dxf_exemple.generer(tmp_path / "dxf" / "logement_T3.dxf")
    generer_dxf_exemple.ajouter_reference(reference)
    resultats = executer(reference, [g.DOSSIER, tmp_path / "scans", tmp_path / "dxf"], filtre="")
    scans = [r for r in resultats if r.nature == "scan"]
    assert len(scans) == 6 and any(r.nature == "dxf" for r in resultats)
    for r in resultats:
        assert r.conforme, (r.fichier, r.taux_detection, r.ecart_global, [(l.reference, l.ecart_pct) for l in r.lignes])
    assert max(r.ecart_global for r in scans) <= 5.0
