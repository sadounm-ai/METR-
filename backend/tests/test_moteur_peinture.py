"""Cas calculés à la main (CDC, méthode de travail §2)."""
import pytest

from app.metre.moteur import DonneeManquante, OuvertureCalc, PieceCalc, calculer
from app.rules_engine.schemas import DeductionDef, RegleDef

MURS_SECHES = RegleDef(
    code="peinture.murs.seches", ouvrage="Peinture murs pièces sèches", unite="m2",
    filtre_pieces={"type": "seche"}, formule="perimetre * hsp",
    deductions=[DeductionDef(objet="ouverture", seuil_m2=0.50, ajouter_tableaux=False)],
    article_dpgf_defaut="09.02.01",
)
PLAFONDS = RegleDef(code="peinture.plafonds", ouvrage="Peinture plafonds", unite="m2", formule="surface")
BOISERIES = RegleDef(code="peinture.boiseries", ouvrage="Peinture portes (1 face)", unite="m2",
                     portee="ouverture", filtre_ouvertures={"type": "porte"}, formule="largeur * hauteur")

PORTE = OuvertureCalc(id=1, type="porte", nom="P1", largeur=0.90, hauteur=2.04)


def chambre(*ouvertures, hsp=2.50, type_piece="seche"):
    return PieceCalc(id=10, nom="Chambre", surface=12.0, perimetre=14.0, hsp=hsp, type=type_piece,
                     ouvertures=list(ouvertures))


def test_murs_brut_sans_ouverture():
    (ligne,) = calculer(MURS_SECHES, chambre())
    assert ligne.quantite_brute == pytest.approx(35.00)
    assert ligne.quantite == pytest.approx(35.00)
    assert round(ligne.quantite, 2) == 35.00


def test_murs_net_porte_deduite():
    (ligne,) = calculer(MURS_SECHES, chambre(PORTE))
    assert ligne.quantite_brute == pytest.approx(35.00)
    assert ligne.quantite == pytest.approx(33.164)
    assert round(ligne.quantite, 2) == 33.16
    assert len(ligne.deductions) == 1 and ligne.deductions[0].deduite
    assert "14,00" in ligne.formule_detail and "2,50" in ligne.formule_detail
    assert "= 35,00 m²" in ligne.formule_detail
    assert "33,16" in ligne.formule_detail


def test_seuil_petit_vide_non_deduit():
    vasistas = OuvertureCalc(id=2, type="fenetre", nom="F1", largeur=0.60, hauteur=0.60)  # 0,36 m²
    (ligne,) = calculer(MURS_SECHES, chambre(vasistas))
    assert ligne.quantite == pytest.approx(35.00)
    assert not ligne.deductions[0].deduite
    assert "non déduit" in ligne.formule_detail


def test_seuil_egal_non_deduit():
    pile = OuvertureCalc(id=3, type="fenetre", nom="F", largeur=0.50, hauteur=1.00)  # 0,50 m² pile
    (ligne,) = calculer(MURS_SECHES, chambre(pile))
    assert ligne.quantite == pytest.approx(35.00)


def test_tableaux_ajoutes():
    regle = MURS_SECHES.model_copy(update={"deductions": [
        DeductionDef(objet="ouverture", seuil_m2=0.50, ajouter_tableaux=True, profondeur_tableaux_m=0.20)]})
    (ligne,) = calculer(regle, chambre(PORTE))
    # 35,00 - 1,836 + (2 x 2,04 + 0,90) x 0,20 = 33,164 + 0,996 = 34,16
    assert ligne.quantite == pytest.approx(34.16)


def test_types_deduits_limites():
    regle = MURS_SECHES.model_copy(update={"deductions": [
        DeductionDef(objet="ouverture", types=["fenetre"], seuil_m2=0.50)]})
    (ligne,) = calculer(regle, chambre(PORTE))
    assert ligne.quantite == pytest.approx(35.00)


def test_filtre_type_piece():
    assert calculer(MURS_SECHES, chambre(type_piece="humide")) == []


def test_plafond_surface():
    (ligne,) = calculer(PLAFONDS, chambre(PORTE))
    assert ligne.quantite == pytest.approx(12.00)


def test_boiseries_une_ligne_par_porte():
    fenetre = OuvertureCalc(id=4, type="fenetre", nom="F", largeur=1.0, hauteur=1.25)
    lignes = calculer(BOISERIES, chambre(PORTE, fenetre))
    assert len(lignes) == 1
    assert lignes[0].ouverture_id == 1
    assert lignes[0].quantite == pytest.approx(1.836)


def test_hsp_manquante_leve_exception():
    with pytest.raises(DonneeManquante) as exc:
        calculer(MURS_SECHES, chambre(hsp=None))
    assert exc.value.champ == "hsp"


def test_deduction_ne_rend_pas_negatif():
    grande = OuvertureCalc(id=5, type="fenetre", nom="Baie", largeur=10.0, hauteur=5.0)
    (ligne,) = calculer(MURS_SECHES, chambre(grande))
    assert ligne.quantite == 0.0
    assert ligne.alerte
