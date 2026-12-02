import pytest

from app.importers.dpgf.lecteur import ErreurDpgf, lire_dpgf, normaliser_unite


@pytest.mark.parametrize("brut,attendu", [("m²", "m2"), ("M2", "m2"), ("m 2", "m2"), ("ml", "ml"), ("m.l.", "ml"),
                                          ("U", "U"), ("u", "U"), ("Ens", "ens"), ("Ft", "ens"), ("m³", "m3"),
                                          ("", "")])
def test_unites(brut, attendu):
    assert normaliser_unite(brut) == attendu


def test_dpgf_moe(dpgf_exemples):
    d, _ = dpgf_exemples
    r = lire_dpgf(d / "dpgf_peinture_moe.xlsx")
    codes = [a.code for a in r.articles]
    assert codes == ["09.1.1", "09.1.2", "09.2.1", "09.2.2", "09.2.3", "09.2.4", "09.3.1", "09.3.2", "09.4.1", "09.5.1"]
    a = next(x for x in r.articles if x.code == "09.2.1")
    assert a.libelle.endswith("des pièces sèches (séjours, chambres, dégagements)")  # description rattachée
    assert a.unite == "m2" and a.quantite == pytest.approx(420.5)
    assert a.chapitre == "09.2 PEINTURES INTÉRIEURES" and a.lot.startswith("09")
    assert next(x for x in r.articles if x.code == "09.3.2").unite == "ml"


def test_dpgf_entreprise_csv(dpgf_exemples):
    d, _ = dpgf_exemples
    r = lire_dpgf(d / "dpgf_peinture_entreprise.csv")
    assert [a.code for a in r.articles] == ["P1", "P2", "P3", "P4", "P5", "P6"]
    p2 = r.articles[1]
    assert p2.libelle == "Murs pièces d'eau : peinture glycéro satinée"  # accents relus en Windows-1252
    assert p2.quantite == pytest.approx(176.0)
    assert r.articles[4].quantite is None  # « PM »


def test_dpgf_bailleur(dpgf_exemples):
    d, _ = dpgf_exemples
    r = lire_dpgf(d / "dpgf_peinture_bailleur.xlsx")
    assert [a.code for a in r.articles][:3] == ["PB-01", "PB-02", "PB-10"]
    assert len(r.articles) == 9
    assert {"pu", "montant", "code"} <= r.colonnes.keys()  # en-tête sur deux lignes, code en dernière colonne
    pb13 = next(a for a in r.articles if a.code == "PB-13")
    assert pb13.libelle == "Idem plafonds locaux humides" and pb13.chapitre == "REVÊTEMENTS MURAUX ET PLAFONDS"
    assert next(a for a in r.articles if a.code == "PB-22").unite == "U"


def test_fichier_sans_entete(tmp_path):
    f = tmp_path / "x.csv"
    f.write_text("a;b\n1;2\n", encoding="utf-8")
    with pytest.raises(ErreurDpgf, match="en-tête"):
        lire_dpgf(f)
