"""Extraction des primitives vectorielles d'une page PDF (traits, courbes, remplissages, textes).

Coordonnées en points PDF dans le repère de la page affichée (rotation appliquée), origine en haut à gauche,
identique au rendu image : le calque vectoriel se superpose exactement au plan.
"""
from __future__ import annotations

import math
from pathlib import Path

import pymupdf

from app.detection.classification import normaliser
from app.detection.primitives import Courbe, Primitives, Remplissage, Segment, Texte
from app.rules_engine.schemas import DetectionPlanDef


def _luminosite(couleur) -> float:
    if not couleur:
        return 1.0
    if len(couleur) == 1:
        return float(couleur[0])
    if len(couleur) == 4:  # CMJN
        c, m, j, n = couleur
        return (1 - min(1, c + n)) * 0.3 + (1 - min(1, m + n)) * 0.59 + (1 - min(1, j + n)) * 0.11
    r, v, b = couleur[:3]
    return 0.3 * r + 0.59 * v + 0.11 * b


def _calque_mur(nom: str, mots: list[str]) -> bool:
    n = normaliser(nom)
    return bool(n) and any(normaliser(m) in n for m in mots if normaliser(m))


def extraire_page(chemin: Path, num_page: int, p: DetectionPlanDef) -> Primitives:
    with pymupdf.open(chemin) as doc:
        page = doc[num_page - 1]
        rot = page.rotation_matrix
        rect = page.rect  # dimensions de la page affichée (rotation comprise)
        prim = Primitives(round(rect.width, 3), round(rect.height, 3))

        def pt(q) -> tuple[float, float]:
            r = pymupdf.Point(q) * rot
            return (round(r.x, 3), round(r.y, 3))

        for d in page.get_drawings():
            calque = d.get("layer") or ""
            epaisseur = float(d.get("width") or 0.0)
            trace = d.get("color") is not None and "s" in (d.get("type") or "")
            mur_trait = trace and (epaisseur >= p.epaisseur_trait_mur_min_pt or _calque_mur(calque, p.calques_murs))
            remplissage = d.get("fill") is not None and "f" in (d.get("type") or "")
            poche = remplissage and _luminosite(d.get("fill")) <= p.luminosite_poche_max
            contour: list[tuple[float, float]] = []
            for item in d["items"]:
                genre = item[0]
                if genre == "l":
                    a, b = pt(item[1]), pt(item[2])
                    morceaux = [(a, b)]
                elif genre == "re":
                    r = item[1]
                    c = [pt(r.tl), pt(r.tr), pt(r.br), pt(r.bl)]
                    morceaux = [(c[i], c[(i + 1) % 4]) for i in range(4)]
                elif genre == "qu":
                    q = item[1]
                    c = [pt(q.ul), pt(q.ur), pt(q.lr), pt(q.ll)]
                    morceaux = [(c[i], c[(i + 1) % 4]) for i in range(4)]
                elif genre == "c":
                    if trace:
                        prim.courbes.append(Courbe([pt(x) for x in item[1:5]], epaisseur))
                    a, b = pt(item[1]), pt(item[4])
                    contour += [a, b]
                    continue
                else:
                    continue
                for a, b in morceaux:
                    if not contour or contour[-1] != a:
                        contour.append(a)
                    contour.append(b)
                    if a == b:
                        continue
                    if trace:
                        prim.segments.append(Segment(*a, *b, epaisseur, calque, mur_trait))
                    elif poche:  # contour du poché (sans trait) : limite de mur
                        prim.segments.append(Segment(*a, *b, 0.0, calque, True))
            if remplissage and len(contour) >= 3:
                if d.get("closePath") and contour[0] != contour[-1]:
                    if poche and not trace:
                        prim.segments.append(Segment(*contour[-1], *contour[0], 0.0, calque, True))
                    contour.append(contour[0])
                prim.remplissages.append(Remplissage(contour, round(_luminosite(d.get("fill")), 3), poche))

        for bloc in page.get_text("dict")["blocks"]:
            for ligne in bloc.get("lines", []):
                texte = "".join(s["text"] for s in ligne["spans"]).strip()
                if not texte:
                    continue
                bbox = pymupdf.Rect(ligne["bbox"]) * rot
                taille = max(s["size"] for s in ligne["spans"])
                dx, dy = ligne.get("dir", (1, 0))
                o, v = pymupdf.Point(0, 0) * rot, pymupdf.Point(dx, dy) * rot
                angle = round(math.degrees(math.atan2(v.y - o.y, v.x - o.x)), 2)
                prim.textes.append(Texte(texte, round(bbox.x0, 3), round(bbox.y0, 3), round(bbox.x1, 3),
                                         round(bbox.y1, 3), round(taille, 3), angle))
    return prim
