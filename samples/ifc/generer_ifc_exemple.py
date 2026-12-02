"""Génère samples/ifc/logement_exemple.ifc : un logement simple aux cotes rondes.

Pièces (dimensions intérieures, m)         HSP
  01 Chambre 1        4,00 × 3,00          2,50
  02 Séjour           5,00 × 4,00          2,50
  03 Salle de bain    2,00 × 2,50          2,40
  04 Cellier          1,90 × 0,90          2,50   (nom ambigu → question sèche/humide)
Ouvertures
  P1 porte 0,90 × 2,04  Chambre ↔ Séjour
  P2 porte 0,80 × 2,04  Chambre ↔ Salle de bain
  P3 porte 0,70 × 2,04  Chambre ↔ Cellier
  F1 fenêtre 1,20 × 1,25 allège 0,95  Séjour
  F2 fenêtre 0,60 × 0,60 allège 1,50  Salle de bain (0,36 m² < seuil)
  F3 fenêtre 1,00 × 1,25 allège 0,95  Chambre
Usage : python samples/ifc/generer_ifc_exemple.py [chemin_sortie]
"""
from __future__ import annotations

import sys
from pathlib import Path

import ifcopenshell
import ifcopenshell.api.aggregate
import ifcopenshell.api.context
import ifcopenshell.api.group
import ifcopenshell.api.pset
import ifcopenshell.api.root
import ifcopenshell.api.spatial
import ifcopenshell.api.unit
import ifcopenshell.guid

PIECES = [
    # nom, nom long, (xmin, ymin, xmax, ymax), hsp
    ("01", "Chambre 1", (0.0, 0.0, 4.0, 3.0), 2.50),
    ("02", "Séjour", (4.1, 0.0, 9.1, 4.0), 2.50),
    ("03", "Salle de bain", (0.0, 3.1, 2.0, 5.6), 2.40),
    ("04", "Cellier", (2.1, 3.1, 4.0, 4.0), 2.50),
]
MURS = [
    # nom, type, rectangle
    ("Mur sud", "Voile BA 20", (-0.2, -0.2, 9.3, 0.0)),
    ("Mur ouest", "Voile BA 20", (-0.2, 0.0, 0.0, 5.8)),
    ("Mur est", "Voile BA 20", (9.1, 0.0, 9.3, 4.2)),
    ("Mur nord séjour", "Voile BA 20", (4.0, 4.0, 9.1, 4.2)),
    ("Mur nord SdB", "Voile BA 20", (-0.2, 5.6, 2.2, 5.8)),
    ("Mur est SdB", "Voile BA 20", (2.0, 4.0, 2.2, 5.6)),
    ("Mur nord cellier", "Voile BA 20", (2.2, 4.0, 4.0, 4.2)),
    ("Cloison chambre/séjour", "Cloison 10", (4.0, 0.0, 4.1, 4.0)),
    ("Cloison chambre/nord", "Cloison 10", (0.0, 3.0, 4.0, 3.1)),
    ("Cloison SdB/cellier", "Cloison 10", (2.0, 3.1, 2.1, 4.0)),
]
OUVERTURES = [
    # nom, classe, mur, rectangle emprise (dans l'épaisseur du mur), largeur, hauteur, allège
    ("P1", "IfcDoor", "Cloison chambre/séjour", (4.0, 1.05, 4.1, 1.95), 0.90, 2.04, 0.0),
    ("P2", "IfcDoor", "Cloison chambre/nord", (0.6, 3.0, 1.4, 3.1), 0.80, 2.04, 0.0),
    ("P3", "IfcDoor", "Cloison chambre/nord", (2.65, 3.0, 3.35, 3.1), 0.70, 2.04, 0.0),
    ("F1", "IfcWindow", "Mur sud", (6.0, -0.2, 7.2, 0.0), 1.20, 1.25, 0.95),
    ("F2", "IfcWindow", "Mur ouest", (-0.2, 4.05, 0.0, 4.65), 0.60, 0.60, 1.50),
    ("F3", "IfcWindow", "Mur sud", (1.5, -0.2, 2.5, 0.0), 1.00, 1.25, 0.95),
]
HAUTEUR_ETAGE = 2.70
MM = 1000.0  # les cotes ci-dessus sont en mètres, le fichier est écrit en millimètres


def generer(sortie: Path) -> Path:
    f = ifcopenshell.file(schema="IFC4")
    projet = ifcopenshell.api.root.create_entity(f, ifc_class="IfcProject", name="Exemple MétréLocal")
    # Unités projet comme un export Revit courant : longueurs en mm, surfaces en m², volumes en m³.
    ifcopenshell.api.unit.assign_unit(f)
    modele = ifcopenshell.api.context.add_context(f, context_type="Model")
    corps = ifcopenshell.api.context.add_context(f, context_type="Model", context_identifier="Body",
                                                 target_view="MODEL_VIEW", parent=modele)
    site = ifcopenshell.api.root.create_entity(f, ifc_class="IfcSite", name="Site")
    batiment = ifcopenshell.api.root.create_entity(f, ifc_class="IfcBuilding", name="Bâtiment A")
    rdc = ifcopenshell.api.root.create_entity(f, ifc_class="IfcBuildingStorey", name="RDC")
    rdc.Elevation = 0.0
    ifcopenshell.api.aggregate.assign_object(f, relating_object=projet, products=[site])
    ifcopenshell.api.aggregate.assign_object(f, relating_object=site, products=[batiment])
    ifcopenshell.api.aggregate.assign_object(f, relating_object=batiment, products=[rdc])

    origine = f.createIfcAxis2Placement3D(f.createIfcCartesianPoint((0.0, 0.0, 0.0)))
    place_rdc = f.createIfcLocalPlacement(None, origine)
    rdc.ObjectPlacement = place_rdc

    def placement():
        return f.createIfcLocalPlacement(place_rdc, f.createIfcAxis2Placement3D(
            f.createIfcCartesianPoint((0.0, 0.0, 0.0))))

    def boite(rect, z0, h):
        x0, y0, x1, y1 = rect
        pts = [f.createIfcCartesianPoint((x * MM, y * MM))
               for x, y in [(x0, y0), (x1, y0), (x1, y1), (x0, y1), (x0, y0)]]
        profil = f.createIfcArbitraryClosedProfileDef("AREA", None, f.createIfcPolyline(pts))
        pos = f.createIfcAxis2Placement3D(f.createIfcCartesianPoint((0.0, 0.0, z0 * MM)))
        solide = f.createIfcExtrudedAreaSolid(profil, pos, f.createIfcDirection((0.0, 0.0, 1.0)), h * MM)
        rep = f.createIfcShapeRepresentation(corps, "Body", "SweptSolid", [solide])
        return f.createIfcProductDefinitionShape(None, None, [rep])

    def qto(element, nom, valeurs):
        q = ifcopenshell.api.pset.add_qto(f, product=element, name=nom)
        ifcopenshell.api.pset.edit_qto(f, qto=q, properties=valeurs)

    espaces = []
    for nom, nom_long, rect, hsp in PIECES:
        e = ifcopenshell.api.root.create_entity(f, ifc_class="IfcSpace", name=nom)
        e.LongName = nom_long
        e.ObjectPlacement = placement()
        e.Representation = boite(rect, 0.0, hsp)
        x0, y0, x1, y1 = rect
        qto(e, "Qto_SpaceBaseQuantities", {
            "NetFloorArea": round((x1 - x0) * (y1 - y0), 4),
            "NetPerimeter": round(2 * ((x1 - x0) + (y1 - y0)) * MM, 1),
            "Height": hsp * MM,
        })
        espaces.append(e)
    ifcopenshell.api.aggregate.assign_object(f, relating_object=rdc, products=espaces)
    logement = ifcopenshell.api.root.create_entity(f, ifc_class="IfcZone", name="Logement A01")
    ifcopenshell.api.group.assign_group(f, products=espaces, group=logement)

    murs = {}
    types_mur = {}
    for nom, type_nom, rect in MURS:
        m = ifcopenshell.api.root.create_entity(f, ifc_class="IfcWall", name=nom)
        m.ObjectPlacement = placement()
        m.Representation = boite(rect, 0.0, HAUTEUR_ETAGE)
        if type_nom not in types_mur:
            types_mur[type_nom] = ifcopenshell.api.root.create_entity(f, ifc_class="IfcWallType", name=type_nom)
        f.createIfcRelDefinesByType(ifcopenshell.guid.new(), None, None, None, [m], types_mur[type_nom])
        murs[nom] = m
    ifcopenshell.api.spatial.assign_container(f, relating_structure=rdc, products=list(murs.values()))

    menuiseries = []
    for nom, classe, mur, rect, larg, haut, allege in OUVERTURES:
        ouv = ifcopenshell.api.root.create_entity(f, ifc_class="IfcOpeningElement", name=f"Réservation {nom}")
        ouv.ObjectPlacement = placement()
        ouv.Representation = boite(rect, allege, haut)
        f.createIfcRelVoidsElement(ifcopenshell.guid.new(), None, None, None, murs[mur], ouv)
        el = ifcopenshell.api.root.create_entity(f, ifc_class=classe, name=nom)
        el.ObjectPlacement = placement()
        x0, y0, x1, y1 = rect
        if x1 - x0 < y1 - y0:  # mur orienté selon y : menuiserie au milieu de l'épaisseur
            xm = (x0 + x1) / 2
            corps_rect = (xm - 0.025, y0, xm + 0.025, y1)
        else:
            ym = (y0 + y1) / 2
            corps_rect = (x0, ym - 0.025, x1, ym + 0.025)
        el.Representation = boite(corps_rect, allege, haut)
        el.OverallWidth = larg * MM
        el.OverallHeight = haut * MM
        f.createIfcRelFillsElement(ifcopenshell.guid.new(), None, None, None, ouv, el)
        menuiseries.append(el)
    ifcopenshell.api.spatial.assign_container(f, relating_structure=rdc, products=menuiseries)

    dalle = ifcopenshell.api.root.create_entity(f, ifc_class="IfcSlab", name="Dalle RDC")
    dalle.PredefinedType = "FLOOR"
    dalle.ObjectPlacement = placement()
    dalle.Representation = boite((-0.2, -0.2, 9.3, 5.8), -0.20, 0.20)
    qto(dalle, "Qto_SlabBaseQuantities", {"Width": 0.20 * MM, "GrossArea": round(9.5 * 6.0, 4),
                                           "GrossVolume": round(9.5 * 6.0 * 0.20, 4)})
    revetement = ifcopenshell.api.root.create_entity(f, ifc_class="IfcCovering", name="Carrelage SdB")
    revetement.PredefinedType = "FLOORING"
    revetement.ObjectPlacement = placement()
    revetement.Representation = boite((0.0, 3.1, 2.0, 5.6), 0.0, 0.01)
    qto(revetement, "Qto_CoveringBaseQuantities", {"NetArea": 5.0})
    ifcopenshell.api.spatial.assign_container(f, relating_structure=rdc, products=[dalle, revetement])

    sortie.parent.mkdir(parents=True, exist_ok=True)
    f.write(str(sortie))
    return sortie


if __name__ == "__main__":
    cible = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).with_name("logement_exemple.ifc")
    print(generer(cible))
