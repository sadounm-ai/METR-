"""Génère les 3 plans PDF vectoriels de référence du lot 2 et benchmark/reference.xlsx.

Les surfaces de référence (colonne « ref ») sont calculées À LA MAIN à partir des cotes intérieures ; le script
vérifie que le dessin leur correspond (sécurité contre une erreur de saisie), mais la référence ne vient pas du
logiciel de détection.

  logement_T3_1-50.pdf          doubles traits, mobilier, cotes en m, surfaces affichées, cartouche 1/50, pièce en L
  bureaux_1-100.pdf             murs pochés (aplats gris sans trait), cotes en cm, cartouche « ECH. 1/100 »,
                                double porte, grande baie d'accueil sans battant
  rehabilitation_sans_echelle   murs hachurés de 0,50, façade en biais, aucune échelle écrite (cotes seules),
                                local sans étiquette, surface affichée fausse sur la chambre
Usage : python samples/pdf/generer_plans_reference.py
"""
from __future__ import annotations

import sys
from pathlib import Path

import openpyxl
import pymupdf
from shapely.geometry import Polygon, box

sys.path.insert(0, str(Path(__file__).parent))
from dessin_plan import A3, Dessin, fr  # noqa: E402

RACINE = Path(__file__).resolve().parents[2]
DOSSIER = Path(__file__).parent / "reference"


def _verifier(pieces: dict[str, tuple[Polygon, float]]):
    for nom, (poly, ref) in pieces.items():
        assert abs(poly.area - ref) < 1e-6, f"{nom} : dessin {poly.area:.4f} ≠ référence {ref}"


# --------------------------------------------------------------------------------------------------------------
def plan_logement(chemin: Path) -> dict[str, float]:
    pieces = {  # surfaces intérieures calculées à la main
        "Chambre 1": (box(0, 0, 3.60, 4.00), 14.40),                       # 3,60 × 4,00
        "Séjour": (box(3.67, 0, 9.67, 4.00).union(box(7.67, 4.00, 9.67, 7.07)), 30.14),  # 6×4 + 2×3,07
        "Cuisine": (box(9.74, 0, 12.24, 4.00), 10.00),                      # 2,50 × 4,00
        "Chambre 2": (box(0, 4.07, 3.20, 7.07), 9.60),                      # 3,20 × 3,00
        "Salle de bain": (box(3.27, 4.07, 5.47, 7.07), 6.60),               # 2,20 × 3,00
        "Entrée": (box(5.54, 4.07, 7.60, 7.07), 6.18),                      # 2,06 × 3,00
        "WC": (box(9.74, 4.07, 10.94, 7.07), 3.60),                         # 1,20 × 3,00
        "Cellier": (box(11.01, 4.07, 12.24, 7.07), 3.69),                   # 1,23 × 3,00
    }
    _verifier(pieces)
    murs = [(-0.2, -0.2, 12.44, 0), (-0.2, 7.07, 12.44, 7.27), (-0.2, 0, 0, 7.07), (12.24, 0, 12.44, 7.07),
            (3.60, 0, 3.67, 4.00), (0, 4.00, 7.60, 4.07), (7.60, 4.00, 7.67, 7.07), (3.20, 4.07, 3.27, 7.07),
            (5.47, 4.07, 5.54, 7.07), (9.67, 0, 9.74, 7.07), (9.74, 4.00, 12.24, 4.07), (10.94, 4.07, 11.01, 7.07)]
    portes = [((3.60, 2.50, 3.67, 3.33), -1), ((1.00, 4.00, 1.83, 4.07), -1), ((5.47, 5.00, 5.54, 5.73), +1),
              ((6.00, 4.00, 6.93, 4.07), +1), ((9.67, 5.00, 9.74, 5.73), +1), ((11.20, 4.00, 11.93, 4.07), +1),
              ((6.00, 7.07, 6.93, 7.27), -1)]
    passage = (9.67, 1.00, 9.74, 2.40)  # baie séjour / cuisine sans battant (1,40)
    fenetres = [(1.20, -0.2, 2.40, 0), (5.00, -0.2, 7.40, 0), (12.24, 1.50, 12.44, 2.50), (1.00, 7.07, 2.20, 7.27),
                (4.00, 7.07, 4.60, 7.27), (8.20, 7.07, 9.20, 7.27)]
    doc = pymupdf.open()
    page = doc.new_page(width=A3[0], height=A3[1])
    d = Dessin(page, 50, (60, 230))
    d.murs(murs, [b for b, _ in portes] + [passage] + fenetres, style="traits", trait=0.7)
    for b, sens in portes:
        d.porte(b, sens)
    for f in fenetres:
        d.fenetre(f)
    for m in [(0.4, 0.5, 2.0, 2.5), (5.5, 1.5, 7.5, 2.5), (9.9, 3.3, 12.1, 3.9), (0.3, 4.4, 1.7, 6.4)]:
        d.meuble(m)
    for (a, b, t) in [((0, 0), (3.60, 0), "3,60"), ((3.67, 0), (9.67, 0), "6,00"), ((9.74, 0), (12.24, 0), "2,50")]:
        d.cote(a, b, t, -1.2)
    for (a, b, t) in [((0, 0), (0, 4.00), "4,00"), ((0, 4.07), (0, 7.07), "3,00")]:
        d.cote(a, b, t, 1.2)
    for nom, (poly, ref) in pieces.items():
        c = poly.representative_point() if nom != "Séjour" else box(3.67, 0, 9.67, 4.0).centroid
        d.etiquette(c.x, c.y + 0.2, [(nom, 9), (f"{fr(ref)} m²", 7)])
    d.cartouche(["Logement T3 - RDC", "Plan de vente", "Échelle : 1/50"])
    doc.save(chemin)
    return {n: r for n, (_, r) in pieces.items()}


# --------------------------------------------------------------------------------------------------------------
def plan_bureaux(chemin: Path) -> dict[str, float]:
    pieces = {
        "Accueil": (box(0, 0, 5.00, 4.00), 20.00), "Bureau 1": (box(5.10, 0, 8.60, 4.00), 14.00),
        "Bureau 2": (box(8.70, 0, 12.20, 4.00), 14.00), "Bureau 3": (box(12.30, 0, 15.80, 4.00), 14.00),
        "Salle de réunion": (box(15.90, 0, 22.00, 4.00), 24.40),              # 6,10 × 4,00
        "Circulation": (box(0, 4.10, 22.00, 5.70), 35.20),                    # 22,00 × 1,60
        "Sanitaires H": (box(0, 5.80, 3.00, 9.80), 12.00), "Sanitaires F": (box(3.10, 5.80, 6.10, 9.80), 12.00),
        "Local ménage": (box(6.20, 5.80, 7.70, 9.80), 6.00), "Bureau 4": (box(7.80, 5.80, 12.80, 9.80), 20.00),
        "Bureau 5": (box(12.90, 5.80, 17.90, 9.80), 20.00), "Archives": (box(18.00, 5.80, 22.00, 9.80), 16.00),
    }
    _verifier(pieces)
    murs = [(-0.3, -0.3, 22.3, 0), (-0.3, 9.80, 22.3, 10.10), (-0.3, 0, 0, 9.80), (22.0, 0, 22.3, 9.80),
            (0, 4.00, 22.0, 4.10), (0, 5.70, 22.0, 5.80)]
    murs += [(x, 0, x + 0.10, 4.00) for x in (5.00, 8.60, 12.20, 15.80)]
    murs += [(x, 5.80, x + 0.10, 9.80) for x in (3.00, 6.10, 7.70, 12.80, 17.90)]
    portes_bas = [(7.4, 8.3), (10.9, 11.8), (14.5, 15.4), (16.5, 17.4)]
    portes_haut = [(1.0, 1.9), (4.1, 5.0), (6.5, 7.2), (8.2, 9.1), (13.3, 14.2), (18.5, 19.4)]
    accueil = (1.5, 4.00, 3.3, 4.10)
    entree = (-0.3, 4.30, 0, 5.50)
    fen_sud = [(1.0, 3.0), (6.0, 7.6), (9.5, 11.1), (13.2, 14.8), (17.0, 18.6), (19.5, 21.1)]
    fen_nord = [(1.0, 1.6), (4.0, 4.6), (9.5, 11.1), (14.5, 16.1), (19.0, 20.6)]
    baies_portes = [(a, 4.00, b, 4.10) for a, b in portes_bas] + [(a, 5.70, b, 5.80) for a, b in portes_haut]
    fenetres = [(a, -0.3, b, 0) for a, b in fen_sud] + [(a, 9.80, b, 10.10) for a, b in fen_nord]
    doc = pymupdf.open()
    page = doc.new_page(width=A3[0], height=A3[1])
    d = Dessin(page, 100, (80, 200))
    d.murs(murs, baies_portes + [accueil, entree] + fenetres, style="poche", gris=0.3)
    for b in baies_portes[:4]:
        d.porte(b, -1)
    for b in baies_portes[4:]:
        d.porte(b, +1)
    d.porte(entree, +1, vantaux=2)
    for f in fenetres:
        d.fenetre(f)
    for (a, b, t) in [((0, 0), (5.00, 0), "500"), ((5.10, 0), (8.60, 0), "350"), ((8.70, 0), (12.20, 0), "350"),
                      ((12.30, 0), (15.80, 0), "350"), ((15.90, 0), (22.0, 0), "610")]:
        d.cote(a, b, t, -1.5)
    for i, (nom, (poly, _)) in enumerate(pieces.items(), start=1):
        c = poly.centroid
        d.etiquette(c.x, c.y, [(nom, 7), (f"B{i:02d}", 6)])
    d.cartouche(["Immeuble de bureaux - R+1", "ECH. 1/100"])
    doc.save(chemin)
    return {n: r for n, (_, r) in pieces.items()}


# --------------------------------------------------------------------------------------------------------------
def plan_rehabilitation(chemin: Path) -> dict[str, float]:
    def x_facade(y):  # façade est en biais : x = 9 à y = 0, x = 8 à y = 6
        return 9 - y / 6

    interieur = Polygon([(0, 0), (9, 0), (8, 6), (0, 6)])
    pieces = {
        "Séjour": (box(0, 0, 5.00, 3.80), 19.00),
        # trapèze : 3,90 × 3,80 − 3,80² / 12 = 14,82 − 1,2033 = 13,6167
        "Chambre": (Polygon([(5.10, 0), (9, 0), (x_facade(3.80), 3.80), (5.10, 3.80)]), 13.616667),
        "Cuisine": (box(0, 3.90, 3.00, 6.00), 6.30), "Salle d'eau": (box(3.10, 3.90, 5.00, 6.00), 3.99),
        "WC": (box(5.10, 3.90, 6.10, 6.00), 2.10),
        # local sans étiquette : 2,80 × 2,10 − (6² − 3,9²) / 12 = 5,88 − 1,7325 = 4,1475
        "": (Polygon([(6.20, 3.90), (x_facade(3.90), 3.90), (8, 6), (6.20, 6)]), 4.1475),
    }
    for nom, (poly, ref) in pieces.items():
        assert abs(poly.area - ref) < 1e-5, (nom, poly.area)
    exterieur = interieur.buffer(0.50, join_style="mitre").difference(interieur)
    cloisons = [box(5.00, 0, 5.10, 6.00), Polygon([(0, 3.80), (x_facade(3.80), 3.80), (x_facade(3.90), 3.90),
                                                   (0, 3.90)]),
                box(3.00, 3.90, 3.10, 6.00), box(6.10, 3.90, 6.20, 6.00)]
    portes = [((5.00, 1.00, 5.10, 1.90), +1), ((1.00, 3.80, 1.90, 3.90), +1), ((3.60, 3.80, 4.30, 3.90), +1),
              ((5.30, 3.80, 6.00, 3.90), +1), ((6.80, 3.80, 7.60, 3.90), +1), ((3.50, -0.50, 4.40, 0), +1)]
    # fenêtre dans la façade en biais (1,00 le long du mur, centrée à y = 1,5) : quadrilatère face int. → face ext.
    import math
    ux, uy = -1 / math.hypot(1, 6), 6 / math.hypot(1, 6)   # direction du mur (vers le haut)
    nx, ny = uy, -ux                                       # normale vers l'extérieur
    t0 = 1.5 / uy - 0.5
    a = (9 + ux * t0, uy * t0)
    b = (a[0] + ux * 1.0, a[1] + uy * 1.0)
    # la découpe déborde de 2 cm de chaque côté du mur pour une soustraction géométrique franche
    fen_biais = Polygon([(a[0] - nx * 0.02, a[1] - ny * 0.02), (b[0] - nx * 0.02, b[1] - ny * 0.02),
                         (b[0] + nx * 0.52, b[1] + ny * 0.52), (a[0] + nx * 0.52, a[1] + ny * 0.52)])
    fenetres = [box(1.00, -0.50, 2.60, 0), box(-0.50, 4.40, 0, 5.40), box(1.00, 6.00, 2.00, 6.50), fen_biais]
    doc = pymupdf.open()
    page = doc.new_page(width=A3[0], height=A3[1])
    d = Dessin(page, 50, (80, 220))
    d.murs([exterieur], [box(*b) for b, _ in portes] + fenetres, style="traits", trait=0.8, hachures=0.25)
    d.murs(cloisons, [box(*b) for b, _ in portes], style="traits", trait=0.6)
    for b, sens in portes:
        d.porte(b, sens)
    for f in fenetres:
        d.fenetre(f)
    for (a_, b_, t) in [((0, 0), (5.00, 0), "5,00"), ((5.10, 0), (9.00, 0), "3,90")]:
        d.cote(a_, b_, t, -1.4)
    for (a_, b_, t) in [((0, 0), (0, 3.80), "3,80"), ((0, 3.90), (0, 6.00), "2,10")]:
        d.cote(a_, b_, t, 1.4)
    affiche = {"Séjour": "19,00 m²", "Chambre": "12,50 m²"}  # surface de la chambre volontairement fausse
    for nom, (poly, _) in pieces.items():
        if not nom:
            continue
        c = poly.representative_point()
        lignes = [(nom, 9)] + ([(affiche[nom], 7)] if nom in affiche else [])
        d.etiquette(c.x, c.y, lignes)
    d.cartouche(["Réhabilitation maison de ville", "État projeté"])
    doc.save(chemin)
    return {n: r for n, (_, r) in pieces.items()}


def generer() -> Path:
    DOSSIER.mkdir(parents=True, exist_ok=True)
    plans = [("logement_T3_1-50.pdf", plan_logement, 50), ("bureaux_1-100.pdf", plan_bureaux, 100),
             ("rehabilitation_sans_echelle.pdf", plan_rehabilitation, 50)]
    classeur = openpyxl.Workbook()
    f_plans = classeur.active
    f_plans.title = "plans"
    f_plans.append(["fichier", "page", "echelle_connue", "commentaire"])
    f_pieces = classeur.create_sheet("pieces")
    f_pieces.append(["fichier", "page", "piece", "surface_m2"])
    for nom, fonction, echelle in plans:
        surfaces = fonction(DOSSIER / nom)
        f_plans.append([nom, 1, echelle, "plan de synthèse généré par samples/pdf/generer_plans_reference.py"])
        for piece, surface in surfaces.items():
            f_pieces.append([nom, 1, piece, round(surface, 4)])
    sortie = RACINE / "benchmark" / "reference.xlsx"
    classeur.save(sortie)
    return sortie


if __name__ == "__main__":
    print(generer())
