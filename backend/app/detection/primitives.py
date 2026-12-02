"""Primitives graphiques d'un plan vectoriel (PDF aujourd'hui, DXF au lot 5)."""
from __future__ import annotations

import math
from collections.abc import Callable
from dataclasses import asdict, dataclass, field

Point = tuple[float, float]


@dataclass
class Segment:
    x1: float
    y1: float
    x2: float
    y2: float
    epaisseur: float = 0.0
    calque: str = ""
    mur: bool = False

    @property
    def longueur(self) -> float:
        return math.hypot(self.x2 - self.x1, self.y2 - self.y1)


@dataclass
class Courbe:
    points: list[Point]  # extrémités et points de contrôle (Bézier)
    epaisseur: float = 0.0


@dataclass
class Remplissage:
    contour: list[Point]
    luminosite: float  # 0 noir … 1 blanc
    poche: bool = False


@dataclass
class Texte:
    texte: str
    x0: float
    y0: float
    x1: float
    y1: float
    taille: float
    angle: float = 0.0  # degrés

    @property
    def centre(self) -> Point:
        return ((self.x0 + self.x1) / 2, (self.y0 + self.y1) / 2)


@dataclass
class Primitives:
    largeur: float
    hauteur: float
    segments: list[Segment] = field(default_factory=list)
    courbes: list[Courbe] = field(default_factory=list)
    remplissages: list[Remplissage] = field(default_factory=list)
    textes: list[Texte] = field(default_factory=list)

    def transformer(self, f: Callable[[float, float], Point], k: float) -> Primitives:
        """Applique une similitude f (plan → réel) de facteur k aux coordonnées et aux tailles."""
        def seg(s: Segment) -> Segment:
            (a, b), (c, d) = f(s.x1, s.y1), f(s.x2, s.y2)
            return Segment(a, b, c, d, s.epaisseur, s.calque, s.mur)

        def txt(t: Texte) -> Texte:
            (a, b), (c, d) = f(t.x0, t.y0), f(t.x1, t.y1)
            return Texte(t.texte, min(a, c), min(b, d), max(a, c), max(b, d), t.taille * k, t.angle)

        return Primitives(self.largeur * k, self.hauteur * k, [seg(s) for s in self.segments],
                          [Courbe([f(*p) for p in c.points], c.epaisseur) for c in self.courbes],
                          [Remplissage([f(*p) for p in r.contour], r.luminosite, r.poche) for r in self.remplissages],
                          [txt(t) for t in self.textes])

    def en_dict(self) -> dict:
        return asdict(self)


def primitives_depuis_dict(d: dict) -> Primitives:
    return Primitives(d["largeur"], d["hauteur"], [Segment(**x) for x in d["segments"]],
                      [Courbe([tuple(q) for q in x["points"]], x["epaisseur"]) for x in d["courbes"]],
                      [Remplissage([tuple(q) for q in x["contour"]], x["luminosite"], x["poche"])
                       for x in d["remplissages"]],
                      [Texte(**x) for x in d["textes"]])
