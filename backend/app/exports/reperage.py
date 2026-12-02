"""Plan de repérage PDF (EF-61) : pièces colorées par article DPGF, baies, légende avec totaux, cartouche projet.

Une page par plan : le PDF d'origine reste en fond ; une maquette IFC est redessinée à une échelle normalisée.
"""
from __future__ import annotations

from collections import OrderedDict
from pathlib import Path

import pymupdf
from shapely import wkt
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.format_fr import nombre_fr, unite_affichee
from app.exports.donnees import DonneesMetre, GroupePiece
from app.models import Mur, Ouverture, PagePlan

MM = 72 / 25.4
A3 = (420 * MM, 297 * MM)
ECHELLES = [20, 25, 50, 75, 100, 125, 150, 200, 250, 500, 1000]
PALETTE = [(0.20, 0.47, 0.80), (0.13, 0.63, 0.55), (0.93, 0.55, 0.13), (0.62, 0.33, 0.75), (0.85, 0.25, 0.30),
           (0.45, 0.65, 0.20), (0.95, 0.78, 0.10), (0.35, 0.35, 0.35), (0.10, 0.75, 0.85), (0.70, 0.45, 0.30)]
GRIS = (0.6, 0.6, 0.6)
# Polices libres embarquées (FiraGO, paquet pymupdf-fonts) : accents, « – », « ² » corrects partout.
POLICE, POLICE_GRAS = "figo", "figbo"
_TAMPONS: dict[str, bytes] = {}


def _polices(p: pymupdf.Page) -> None:
    for nom in (POLICE, POLICE_GRAS):
        if nom not in _TAMPONS:
            _TAMPONS[nom] = pymupdf.Font(nom).buffer
        p.insert_font(fontname=nom, fontbuffer=_TAMPONS[nom])


def _combinaison(g: GroupePiece) -> tuple[str, ...]:
    return tuple(sorted({l.article for l in g.lignes if l.article}))


def _texte_quantites(g: GroupePiece) -> list[str]:
    par_article: dict[tuple[str, str], list] = OrderedDict()
    for l in g.lignes:
        cle = (l.article, l.unite)
        par_article.setdefault(cle, [0.0, False])
        par_article[cle][0] += l.quantite
        par_article[cle][1] |= l.forcee
    return [f"{a} : {nombre_fr(q)} {unite_affichee(u)}{' (F)' if f else ''}" for (a, u), (q, f) in par_article.items()]


def _repere_ifc(pieces_geo, murs_geo, largeur_utile: float, hauteur_utile: float):
    toutes = [*pieces_geo, *murs_geo]
    xmin = min(g.bounds[0] for g in toutes)
    ymin = min(g.bounds[1] for g in toutes)
    xmax = max(g.bounds[2] for g in toutes)
    ymax = max(g.bounds[3] for g in toutes)
    n = next((e for e in ECHELLES if (xmax - xmin) * 1000 / e * MM <= largeur_utile
              and (ymax - ymin) * 1000 / e * MM <= hauteur_utile), ECHELLES[-1])
    k = 1000 / n * MM
    ox = 15 * MM + (largeur_utile - (xmax - xmin) * k) / 2
    oy = 15 * MM + (hauteur_utile - (ymax - ymin) * k) / 2
    return n, (lambda x, y: pymupdf.Point(ox + (x - xmin) * k, oy + (ymax - y) * k))


def _page_reperage(doc: pymupdf.Document, s: Session, d: DonneesMetre, page: PagePlan, groupes: list[GroupePiece],
                   couleurs: dict) -> None:
    fichier = page.fichier
    murs = list(s.scalars(select(Mur).where(Mur.page_id == page.id)))
    ouvertures = list(s.scalars(select(Ouverture).where(Ouverture.page_id == page.id)))
    if fichier.type == "pdf" and page.matrice_transformation:
        with pymupdf.open(fichier.chemin) as src:
            sp = src[page.num_page - 1]
            l, h = sp.rect.width, sp.rect.height
            bande = max(230.0, 0.22 * l)
            p = doc.new_page(width=l + bande, height=max(h, 520.0))
            _polices(p)
            p.show_pdf_page(pymupdf.Rect(0, 0, l, h), src, page.num_page - 1)
        a, _, _, dd, e, f = page.matrice_transformation
        vers = lambda x, y: pymupdf.Point((x - e) / a, (y - f) / dd)  # noqa: E731
        echelle = f"1/{nombre_fr(page.echelle, 0)} (plan d'origine)"
        zone_l, dessiner_murs = l, False
    else:
        p = doc.new_page(width=A3[0], height=A3[1])
        _polices(p)
        bande = 75 * MM
        zone_l = A3[0] - bande
        geos = [wkt.loads(g.geometrie) for g in groupes if g.geometrie]
        n, vers = _repere_ifc(geos, [wkt.loads(m.emprise) for m in murs if m.emprise],
                              zone_l - 30 * MM, A3[1] - 30 * MM)
        echelle = f"1/{n} (format A3)"
        dessiner_murs = True

    def points(texte_wkt: str):
        g = wkt.loads(texte_wkt)
        return [vers(x, y) for x, y in g.exterior.coords]

    if dessiner_murs:
        for m in murs:
            if m.emprise:
                p.draw_polyline(points(m.emprise), color=None, fill=GRIS, closePath=True)
    for g in groupes:
        coul = couleurs.get(_combinaison(g), GRIS)
        p.draw_polyline(points(g.geometrie), color=coul, fill=coul, fill_opacity=0.35, width=1.2, closePath=True)
    for o in ouvertures:
        if o.geometrie:
            p.draw_polyline(points(o.geometrie), color=(0.15, 0.15, 0.15), fill=(1, 1, 1), width=0.6, closePath=True)
    for g in groupes:
        _etiquette(p, g, points(g.geometrie), en_bas=not dessiner_murs)
    for o in ouvertures:
        if o.geometrie and o.nom:
            c = wkt.loads(o.geometrie).centroid
            q = vers(c.x, c.y)
            p.insert_text(pymupdf.Point(q.x - 4, q.y + 1.5), o.nom, fontsize=3.5, fontname=POLICE)
    _legende(p, d, page, groupes, couleurs, zone_l, echelle)


def _etiquette(p: pymupdf.Page, g: GroupePiece, pts: list[pymupdf.Point], en_bas: bool) -> None:
    """Numéro, nom et quantités de la pièce sur fond blanc. Sur un plan PDF, l'étiquette se place dans le bas de la
    pièce pour ne pas masquer l'étiquette d'origine (au centre en général)."""
    from shapely.geometry import Point as PointG, Polygon as PolygoneG
    poly = PolygoneG([(q.x, q.y) for q in pts])
    xs, ys = [q.x for q in pts], [q.y for q in pts]
    largeur_p, hauteur_p = max(xs) - min(xs), max(ys) - min(ys)
    lignes = [f"{g.numero} {g.nom}".strip(), *_texte_quantites(g)]
    taille = max(3.5, min(7.5, largeur_p / 15, hauteur_p / (len(lignes) * 1.8)))
    h_boite = len(lignes) * taille * 1.35 + 2
    l_boite = min(largeur_p * 0.92, max(pymupdf.get_text_length(t, fontsize=taille) for t in lignes) + 6)
    c = poly.representative_point()
    cx, cy = c.x, c.y
    if en_bas:
        bas = max(ys) - h_boite / 2 - taille
        if poly.contains(PointG(cx, bas)) and bas > cy:
            cy = bas
    boite = pymupdf.Rect(cx - l_boite / 2, cy - h_boite / 2, cx + l_boite / 2, cy + h_boite / 2)
    p.draw_rect(boite, color=None, fill=(1, 1, 1), fill_opacity=0.8)
    p.insert_textbox(boite + (0, 1, 0, 0), "\n".join(lignes), fontsize=taille, fontname=POLICE,
                     align=pymupdf.TEXT_ALIGN_CENTER)


def _legende(p: pymupdf.Page, d: DonneesMetre, page: PagePlan, groupes: list[GroupePiece], couleurs: dict,
             x0: float, echelle: str) -> None:
    W, H = p.rect.width, p.rect.height
    marge = 10
    gauche = x0 + marge
    p.draw_rect(pymupdf.Rect(x0, 0, W, H), color=None, fill=(1, 1, 1))
    p.draw_line(pymupdf.Point(x0, 0), pymupdf.Point(x0, H), color=(0.17, 0.36, 0.31), width=1.5)
    y = 26
    p.insert_text(pymupdf.Point(gauche, y), "PLAN DE REPÉRAGE", fontsize=13, fontname=POLICE_GRAS,
                  color=(0.17, 0.36, 0.31))
    y += 16
    p.insert_text(pymupdf.Point(gauche, y), f"Lot(s) : {', '.join(sorted({l.lot for g in groupes for l in g.lignes}))}",
                  fontsize=8, fontname=POLICE)
    y += 18
    totaux: dict[tuple[str, str, str], float] = OrderedDict()
    for g in groupes:
        for l in g.lignes:
            totaux[(l.article, l.ouvrage, l.unite)] = totaux.get((l.article, l.ouvrage, l.unite), 0.0) + l.quantite
    utilises = [(combi, coul) for combi, coul in couleurs.items() if any(_combinaison(g) == combi for g in groupes)]
    p.insert_text(pymupdf.Point(gauche, y), "Couleurs : articles portés par la pièce", fontsize=7.5,
                  fontname=POLICE_GRAS)
    y += 13
    for combi, coul in utilises:
        p.draw_rect(pymupdf.Rect(gauche, y - 8, gauche + 14, y + 2), color=coul, fill=coul, fill_opacity=0.35,
                    width=1)
        nb = sum(1 for g in groupes if _combinaison(g) == combi)
        boite = pymupdf.Rect(gauche + 20, y - 8, W - marge, y + 14)
        p.insert_textbox(boite, f"{nb} pièce(s) : {', '.join(combi) or 'aucun article'}", fontsize=6.5,
                         fontname=POLICE)
        y += 15
    y += 10
    p.insert_text(pymupdf.Point(gauche, y), "Quantités de la page", fontsize=7.5, fontname=POLICE_GRAS)
    y += 12
    for (article, ouvrage, unite), total in totaux.items():
        boite = pymupdf.Rect(gauche, y - 7, W - marge, y + 14)
        p.insert_textbox(boite, f"{article} – {ouvrage} : {nombre_fr(total)} {unite_affichee(unite)}",
                         fontsize=6.5, fontname=POLICE)
        y += 17
    y += 4
    y += 4
    p.insert_textbox(pymupdf.Rect(gauche, y, W - marge, y + 40),
                     "(F) = quantité forcée. Détail et formules : export Excel du métré. "
                     "Baies en blanc, numérotées.", fontsize=6, fontname=POLICE, color=(0.35, 0.35, 0.35))
    # Cartouche
    pr = d.projet
    lignes = [("Projet", pr.nom), ("Adresse", pr.adresse), ("Phase", pr.phase),
              ("Plan", f"{page.fichier.nom} – {page.libelle}"), ("Niveau", page.fichier.niveau or page.libelle),
              ("Échelle", echelle), ("Date", f"{d.date:%d/%m/%Y}"), ("Établi avec", "MétréLocal")]
    hauteur = 14 * len(lignes) + 10
    cadre = pymupdf.Rect(gauche, H - hauteur - marge, W - marge, H - marge)
    p.draw_rect(cadre, color=(0.17, 0.36, 0.31), width=1)
    yy = cadre.y0 + 12
    for titre, valeur in lignes:
        p.insert_text(pymupdf.Point(cadre.x0 + 5, yy), titre, fontsize=6.5, fontname=POLICE_GRAS)
        p.insert_textbox(pymupdf.Rect(cadre.x0 + 55, yy - 7, cadre.x1 - 4, yy + 7), str(valeur or "—"),
                         fontsize=6.5, fontname=POLICE)
        yy += 14


def exporter_reperage(s: Session, d: DonneesMetre, cible: Path) -> Path:
    par_page: dict[int, list[GroupePiece]] = OrderedDict()
    for g in d.groupes:
        if g.page_id is not None:
            par_page.setdefault(g.page_id, []).append(g)
    combinaisons = sorted({_combinaison(g) for groupes in par_page.values() for g in groupes})
    couleurs = {c: PALETTE[i % len(PALETTE)] for i, c in enumerate(combinaisons)}
    doc = pymupdf.open()
    for page_id, groupes in par_page.items():
        _page_reperage(doc, s, d, s.get(PagePlan, page_id), groupes, couleurs)
    if doc.page_count == 0:
        p = doc.new_page(width=A3[0], height=A3[1])
        _polices(p)
        p.insert_text(pymupdf.Point(40, 60), "Aucune pièce métrée : lancez le métré avant d'exporter le repérage.",
                      fontsize=14, fontname=POLICE)
    cible.parent.mkdir(parents=True, exist_ok=True)
    doc.save(cible, garbage=3, deflate=True)
    return cible
