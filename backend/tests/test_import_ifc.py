import pytest

from app.importers.ifc.lecteur import lire_ifc


@pytest.fixture(scope="module")
def resultat(ifc_exemple, catalogue):
    return lire_ifc(ifc_exemple, catalogue.commun)


def test_niveaux(resultat):
    assert [n.nom for n in resultat.niveaux] == ["RDC"]


def test_pieces_geometrie_et_hsp(resultat):
    pieces = {p.nom_long: p for p in resultat.niveaux[0].pieces}
    assert set(pieces) == {"Chambre 1", "Séjour", "Salle de bain", "Cellier"}
    ch = pieces["Chambre 1"]
    assert ch.surface == pytest.approx(12.00, abs=1e-6)
    assert ch.perimetre == pytest.approx(14.00, abs=1e-6)
    assert ch.hsp == pytest.approx(2.50)
    assert ch.hsp_source.startswith("Qto")
    assert ch.type == "seche" and ch.logement == "Logement A01"
    assert pieces["Salle de bain"].hsp == pytest.approx(2.40)
    assert pieces["Salle de bain"].type == "humide"
    assert pieces["Cellier"].surface == pytest.approx(1.71, abs=1e-6)
    assert pieces["Cellier"].type is None  # nom ambigu
    assert ch.qto["NetFloorArea"] == pytest.approx(12.0)


def test_ouvertures(resultat):
    ouv = {o.nom: o for o in resultat.niveaux[0].ouvertures}
    assert set(ouv) == {"P1", "P2", "P3", "F1", "F2", "F3"}
    assert ouv["P1"].type == "porte" and ouv["P1"].largeur == pytest.approx(0.90)
    assert ouv["P1"].hauteur == pytest.approx(2.04)
    assert ouv["F1"].type == "fenetre" and ouv["F1"].allege == pytest.approx(0.95)
    assert ouv["P1"].mur_guid


def test_rattachement(resultat):
    niveau = resultat.niveaux[0]
    noms_p = {p.guid: p.nom_long for p in niveau.pieces}
    noms_o = {o.guid: o.nom for o in niveau.ouvertures}
    liens = {(noms_p[p], noms_o[o]) for p, o, _ in niveau.liens}
    assert liens == {("Chambre 1", "P1"), ("Séjour", "P1"), ("Chambre 1", "P2"), ("Salle de bain", "P2"),
                     ("Chambre 1", "P3"), ("Cellier", "P3"), ("Séjour", "F1"), ("Salle de bain", "F2"),
                     ("Chambre 1", "F3")}


def test_murs_et_autres(resultat):
    niveau = resultat.niveaux[0]
    cloison = next(m for m in niveau.murs if m.nom == "Cloison chambre/séjour")
    assert cloison.epaisseur == pytest.approx(0.10)
    assert cloison.longueur == pytest.approx(4.00)
    assert cloison.type == "Cloison 10"
    classes = {e.classe for e in niveau.elements}
    assert classes == {"IfcSlab", "IfcCovering"}
    dalle = next(e for e in niveau.elements if e.classe == "IfcSlab")
    assert dalle.qto["GrossVolume"] == pytest.approx(11.4)
    assert dalle.qto["Width"] == pytest.approx(0.20)


def test_fichier_illisible(tmp_path, catalogue):
    from app.importers.ifc.lecteur import ErreurImportIfc
    f = tmp_path / "faux.ifc"
    f.write_text("pas un ifc")
    with pytest.raises(ErreurImportIfc):
        lire_ifc(f, catalogue.commun)
