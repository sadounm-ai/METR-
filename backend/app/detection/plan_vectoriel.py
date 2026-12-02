"""Détection des pièces, murs et baies sur un plan vectoriel exprimé en mètres.

Principe : les traits de murs délimitent des faces. Les baies (portes, fenêtres) sont des interruptions des traits ;
on les referme par un « pont » entre deux extrémités alignées, ce qui isole chaque pièce. On polygonise, puis on
classe les faces : pièce (porte une étiquette, ou assez large), mur (face mince), baie (face fermée par des ponts).
Tous les seuils viennent de rules/commun.yaml (detection_plan).
"""
from __future__ import annotations

import math
import re
import unicodedata
from dataclasses import dataclass, field

import shapely
from shapely.geometry import LineString, MultiLineString, Point, Polygon
from shapely.ops import polygonize, unary_union
from shapely.strtree import STRtree

from app.core.format_fr import nombre_fr
from app.detection.primitives import Texte
from app.detection.rattachement import associer_ouvertures
from app.rules_engine.schemas import CommunDef

_RE_SURFACE = re.compile(r"(\d+(?:[.,]\d+)?)\s*m\s*(?:²|2)\b")
_RE_HSP = re.compile(r"\b(?:hsp|h\.s\.p\.?|hauteur|h)\s*[:=]?\s*(\d+[.,]\d+)")
_RE_NUMERO = re.compile(r"^[a-z]?\d{1,4}[a-z]?$")
# Nombre décimal seul dans une pièce (« 3,69 », « 14,40 ne » mal lu par l'OCR) : surface affichée
_RE_SURFACE_SEULE = re.compile(r"^(\d{1,4}[.,]\d{1,2})\s*\S{0,3}$")
# Rapport minimal entre les largeurs des deux faces d'une même baie : règle géométrique de cohérence du dessin
# (pas un seuil de métré), d'où sa place ici plutôt que dans les règles métier.
RAPPORT_LARGEURS_BAIE = 0.7


@dataclass
class EntreePlan:
    murs: list[LineString]
    autres: list[LineString]
    courbes: list[list[tuple[float, float]]]
    textes: list[Texte]
    # Plans scannés : tolérances élargies au bruit du scan (sinon celles de rules/commun.yaml)
    tolerance_m: float | None = None
    angle_max_deg: float = 2.5


@dataclass
class PieceDetectee:
    polygone: Polygon
    nom: str
    numero: str = ""
    surface_affichee: float | None = None
    hsp: float | None = None
    alertes: dict[str, str] = field(default_factory=dict)


@dataclass
class MurDetecte:
    emprise: Polygon
    axe: LineString
    epaisseur: float
    longueur: float
    type: str


@dataclass
class OuvertureDetectee:
    emprise: Polygon
    largeur: float
    type: str
    confiance: str
    indice: str


@dataclass
class ResultatPlan:
    pieces: list[PieceDetectee]
    murs: list[MurDetecte]
    ouvertures: list[OuvertureDetectee]
    liens: list[tuple[int, int, float]]  # (indice pièce, indice ouverture, contact m)
    statistiques: dict[str, int]


def _segments(lignes: list[LineString], tol: float) -> list[LineString]:
    """Découpe en segments et accroche les extrémités distantes de moins de `tol` sur un même point.

    L'accrochage se fait par voisinage (premier point rencontré), sans grille : les coordonnées exactes du dessin
    sont conservées, seules les petites imprécisions de raccord sont corrigées."""
    grille: dict[tuple[int, int], list[tuple[float, float]]] = {}

    def accrocher(p: tuple[float, float]) -> tuple[float, float]:
        cx, cy = int(math.floor(p[0] / tol)), int(math.floor(p[1] / tol))
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                for q in grille.get((cx + dx, cy + dy), ()):
                    if math.dist(p, q) <= tol:
                        return q
        grille.setdefault((cx, cy), []).append(p)
        return p

    out = []
    for ligne in lignes:
        c = [accrocher(tuple(pt[:2])) for pt in ligne.coords]
        out += [LineString([c[i], c[i + 1]]) for i in range(len(c) - 1) if c[i] != c[i + 1]]
    # Jonctions en T : une extrémité qui s'arrête à moins de `tol` d'un autre trait est projetée sur ce trait, ET ce
    # trait est coupé au point projeté. Les deux traits partagent alors exactement le même sommet : la fermeture des
    # pièces ne dépend plus d'un nouage numérique (fragile quand un trait longe un mur en biais).
    if out:
        arbre = STRtree(out)
        deplacements: dict[tuple[float, float], tuple[float, float]] = {}
        coupes: dict[int, list[tuple[float, float]]] = {}
        for k, seg in enumerate(out):
            for p in (seg.coords[0], seg.coords[-1]):
                if p in deplacements:
                    continue
                pt = Point(p)
                for j in arbre.query(pt.buffer(tol)):
                    t = out[j]
                    if j == k or p in (t.coords[0], t.coords[-1]) or t.distance(pt) > tol:
                        continue
                    proj = t.interpolate(t.project(pt))
                    q = (proj.x, proj.y)
                    if q in (t.coords[0], t.coords[-1]):
                        continue
                    deplacements[p] = q
                    coupes.setdefault(int(j), []).append(q)
                    break
        if deplacements or coupes:
            nouveaux = []
            for k, seg in enumerate(out):
                a, b = deplacements.get(seg.coords[0], seg.coords[0]), deplacements.get(seg.coords[-1], seg.coords[-1])
                milieux = sorted(set(coupes.get(k, [])), key=lambda q: math.dist(a, q))
                chaine = [a, *milieux, b]
                nouveaux += [LineString([chaine[i], chaine[i + 1]]) for i in range(len(chaine) - 1)
                             if chaine[i] != chaine[i + 1]]
            out = nouveaux
    return out


def _texte_normalise(t: str) -> str:
    return unicodedata.normalize("NFKD", t).encode("ascii", "ignore").decode().lower().strip()


@dataclass
class _Extremite:
    point: tuple[float, float]
    direction: tuple[float, float]  # sortante


def _extremites_libres(segs: list[LineString], arbre: STRtree, tol: float) -> list[_Extremite]:
    """Extrémités où le trait s'arrête (aucun trait ne le prolonge juste au-delà)."""
    libres = []
    for s in segs:
        (x1, y1), (x2, y2) = s.coords
        l = math.hypot(x2 - x1, y2 - y1)
        ux, uy = (x2 - x1) / l, (y2 - y1) / l
        for (px, py), (dx, dy) in (((x2, y2), (ux, uy)), ((x1, y1), (-ux, -uy))):
            q = Point(px + dx * 3 * tol, py + dy * 3 * tol)
            if not any(segs[i].distance(q) < tol for i in arbre.query(q.buffer(tol))):
                libres.append(_Extremite((px, py), (dx, dy)))
    return libres


def _ponts(segs: list[LineString], p, tol: float, cos_max: float) -> list[LineString]:
    arbre = STRtree(segs)
    libres = _extremites_libres(segs, arbre, tol)
    if not libres:
        return []
    arbre_pts = STRtree([Point(e.point) for e in libres])
    ponts: dict[tuple, LineString] = {}
    for i, e in enumerate(libres):
        meilleur = None
        for j in arbre_pts.query(Point(e.point).buffer(p.largeur_baie_max_m)):
            if j == i:
                continue
            f = libres[j]
            vx, vy = f.point[0] - e.point[0], f.point[1] - e.point[1]
            dist = math.hypot(vx, vy)
            if not (p.largeur_baie_min_m <= dist <= p.largeur_baie_max_m):
                continue
            # chaque extrémité vise l'autre (contrôle symétrique : sur un scan, deux tronçons courts peuvent pencher
            # du même côté sans que leurs écarts s'additionnent)
            if vx * e.direction[0] + vy * e.direction[1] < dist * cos_max:  # f droit devant e
                continue
            if -(vx * f.direction[0] + vy * f.direction[1]) < dist * cos_max:  # e droit devant f
                continue
            if meilleur is None or dist < meilleur[0]:
                meilleur = (dist, j)
        if meilleur is None:
            continue
        f = libres[meilleur[1]]
        pont = LineString([e.point, f.point])
        interieur = shapely.ops.substring(pont, tol, pont.length - tol)
        if any(segs[k].intersects(interieur) for k in arbre.query(interieur)):
            continue  # un mur traverse l'ouverture : ce n'est pas une baie
        cle = tuple(sorted((tuple(round(v / tol) for v in e.point), tuple(round(v / tol) for v in f.point))))
        ponts[cle] = pont  # un même pont trouvé deux fois (traits doublés) n'est gardé qu'une fois
    return list(ponts.values())


def _grouper_ponts(ponts: list[LineString], epaisseur_max: float, tol: float, cos_max: float = 0.999,
                   epaisseur_min: float = 0.0) -> list[tuple[Polygon, float, tuple[float, float], list[int]]]:
    """Regroupe les ponts parallèles d'une même baie (une face de mur de chaque côté).

    Ne garde que les groupes d'au moins deux ponts : une baie dans un mur dessiné en doubles traits interrompt les
    deux faces du mur. Un pont isolé relie le plus souvent deux jambages alignés de part et d'autre d'une pièce.
    Renvoie (emprise, largeur, direction, indices des ponts)."""
    parent = list(range(len(ponts)))

    def racine(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    infos = []
    for b in ponts:
        (x1, y1), (x2, y2) = b.coords
        l = b.length
        infos.append(((x2 - x1) / l, (y2 - y1) / l))
    for i, a in enumerate(ponts):
        for j in range(i + 1, len(ponts)):
            b = ponts[j]
            ux, uy = infos[i]
            if abs(ux * infos[j][0] + uy * infos[j][1]) < cos_max or a.distance(b) > epaisseur_max + tol:
                continue
            if min(a.length, b.length) < RAPPORT_LARGEURS_BAIE * max(a.length, b.length):
                continue  # les deux faces d'une baie ont des largeurs voisines (ébrasement toléré)
            (ax, ay), (bx, by) = a.coords
            proj_a = sorted([0.0, (bx - ax) * ux + (by - ay) * uy])
            proj_b = sorted([(px - ax) * ux + (py - ay) * uy for px, py in b.coords])
            recouvrement = min(proj_a[1], proj_b[1]) - max(proj_a[0], proj_b[0])
            if recouvrement >= 0.8 * min(a.length, b.length):
                parent[racine(i)] = racine(j)
    groupes: dict[int, list[int]] = {}
    for i in range(len(ponts)):
        groupes.setdefault(racine(i), []).append(i)
    resultat = []
    for membres in groupes.values():
        if len(membres) < 2:
            continue
        # les deux faces d'un mur sont distantes d'au moins l'épaisseur minimale d'un mur ; deux ponts plus proches
        # sont les deux bords d'un même trait (plan scanné) : ce n'est pas une baie
        if max(ponts[i].distance(ponts[j]) for i in membres for j in membres) < epaisseur_min:
            continue
        pts = [c for i in membres for c in ponts[i].coords]
        emprise = shapely.MultiPoint(pts).convex_hull
        largeur = sum(ponts[i].length for i in membres) / len(membres)
        resultat.append((emprise, largeur, infos[membres[0]], membres))
    return resultat


def _lire_etiquettes(textes: list[Texte]) -> dict[str, object]:
    noms, numero, surface, hsp = [], "", None, None
    for t in textes:
        brut = t.texte.strip()
        n = _texte_normalise(brut)
        if m := (_RE_SURFACE.search(n) or _RE_SURFACE_SEULE.match(n)):
            surface = float(m.group(1).replace(",", "."))
        elif m := _RE_HSP.search(n):
            hsp = float(m.group(1).replace(",", "."))
        elif _RE_NUMERO.match(n):
            numero = brut
        elif re.search(r"[a-z]{2}", n):
            noms.append((t.taille, brut))
    noms.sort(key=lambda x: -x[0])
    return {"noms": [n for _, n in noms], "numero": numero, "surface": surface, "hsp": hsp}


def _type_mur(epaisseur: float, commun: CommunDef) -> str:
    for t in commun.detection_plan.types_murs:
        if epaisseur <= t.epaisseur_max_m:
            return t.nom
    return "Mur épais"


def _axe(face: Polygon, epaisseur: float) -> LineString:
    rect = face.minimum_rotated_rectangle
    if rect.geom_type == "Polygon" and abs(rect.area - face.area) <= 0.05 * face.area:
        c = list(rect.exterior.coords)[:4]
        if math.dist(c[0], c[1]) >= math.dist(c[1], c[2]):
            return LineString([((c[1][0] + c[2][0]) / 2, (c[1][1] + c[2][1]) / 2),
                               ((c[3][0] + c[0][0]) / 2, (c[3][1] + c[0][1]) / 2)])
        return LineString([((c[0][0] + c[1][0]) / 2, (c[0][1] + c[1][1]) / 2),
                           ((c[2][0] + c[3][0]) / 2, (c[2][1] + c[3][1]) / 2)])
    return LineString(face.exterior.coords)  # forme complexe : contour extérieur en approximation


def _prolongements(segs: list[LineString], longueur_max: float, tol: float) -> list[LineString]:
    """Prolonge chaque trait au-delà de ses extrémités jusqu'au trait suivant (≤ longueur_max) : ces lignes
    découpent les bandes de murs aux jonctions (en T, en L)."""
    arbre = STRtree(segs)
    coupes = []
    for s in segs:
        (x1, y1), (x2, y2) = s.coords
        l = s.length
        ux, uy = (x2 - x1) / l, (y2 - y1) / l
        for (px, py), (dx, dy) in (((x2, y2), (ux, uy)), ((x1, y1), (-ux, -uy))):
            depart = (px + dx * tol, py + dy * tol)
            rayon = LineString([depart, (px + dx * longueur_max, py + dy * longueur_max)])
            meilleur = None
            for k in arbre.query(rayon):
                inter = segs[k].intersection(rayon)
                if inter.is_empty:
                    continue
                for pt in getattr(inter, "geoms", [inter]):
                    c = pt.coords[0]
                    d = math.hypot(c[0] - px, c[1] - py)
                    if d > tol and (meilleur is None or d < meilleur[0]):
                        meilleur = (d, c)
            if meilleur is not None:
                # la coupe déborde de `tol` à chaque bout pour franchir franchement les contours (sans grille)
                hx, hy = meilleur[1]
                coupes.append(LineString([(px - dx * tol, py - dy * tol), (hx + dx * tol, hy + dy * tol)]))
    return coupes


def _decouper_murs(faces_murs: list[Polygon], coupes: list[LineString], commun: CommunDef,
                   tol: float) -> list[MurDetecte]:
    p = commun.detection_plan
    arbre = STRtree(coupes) if coupes else None
    morceaux: list[Polygon] = []
    for face in faces_murs:
        utiles = []
        if arbre is not None:
            zone = face.buffer(2 * tol)
            utiles = [coupes[k] for k in arbre.query(face) if coupes[k].within(zone)]
        if utiles:
            noeuds = unary_union([face.boundary, *utiles])
            morceaux += [m for m in polygonize(noeuds) if m.area > 1e-6 and face.contains(m.representative_point())]
        else:
            morceaux.append(face)
    # Les nœuds de jonction (carrés aux angles et aux T) rejoignent le morceau voisin le plus long.
    def dims(m: Polygon) -> tuple[float, float]:
        r = m.minimum_rotated_rectangle
        c = list(r.exterior.coords)[:3] if r.geom_type == "Polygon" else [(0, 0), (0, 0), (0, 0)]
        a, b = math.dist(c[0], c[1]), math.dist(c[1], c[2])
        return min(a, b), max(a, b)
    murs_ = [m for m in morceaux if dims(m)[1] > p.epaisseur_mur_max_m + tol]
    noeuds_ = [m for m in morceaux if dims(m)[1] <= p.epaisseur_mur_max_m + tol]
    for n in noeuds_:
        voisins = [(m.buffer(tol).intersection(n.boundary).length, i) for i, m in enumerate(murs_)]
        voisins = [v for v in voisins if v[0] > tol]
        if voisins:
            _, i = max(voisins)
            murs_[i] = unary_union([murs_[i], n]).buffer(0)
        else:
            murs_.append(n)
    resultat = []
    for m in murs_:
        if m.geom_type != "Polygon":
            m = max(m.geoms, key=lambda g: g.area)
        r = m.minimum_rotated_rectangle
        rectangulaire = r.geom_type == "Polygon" and abs(r.area - m.area) <= 0.15 * m.area
        epaisseur = dims(m)[0] if rectangulaire else 2 * m.area / m.length
        longueur = m.area / epaisseur if epaisseur else 0.0
        resultat.append(MurDetecte(m, _axe(m, epaisseur), round(epaisseur, 4), round(longueur, 4),
                                   _type_mur(epaisseur, commun)))
    return resultat


def detecter(entree: EntreePlan, commun: CommunDef) -> ResultatPlan:
    p = commun.detection_plan
    tol = max(entree.tolerance_m or 0.0, p.tolerance_accrochage_m)
    cos_max = math.cos(math.radians(entree.angle_max_deg))
    segs = _segments(entree.murs, tol)
    if not segs:
        return ResultatPlan([], [], [], [], {"traits_murs": 0})
    candidats = _ponts(segs, p, tol, cos_max)
    baies = _grouper_ponts(candidats, p.epaisseur_mur_max_m, tol, cos_max, p.epaisseur_mur_min_m)
    ponts = [candidats[i] for *_, membres in baies for i in membres]
    faces = [f for f in polygonize(unary_union(MultiLineString([x.coords for x in segs + ponts]))) if f.area > 1e-6]

    textes_par_face: dict[int, list[Texte]] = {}
    arbre_faces = STRtree(faces)
    for t in entree.textes:
        c = Point(t.centre)
        for i in arbre_faces.query(c):
            if faces[i].contains(c):
                textes_par_face.setdefault(int(i), []).append(t)
                break

    pieces: list[PieceDetectee] = []
    faces_murs: list[Polygon] = []
    sans_nom = 0
    for i, face in enumerate(faces):
        if any(face.intersection(b).area >= 0.5 * face.area and face.area <= 1.5 * b.area + 1e-6
               for b, *_ in baies):
            continue  # face d'une baie
        etiq = _lire_etiquettes(textes_par_face.get(i, []))
        # épaisseur sans les petits trous : un poteau ou un reste de lettre d'un scan ne doit pas faire passer une
        # petite pièce pour un mur (les grands trous, eux, sont des pièces entourées par une bande de murs)
        sans_petits_trous = Polygon(face.exterior, [r for r in face.interiors
                                                    if Polygon(r).area >= p.surface_piece_min_m2])
        epaisseur = 2 * sans_petits_trous.area / sans_petits_trous.length
        alertes: dict[str, str] = {}
        if etiq["noms"]:
            nom = etiq["noms"][0]
            distincts = list(dict.fromkeys(etiq["noms"]))
            if len(distincts) > 1:
                nom = " / ".join(distincts)
                alertes["etiquettes"] = (f"orange:plusieurs étiquettes dans la même zone ({', '.join(distincts)}) : "
                                         "baie trop large ou cloison non dessinée ?")
        elif epaisseur <= p.epaisseur_mur_max_m + tol:
            faces_murs.append(face)
            continue
        elif face.area < p.surface_piece_min_m2:
            continue
        else:
            sans_nom += 1
            nom = f"Local {sans_nom}"
            alertes["nom"] = "orange:aucune étiquette de pièce dans cette zone"
        piece = PieceDetectee(face, nom, etiq["numero"], etiq["surface"], etiq["hsp"], alertes)
        if piece.surface_affichee:
            ecart = abs(face.area - piece.surface_affichee) / piece.surface_affichee * 100
            if ecart > p.ecart_etiquette_surface_pct:
                alertes["surface"] = (f"orange:surface affichée {nombre_fr(piece.surface_affichee)} m² ≠ détectée "
                                      f"{nombre_fr(face.area)} m² (écart {nombre_fr(ecart, 1)} %)")
        pieces.append(piece)

    murs = _decouper_murs(faces_murs, _prolongements(segs, p.epaisseur_mur_max_m + tol, tol), commun, tol)
    ouvertures = _typer_baies(baies, entree, tol)
    liens = associer_ouvertures({i: pc.polygone for i, pc in enumerate(pieces)},
                                {j: (o.emprise, o.largeur) for j, o in enumerate(ouvertures)},
                                commun.detection.tolerance_contact_m, commun.detection.ratio_contact_min)
    nb_pieces = {}
    for _, j, _ in liens:
        nb_pieces[j] = nb_pieces.get(j, 0) + 1
    for j, o in enumerate(ouvertures):
        if o.type == "baie":
            o.type = "porte" if nb_pieces.get(j, 0) >= 2 else "fenetre"
            o.indice = ("entre deux pièces" if o.type == "porte" else "en façade") + " (ni battant ni vitrage dessiné)"
    stats = {"traits_murs": len(segs), "ponts": len(ponts), "ponts_rejetes": len(candidats) - len(ponts), "faces": len(faces), "pieces": len(pieces),
             "murs": len(murs), "ouvertures": len(ouvertures)}
    return ResultatPlan(pieces, murs, ouvertures, liens, stats)


def _typer_baies(baies, entree: EntreePlan, tol: float) -> list[OuvertureDetectee]:
    autres = [l for l in entree.autres if l.length > 0]
    arbre_autres = STRtree(autres) if autres else None
    courbes = [LineString(c) for c in entree.courbes if len(c) >= 2]
    arbre_courbes = STRtree(courbes) if courbes else None
    resultat = []
    for emprise, largeur, (ux, uy), _ in baies:
        zone = emprise.buffer(largeur * 1.2)
        arc = False
        if arbre_courbes is not None:
            for k in arbre_courbes.query(zone):
                c = courbes[k]
                xs, ys = c.xy
                etendue = max(max(xs) - min(xs), max(ys) - min(ys))
                bouts = [Point(c.coords[0]), Point(c.coords[-1])]
                # 0,4 × largeur : un vantail de porte double
                if 0.4 * largeur <= etendue <= 1.4 * largeur and \
                        min(b.distance(emprise) for b in bouts) <= 0.15 * largeur + tol:
                    arc = True
                    break
        vitrage = False
        if arbre_autres is not None:
            dedans = emprise.buffer(tol)
            for k in arbre_autres.query(dedans):
                l = autres[k]
                (x1, y1), (x2, y2) = l.coords[0], l.coords[-1]
                ll = math.hypot(x2 - x1, y2 - y1)
                if ll and abs((x2 - x1) / ll * ux + (y2 - y1) / ll * uy) > 0.99 and \
                        l.intersection(dedans).length >= 0.8 * largeur:
                    vitrage = True
                    break
        battant = False
        if not arc and arbre_autres is not None:
            # battant dessiné sans arc (ou arc illisible sur un scan) : trait fin de la longueur de la baie,
            # perpendiculaire au mur, partant d'un jambage
            for k in arbre_autres.query(zone):
                l = autres[k]
                (x1, y1), (x2, y2) = l.coords[0], l.coords[-1]
                ll = math.hypot(x2 - x1, y2 - y1)
                if not ll or not 0.7 * largeur <= ll <= 1.3 * largeur:
                    continue
                if abs((x2 - x1) / ll * ux + (y2 - y1) / ll * uy) > 0.2:
                    continue
                if min(Point(x1, y1).distance(emprise), Point(x2, y2).distance(emprise)) <= 0.15 * largeur + tol:
                    battant = True
                    break
        if arc or battant:
            indice = "battant dessiné" if arc else "battant (trait) dessiné"
            resultat.append(OuvertureDetectee(emprise, largeur, "porte", "vert",
                                              indice + (" et vitrage (porte-fenêtre)" if vitrage else "")))
        elif vitrage:
            resultat.append(OuvertureDetectee(emprise, largeur, "fenetre", "vert", "vitrage dessiné"))
        else:
            resultat.append(OuvertureDetectee(emprise, largeur, "baie", "orange", ""))
    return resultat
