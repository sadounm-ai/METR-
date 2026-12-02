"""Lecture d'un DXF (ou d'un DWG converti) en primitives : calques, polylignes, blocs éclatés, arcs, textes.

Le dessin est à l'échelle 1 dans ses unités ($INSUNITS) : l'échelle est donc connue. Les primitives sont placées
dans un repère de « page » (y vers le bas, comme un PDF) pour réutiliser la visionneuse et la chaîne de détection.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from pathlib import Path

import ezdxf
from ezdxf import recover

from app.detection.classification import normaliser
from app.detection.echelle import PT_EN_M
from app.detection.primitives import Courbe, Primitives, Segment, Texte
from app.rules_engine.schemas import DetectionPlanDef

UNITES_DXF = {1: ("pouce", 0.0254), 2: ("pied", 0.3048), 4: ("mm", 0.001), 5: ("cm", 0.01), 6: ("m", 1.0)}
LARGEUR_PAGE = 1100.0  # points : le dessin est ramené à un format A3 environ pour l'affichage
MARGE = 40.0


class ErreurDxf(ValueError):
    pass


@dataclass
class ResultatDxf:
    prim: Primitives
    echelle_n: float          # dénominateur équivalent (pour la chaîne commune)
    unite: str
    unite_confiance: str      # vert : $INSUNITS ; orange : déduite de l'emprise
    calques: list[str]
    calques_murs: list[str]
    matrice_page: tuple[float, float, float, float]  # f, xmin, ymax, marge
    infos: dict = field(default_factory=dict)


def _entites(espace, calque_parent: str | None = None, profondeur: int = 0):
    for e in espace:
        calque = e.dxf.get("layer", "0")
        if calque == "0" and calque_parent:
            calque = calque_parent  # convention DXF : le calque 0 d'un bloc hérite du calque de l'insertion
        if e.dxftype() == "INSERT" and profondeur < 8:
            try:
                yield from _entites(e.virtual_entities(), calque, profondeur + 1)
            except Exception:  # bloc défectueux : ignoré
                continue
        elif e.dxftype() in ("DIMENSION", "ARC_DIMENSION", "LEADER", "MLEADER"):
            try:
                yield from ((v, calque) for v in e.virtual_entities())
            except Exception:
                continue
        else:
            yield e, calque


def _unite(doc, emprise: float) -> tuple[str, float, str]:
    code = doc.header.get("$INSUNITS", 0)
    if code in UNITES_DXF:
        nom, m = UNITES_DXF[code]
        return nom, m, "vert"
    # unité non déclarée : déduite de la taille du dessin (un bâtiment mesure de 5 à 200 m)
    if emprise > 2000:
        return "mm (supposé)", 0.001, "orange"
    if emprise > 200:
        return "cm (supposé)", 0.01, "orange"
    return "m (supposé)", 1.0, "orange"


def lire_dxf(chemin: Path, p: DetectionPlanDef, calques_murs_imposes: list[str] | None = None) -> ResultatDxf:
    try:
        doc, _ = recover.readfile(str(chemin))
    except (IOError, ezdxf.DXFStructureError) as exc:
        raise ErreurDxf(f"DXF illisible : {exc}") from exc
    brut_seg, brut_courbes, brut_textes, remplis = [], [], [], []
    calques = set()
    for e, calque in _entites(doc.modelspace()):
        calques.add(calque)
        t = e.dxftype()
        try:
            if t == "LINE":
                brut_seg.append(((e.dxf.start.x, e.dxf.start.y), (e.dxf.end.x, e.dxf.end.y), calque))
            elif t in ("LWPOLYLINE", "POLYLINE"):
                for v in e.virtual_entities():
                    if v.dxftype() == "LINE":
                        brut_seg.append(((v.dxf.start.x, v.dxf.start.y), (v.dxf.end.x, v.dxf.end.y), calque))
                    elif v.dxftype() == "ARC":
                        brut_courbes.append(([(q.x, q.y) for q in v.flattening(1.0)], calque))
            elif t == "ARC":
                brut_courbes.append(([(q.x, q.y) for q in e.flattening(1.0)], calque))
            elif t == "HATCH" and e.dxf.solid_fill:
                from ezdxf import path as epath
                for pa in epath.from_hatch(e):
                    pts = [(q.x, q.y) for q in pa.flattening(1.0)]
                    if len(pts) >= 3:
                        remplis.append((pts, calque))
            elif t in ("TEXT", "MTEXT", "ATTRIB"):
                texte = e.plain_text() if t == "MTEXT" else e.dxf.text
                h = e.dxf.get("char_height" if t == "MTEXT" else "height", 1.0) or 1.0
                ins = e.dxf.insert
                x, y = ins.x, ins.y
                if t != "MTEXT" and (e.dxf.get("halign", 0) or e.dxf.get("valign", 0)):
                    al = e.dxf.get("align_point", ins)
                    x, y = al.x, al.y
                    centre = True
                else:
                    centre = t == "MTEXT" and e.dxf.get("attachment_point", 1) in (5,)
                l = 0.6 * h * max(len(texte), 1)
                x0, y0 = (x - l / 2, y - h / 2) if centre else (x, y)
                brut_textes.append((texte.strip(), x0, y0, x0 + l, y0 + h, h, e.dxf.get("rotation", 0.0)))
        except Exception:  # entité défectueuse : ignorée, le reste du dessin est lu
            continue
    pts = [q for a, b, _ in brut_seg for q in (a, b)] + [q for c, _ in brut_courbes for q in c] + \
          [q for r, _ in remplis for q in r]
    if not pts:
        raise ErreurDxf("Dessin vide (aucune ligne dans l'espace objet)")
    xs, ys = [q[0] for q in pts], [q[1] for q in pts]
    xmin, xmax, ymin, ymax = min(xs), max(xs), min(ys), max(ys)
    emprise = max(xmax - xmin, ymax - ymin, 1e-9)
    unite, unite_m, confiance = _unite(doc, emprise)
    f = LARGEUR_PAGE / emprise
    page = lambda x, y: ((x - xmin) * f + MARGE, (ymax - y) * f + MARGE)  # noqa: E731

    mots = [normaliser(m) for m in p.calques_murs if normaliser(m)]
    if calques_murs_imposes is not None:
        murs = set(calques_murs_imposes)
    else:
        murs = {c for c in calques if any(m in normaliser(c) for m in mots)}
    prim = Primitives((xmax - xmin) * f + 2 * MARGE, (ymax - ymin) * f + 2 * MARGE)
    for a, b, calque in brut_seg:
        if a != b:
            prim.segments.append(Segment(*page(*a), *page(*b), 0.0, calque, calque in murs))
    for r, calque in remplis:
        if calque in murs:
            for i in range(len(r)):
                a, b = r[i], r[(i + 1) % len(r)]
                if a != b:
                    prim.segments.append(Segment(*page(*a), *page(*b), 0.0, calque, True))
    for c, calque in brut_courbes:
        prim.courbes.append(Courbe([page(*q) for q in c], 0.0))
    for texte, x0, y0, x1, y1, h, rot in brut_textes:
        if texte:
            (a, b), (c, d) = page(x0, y1), page(x1, y0)
            prim.textes.append(Texte(texte, a, b, c, d, h * f, float(rot)))
    n = (unite_m / f) / PT_EN_M
    return ResultatDxf(prim, n, unite, confiance, sorted(calques), sorted(murs), (f, xmin, ymax, MARGE),
                       {"entites": len(brut_seg) + len(brut_courbes) + len(brut_textes), "unite": unite})
