"""Petite bibliothèque de dessin de plans PDF vectoriels de test (conventions de dessin variées)."""
from __future__ import annotations

import math

import pymupdf
from shapely.geometry import LineString, Polygon, box
from shapely.ops import unary_union

MM = 72 / 25.4
KAPPA = 0.5523
A3 = (420 * MM, 297 * MM)


class Dessin:
    def __init__(self, page: pymupdf.Page, echelle: int, origine_mm: tuple[float, float]):
        self.page, self.echelle = page, echelle
        self.ox, self.oy = origine_mm[0] * MM, origine_mm[1] * MM  # origine (0,0) réelle, y vers le haut

    def pt(self, x: float, y: float) -> pymupdf.Point:
        k = 1000 / self.echelle * MM
        return pymupdf.Point(self.ox + x * k, self.oy - y * k)

    # --- murs -------------------------------------------------------------------------------------------------
    def murs(self, formes, baies, style: str = "traits", trait: float = 0.6, gris: float = 0.25,
             hachures: float | None = None):
        """formes : rectangles (x0, y0, x1, y1) ou Polygon ; baies retirées. style : traits | poche."""
        geoms = [f if isinstance(f, Polygon) else box(*f) for f in formes]
        trous = [b if isinstance(b, Polygon) else box(*b) for b in baies]
        mur = unary_union(geoms).difference(unary_union(trous)) if trous else unary_union(geoms)
        for poly in getattr(mur, "geoms", [mur]):
            anneaux = [poly.exterior, *poly.interiors]
            if style == "poche":
                forme = self.page.new_shape()
                for a in anneaux:
                    forme.draw_polyline([self.pt(*c) for c in a.coords])
                forme.finish(color=None, fill=(gris, gris, gris), even_odd=True, closePath=True)
                forme.commit()
            else:
                for a in anneaux:
                    self.page.draw_polyline([self.pt(*c) for c in a.coords], width=trait, closePath=True)
            if hachures:
                minx, miny, maxx, maxy = poly.bounds
                d = minx - (maxy - miny)
                while d < maxx:
                    ligne = LineString([(d, miny), (d + (maxy - miny), maxy)]).intersection(poly)
                    for l in getattr(ligne, "geoms", [ligne]):
                        if l.geom_type == "LineString" and l.length > 0:
                            self.page.draw_line(self.pt(*l.coords[0]), self.pt(*l.coords[-1]), width=0.15)
                    d += hachures
        return mur

    # --- menuiseries ------------------------------------------------------------------------------------------
    def porte(self, baie, vers: int, charniere: str = "debut", vantaux: int = 1):
        """baie (x0, y0, x1, y1) dans un mur droit ; vers = +1 / −1 : côté de la pièce où s'ouvre le battant."""
        x0, y0, x1, y1 = baie
        horizontal = (x1 - x0) > (y1 - y0)
        if horizontal:
            yf = y1 if vers > 0 else y0
            jambages = [(x0, yf), (x1, yf)]
        else:
            xf = x1 if vers > 0 else x0
            jambages = [(xf, y0), (xf, y1)]
        if charniere == "fin":
            jambages.reverse()
        if vantaux == 2:
            milieu = ((jambages[0][0] + jambages[1][0]) / 2, (jambages[0][1] + jambages[1][1]) / 2)
            self._battant(jambages[0], milieu, vers, horizontal)
            self._battant(jambages[1], milieu, vers, horizontal)
        else:
            self._battant(jambages[0], jambages[1], vers, horizontal)

    def _battant(self, c, b, vers, horizontal):
        w = math.dist(c, b)
        a = (c[0], c[1] + vers * w) if horizontal else (c[0] + vers * w, c[1])
        self.page.draw_line(self.pt(*c), self.pt(*a), width=0.3)
        p1 = (a[0] + KAPPA * (b[0] - c[0]), a[1] + KAPPA * (b[1] - c[1]))
        p2 = (b[0] + KAPPA * (a[0] - c[0]), b[1] + KAPPA * (a[1] - c[1]))
        self.page.draw_bezier(self.pt(*a), self.pt(*p1), self.pt(*p2), self.pt(*b), width=0.2)

    def fenetre(self, baie):
        """Deux traits de vitrage parallèles au mur dans l'épaisseur de la baie (rectangle ou quadrilatère)."""
        if isinstance(baie, Polygon) and abs(baie.area - box(*baie.bounds).area) < 1e-9:
            baie = baie.bounds  # rectangle droit : traité comme (x0, y0, x1, y1)
        if isinstance(baie, Polygon):
            c = list(baie.exterior.coords)[:4]  # c0-c1 face intérieure, c3-c2 face extérieure
            for t in (1 / 3, 2 / 3):
                p = (c[0][0] + (c[3][0] - c[0][0]) * t, c[0][1] + (c[3][1] - c[0][1]) * t)
                q = (c[1][0] + (c[2][0] - c[1][0]) * t, c[1][1] + (c[2][1] - c[1][1]) * t)
                self.page.draw_line(self.pt(*p), self.pt(*q), width=0.2)
            return
        x0, y0, x1, y1 = baie
        for t in (1 / 3, 2 / 3):
            if (x1 - x0) > (y1 - y0):
                y = y0 + (y1 - y0) * t
                self.page.draw_line(self.pt(x0, y), self.pt(x1, y), width=0.2)
            else:
                x = x0 + (x1 - x0) * t
                self.page.draw_line(self.pt(x, y0), self.pt(x, y1), width=0.2)

    # --- habillage --------------------------------------------------------------------------------------------
    def meuble(self, rect):
        self.page.draw_rect(pymupdf.Rect(self.pt(rect[0], rect[3]), self.pt(rect[2], rect[1])), width=0.2)

    def cote(self, a, b, texte: str, decalage: float, taille: float = 6):
        """Cote entre a et b (m), ligne décalée perpendiculairement de `decalage` m, texte au milieu."""
        (ax, ay), (bx, by) = a, b
        l = math.dist(a, b)
        nx, ny = -(by - ay) / l, (bx - ax) / l
        pa = (ax + nx * decalage, ay + ny * decalage)
        pb = (bx + nx * decalage, by + ny * decalage)
        self.page.draw_line(self.pt(*pa), self.pt(*pb), width=0.15)
        for (px, py), (qx, qy) in ((a, pa), (b, pb)):
            self.page.draw_line(self.pt(px + nx * decalage * 0.2, py + ny * decalage * 0.2), self.pt(qx, qy),
                                width=0.1)
            self.page.draw_line(self.pt(qx - 0.1, qy - 0.1), self.pt(qx + 0.1, qy + 0.1), width=0.3)
        mx, my = (pa[0] + pb[0]) / 2, (pa[1] + pb[1]) / 2
        p = self.pt(mx, my)
        largeur = pymupdf.get_text_length(texte, fontsize=taille)
        if abs(bx - ax) >= abs(by - ay):  # horizontale : texte au-dessus
            self.page.insert_text(pymupdf.Point(p.x - largeur / 2, p.y - 1.5), texte, fontsize=taille)
        else:  # verticale : texte tourné, à gauche de la ligne
            self.page.insert_text(pymupdf.Point(p.x - 1.5, p.y + largeur / 2), texte, fontsize=taille, rotate=90)

    def etiquette(self, x, y, lignes: list[tuple[str, float]]):
        p = self.pt(x, y)
        dy = 0.0
        for texte, taille in lignes:
            largeur = pymupdf.get_text_length(texte, fontsize=taille)
            self.page.insert_text(pymupdf.Point(p.x - largeur / 2, p.y + dy), texte, fontsize=taille)
            dy += taille * 1.3

    def cartouche(self, lignes: list[str]):
        r = pymupdf.Rect(A3[0] - 120 * MM, A3[1] - 30 * MM, A3[0] - 10 * MM, A3[1] - 10 * MM)
        self.page.draw_rect(r, width=0.25)
        for i, t in enumerate(lignes):
            self.page.insert_text(pymupdf.Point(r.x0 + 3 * MM, r.y0 + (5 + 5 * i) * MM), t, fontsize=8)


def fr(x: float, d: int = 2) -> str:
    return f"{x:.{d}f}".replace(".", ",")
