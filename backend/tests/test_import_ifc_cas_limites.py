"""Pièce en L sans Qto, unités en mètres : emprise exacte et HSP géométrique signalée."""
import ifcopenshell
import ifcopenshell.api.aggregate
import ifcopenshell.api.context
import ifcopenshell.api.owner.settings as reglages_owner
import ifcopenshell.api.root
import ifcopenshell.api.unit
import pytest

from app.importers.ifc.lecteur import lire_ifc


@pytest.fixture()
def ifc_en_l(tmp_path, monkeypatch):
    f = ifcopenshell.file(schema="IFC2X3")
    org = f.createIfcOrganization(Name="Test")
    user = f.createIfcPersonAndOrganization(f.createIfcPerson(FamilyName="Test"), org)
    appli = f.createIfcApplication(org, "1", "Test", "test")
    monkeypatch.setattr(reglages_owner, "get_user", lambda _f: user)
    monkeypatch.setattr(reglages_owner, "get_application", lambda _f: appli)
    projet = ifcopenshell.api.root.create_entity(f, ifc_class="IfcProject", name="L")
    ifcopenshell.api.unit.assign_unit(f, length={"is_metric": True, "raw": "METERS"})
    ctx = ifcopenshell.api.context.add_context(f, context_type="Model")
    corps = ifcopenshell.api.context.add_context(f, context_type="Model", context_identifier="Body",
                                                 target_view="MODEL_VIEW", parent=ctx)
    niveau = ifcopenshell.api.root.create_entity(f, ifc_class="IfcBuildingStorey", name="R+1")
    niveau.Elevation = 3.0
    ifcopenshell.api.aggregate.assign_object(f, relating_object=projet, products=[niveau])
    place = f.createIfcLocalPlacement(None, f.createIfcAxis2Placement3D(f.createIfcCartesianPoint((0.0, 0.0, 3.0))))
    niveau.ObjectPlacement = place
    # L : 6 × 4 moins 3 × 2 → 18 m², périmètre 20 m
    pts = [(0, 0), (6, 0), (6, 2), (3, 2), (3, 4), (0, 4), (0, 0)]
    profil = f.createIfcArbitraryClosedProfileDef(
        "AREA", None, f.createIfcPolyline([f.createIfcCartesianPoint((float(x), float(y))) for x, y in pts]))
    solide = f.createIfcExtrudedAreaSolid(profil, f.createIfcAxis2Placement3D(f.createIfcCartesianPoint((0., 0., 0.))),
                                          f.createIfcDirection((0., 0., 1.)), 2.6)
    e = ifcopenshell.api.root.create_entity(f, ifc_class="IfcSpace", name="12")
    e.LongName = "Séjour / Cuisine"
    e.ObjectPlacement = f.createIfcLocalPlacement(place, f.createIfcAxis2Placement3D(f.createIfcCartesianPoint((0., 0., 0.))))
    e.Representation = f.createIfcProductDefinitionShape(None, None, [
        f.createIfcShapeRepresentation(corps, "Body", "SweptSolid", [solide])])
    ifcopenshell.api.aggregate.assign_object(f, relating_object=niveau, products=[e])
    chemin = tmp_path / "l.ifc"
    f.write(str(chemin))
    return chemin


def test_piece_en_l(ifc_en_l, catalogue):
    res = lire_ifc(ifc_en_l, catalogue.commun)
    (niveau,) = res.niveaux
    assert niveau.nom == "R+1" and niveau.elevation == pytest.approx(3.0)
    (p,) = niveau.pieces
    assert p.surface == pytest.approx(18.0)
    assert p.perimetre == pytest.approx(20.0)
    assert p.hsp == pytest.approx(2.6)
    assert p.hsp_source == "hauteur géométrique de l'IfcSpace"
    assert p.alertes["hsp"].startswith("orange")
    assert p.type is None  # « Séjour / Cuisine » : sèche ET humide → question
