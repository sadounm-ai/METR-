from pathlib import Path

import pytest

from app.rules_engine.chargeur import ErreurRegles, charger_dossier, charger_fichier_lot

RULES = Path(__file__).resolve().parents[2] / "rules"


def test_charge_peinture_et_commun():
    cat = charger_dossier(RULES)
    assert "peinture" in cat.lots
    lot = cat.lots["peinture"]
    assert lot.lot.startswith("09")
    codes = {r.code for r in lot.regles}
    assert {"peinture.murs.seches", "peinture.murs.humides", "peinture.plafonds.seches",
            "peinture.plafonds.humides"} <= codes
    murs = next(r for r in lot.regles if r.code == "peinture.murs.seches")
    assert murs.formule == "perimetre * hsp"
    assert murs.deductions[0].seuil_m2 == 0.50
    assert cat.commun.hsp_par_defaut > 0
    assert "salle de bain" in cat.commun.classification["humide"]


def test_formule_avec_variable_inconnue_refusee(tmp_path):
    f = tmp_path / "x.yaml"
    f.write_text('lot: "X"\nregles:\n  - code: x\n    ouvrage: X\n    unite: m2\n    formule: "volume * 2"\n',
                 encoding="utf-8")
    with pytest.raises(ErreurRegles, match="volume"):
        charger_fichier_lot(f)


def test_tableaux_sans_profondeur_refuse(tmp_path):
    f = tmp_path / "x.yaml"
    f.write_text('lot: "X"\nregles:\n  - code: x\n    ouvrage: X\n    unite: m2\n    formule: "surface"\n'
                 '    deductions:\n      - objet: ouverture\n        seuil_m2: 0.5\n        ajouter_tableaux: true\n',
                 encoding="utf-8")
    with pytest.raises(ErreurRegles, match="profondeur"):
        charger_fichier_lot(f)
