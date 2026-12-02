"""Lecture d'une maquette IFC (2x3, 4) : IfcSpace, IfcWall, IfcDoor, IfcWindow, IfcSlab, IfcCovering et Qto.

Fonction pure (pas de base de données) : renvoie des structures en mètres, par niveau.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from pathlib import Path

import ifcopenshell
import ifcopenshell.geom
import ifcopenshell.util.element as uel
import ifcopenshell.util.unit as uunit
from shapely.geometry import LineString, Polygon
from shapely.ops import unary_union

from app.detection.classification import classer_piece
from app.detection.rattachement import associer_ouvertures
from app.rules_engine.schemas import CommunDef

CLASSES_MUR = ("IfcWall",)  # IfcWallStandardCase hérite d'IfcWall
CLASSES_AUTRES = ("IfcSlab", "IfcCovering")
SANS_NIVEAU = "Sans niveau"


class ErreurImportIfc(ValueError):
    pass


@dataclass
class PieceIfc:
    guid: str
    nom: str
    nom_long: str
    polygone: Polygon
    surface: float
    perimetre: float
    hsp: float | None
    hsp_source: str
    type: str | None
    logement: str
    qto: dict[str, float]
    alertes: dict[str, str] = field(default_factory=dict)


@dataclass
class MurIfc:
    guid: str
    nom: str
    type: str
    emprise: Polygon
    axe: LineString
    epaisseur: float
    longueur: float
    hauteur: float | None
    qto: dict[str, float]


@dataclass
class OuvertureIfc:
    guid: str
    nom: str
    type: str  # porte, fenetre
    largeur: float | None
    hauteur: float | None
    allege: float | None
    emprise: Polygon | None
    mur_guid: str


@dataclass
class ElementAutreIfc:
    guid: str
    classe: str
    nom: str
    type: str
    qto: dict[str, float]
    emprise: Polygon | None


@dataclass
class NiveauIfc:
    nom: str
    elevation: float
    pieces: list[PieceIfc] = field(default_factory=list)
    murs: list[MurIfc] = field(default_factory=list)
    ouvertures: list[OuvertureIfc] = field(default_factory=list)
    elements: list[ElementAutreIfc] = field(default_factory=list)
    liens: list[tuple[str, str, float]] = field(default_factory=list)  # (guid pièce, guid ouverture, contact)


@dataclass
class ResultatIfc:
    schema: str
    niveaux: list[NiveauIfc]
    avertissements: list[str] = field(default_factory=list)


class _Geom:
    def __init__(self):
        self.settings = ifcopenshell.geom.settings()
        self.settings.set("use-world-coords", True)

    def forme(self, element) -> tuple[Polygon | None, float, float]:
        """Emprise au sol (union des triangles projetés), z min et z max, en mètres."""
        try:
            shape = ifcopenshell.geom.create_shape(self.settings, element)
        except Exception:  # géométrie absente ou invalide
            return None, math.nan, math.nan
        v = shape.geometry.verts
        faces = shape.geometry.faces
        pts = [(v[i], v[i + 1], v[i + 2]) for i in range(0, len(v), 3)]
        triangles = []
        for i in range(0, len(faces), 3):
            tri = Polygon([pts[faces[i]][:2], pts[faces[i + 1]][:2], pts[faces[i + 2]][:2]])
            if tri.area > 1e-9:
                triangles.append(tri)
        zs = [p[2] for p in pts]
        if not triangles:
            return None, min(zs, default=math.nan), max(zs, default=math.nan)
        emprise = unary_union(triangles).buffer(0)
        if emprise.geom_type == "MultiPolygon":
            emprise = max(emprise.geoms, key=lambda g: g.area)
        return _nettoyer(emprise), min(zs), max(zs)


def _nettoyer(poly: Polygon) -> Polygon:
    """Arrondit au 1/10 mm et supprime les sommets alignés (artefacts de triangulation)."""
    poly = Polygon([(round(x, 4), round(y, 4)) for x, y in poly.exterior.coords],
                   [[(round(x, 4), round(y, 4)) for x, y in r.coords] for r in poly.interiors])
    return poly.simplify(1e-5, preserve_topology=True)


def _qto(element, echelles: dict[str, float]) -> dict[str, float]:
    resultat: dict[str, float] = {}
    for rel in getattr(element, "IsDefinedBy", []) or []:
        if not rel.is_a("IfcRelDefinesByProperties"):
            continue
        definition = rel.RelatingPropertyDefinition
        if not definition.is_a("IfcElementQuantity"):
            continue
        for q in definition.Quantities:
            if q.is_a("IfcQuantityLength"):
                resultat[q.Name] = q.LengthValue * echelles["L"]
            elif q.is_a("IfcQuantityArea"):
                resultat[q.Name] = q.AreaValue * echelles["A"]
            elif q.is_a("IfcQuantityVolume"):
                resultat[q.Name] = q.VolumeValue * echelles["V"]
            elif q.is_a("IfcQuantityCount"):
                resultat[q.Name] = float(q.CountValue)
    return resultat


def _niveau(element) -> object | None:
    conteneur = uel.get_container(element)
    if conteneur is None:
        parent = uel.get_aggregate(element)
        while parent is not None and not parent.is_a("IfcBuildingStorey"):
            parent = uel.get_aggregate(parent)
        conteneur = parent
    if conteneur is not None and not conteneur.is_a("IfcBuildingStorey"):
        conteneur = None
    return conteneur


def _nom_type(element) -> str:
    t = uel.get_type(element)
    return (t.Name or "") if t is not None else (getattr(element, "ObjectType", None) or "")


def _logement(espace) -> str:
    for rel in getattr(espace, "HasAssignments", []) or []:
        if rel.is_a("IfcRelAssignsToGroup") and rel.RelatingGroup.is_a("IfcZone"):
            return rel.RelatingGroup.Name or ""
    return ""


def _axe_mur(emprise: Polygon) -> tuple[LineString, float, float]:
    rect = emprise.minimum_rotated_rectangle
    c = list(rect.exterior.coords)[:4]
    d01 = math.dist(c[0], c[1])
    d12 = math.dist(c[1], c[2])
    if d01 >= d12:
        a = ((c[1][0] + c[2][0]) / 2, (c[1][1] + c[2][1]) / 2)
        b = ((c[3][0] + c[0][0]) / 2, (c[3][1] + c[0][1]) / 2)
        return LineString([b, a]), round(d01, 4), round(d12, 4)
    a = ((c[0][0] + c[1][0]) / 2, (c[0][1] + c[1][1]) / 2)
    b = ((c[2][0] + c[3][0]) / 2, (c[2][1] + c[3][1]) / 2)
    return LineString([a, b]), round(d12, 4), round(d01, 4)


def lire_ifc(chemin: Path, commun: CommunDef) -> ResultatIfc:
    try:
        f = ifcopenshell.open(str(chemin))
    except Exception as exc:
        raise ErreurImportIfc(f"Fichier IFC illisible : {exc}") from exc
    if not f.by_type("IfcProject"):
        raise ErreurImportIfc("Fichier IFC sans IfcProject : maquette invalide")

    echelles = {"L": uunit.calculate_unit_scale(f), "A": uunit.calculate_unit_scale(f, "AREAUNIT"),
                "V": uunit.calculate_unit_scale(f, "VOLUMEUNIT")}
    geom = _Geom()
    det = commun.detection
    niveaux: dict[int, NiveauIfc] = {}
    avertissements: list[str] = []

    def niveau_de(element) -> NiveauIfc:
        n = _niveau(element)
        cle = n.id() if n is not None else 0
        if cle not in niveaux:
            niveaux[cle] = NiveauIfc(nom=(n.Name or f"Niveau {cle}") if n is not None else SANS_NIVEAU,
                                     elevation=((n.Elevation or 0.0) * echelles["L"]) if n is not None else 0.0)
        return niveaux[cle]


    for e in f.by_type("IfcSpace"):
        niveau = niveau_de(e)
        poly, zmin, zmax = geom.forme(e)
        nom_long = e.LongName or e.Name or ""
        if poly is None:
            avertissements.append(f"Pièce « {nom_long} » ({e.GlobalId}) sans géométrie : ignorée")
            continue
        qto = _qto(e, echelles)
        alertes: dict[str, str] = {}
        if qto.get("FinishCeilingHeight"):
            hsp, source = qto["FinishCeilingHeight"], "Qto FinishCeilingHeight"
        elif qto.get("Height"):
            hsp, source = qto["Height"], "Qto Height"
        elif not math.isnan(zmax - zmin) and zmax - zmin > 0:
            hsp, source = round(zmax - zmin, 4), "hauteur géométrique de l'IfcSpace"
            alertes["hsp"] = "orange:HSP déduite de la hauteur géométrique de l'espace, à vérifier"
        else:
            hsp, source = None, "absente"
        surface, perimetre = poly.area, poly.length
        if qto.get("NetFloorArea"):
            ecart = abs(surface - qto["NetFloorArea"]) / qto["NetFloorArea"] * 100
            if ecart > det.ecart_qto_tolerance_pct:
                alertes["surface"] = (f"orange:surface géométrique {surface:.2f} m² ≠ Qto NetFloorArea "
                                      f"{qto['NetFloorArea']:.2f} m² (écart {ecart:.1f} %)")
        type_piece = classer_piece(nom_long, commun.classification)
        if type_piece is None and e.Name and e.Name != nom_long:
            type_piece = classer_piece(e.Name, commun.classification)
        niveau.pieces.append(PieceIfc(
            guid=e.GlobalId, nom=e.Name or "", nom_long=nom_long, polygone=poly, surface=surface,
            perimetre=perimetre, hsp=hsp, hsp_source=source, type=type_piece, logement=_logement(e),
            qto=qto, alertes=alertes))

    for e in f.by_type("IfcWall"):
        niveau = niveau_de(e)
        poly, zmin, zmax = geom.forme(e)
        if poly is None:
            avertissements.append(f"Mur « {e.Name} » ({e.GlobalId}) sans géométrie : ignoré")
            continue
        axe, longueur, epaisseur = _axe_mur(poly)
        qto = _qto(e, echelles)
        hauteur = qto.get("Height") or (round(zmax - zmin, 4) if not math.isnan(zmax - zmin) else None)
        niveau.murs.append(MurIfc(e.GlobalId, e.Name or "", _nom_type(e), poly, axe,
                                  qto.get("Width") or epaisseur, qto.get("Length") or longueur, hauteur, qto))

    for classe, type_ouv in (("IfcDoor", "porte"), ("IfcWindow", "fenetre")):
        for e in f.by_type(classe):
            niveau = niveau_de(e)
            mur_guid, emprise = "", None
            remplit = getattr(e, "FillsVoids", None) or []
            if remplit:
                reservation = remplit[0].RelatingOpeningElement
                emprise, _, _ = geom.forme(reservation)
                if reservation.VoidsElements:
                    mur_guid = reservation.VoidsElements[0].RelatingBuildingElement.GlobalId
            corps, zmin, _ = geom.forme(e)
            if emprise is None:
                emprise = corps
            largeur = e.OverallWidth * echelles["L"] if e.OverallWidth else None
            hauteur = e.OverallHeight * echelles["L"] if e.OverallHeight else None
            allege = None
            if not math.isnan(zmin):
                allege = round(max(zmin - niveau.elevation, 0.0), 4)
            niveau.ouvertures.append(OuvertureIfc(e.GlobalId, e.Name or "", type_ouv, largeur, hauteur,
                                                  allege, emprise, mur_guid))

    for classe in CLASSES_AUTRES:
        for e in f.by_type(classe):
            niveau = niveau_de(e)
            poly, _, _ = geom.forme(e)
            niveau.elements.append(ElementAutreIfc(e.GlobalId, classe, e.Name or "", _nom_type(e),
                                                   _qto(e, echelles), poly))

    for niveau in niveaux.values():
        niveau.liens = associer_ouvertures(
            {p.guid: p.polygone for p in niveau.pieces},
            {o.guid: (o.emprise, o.largeur) for o in niveau.ouvertures},
            det.tolerance_contact_m, det.ratio_contact_min)

    ordonnes = sorted((n for n in niveaux.values() if n.pieces or n.murs or n.ouvertures or n.elements),
                      key=lambda n: n.elevation)
    return ResultatIfc(schema=f.schema, niveaux=ordonnes, avertissements=avertissements)
