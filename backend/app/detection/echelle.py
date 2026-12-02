"""Échelle d'un plan : cartouche (« Échelle 1/50 »), cotes connues, ou calage utilisateur."""
from __future__ import annotations

import math
import re
import unicodedata
from dataclasses import dataclass

from app.detection.primitives import Primitives, Segment, Texte
from app.rules_engine.schemas import DetectionPlanDef

PT_EN_M = 0.0254 / 72  # 1 point PDF en mètres (échelle 1/1)
_RE_ECHELLE_MOT = re.compile(r"\b(?:echelle|ech|scale)\b[\s.:=]*1\s*[/:]\s*(\d{1,5})\b")
_RE_ECHELLE_SEULE = re.compile(r"^1\s*/\s*(\d{1,5})$")
_RE_NOMBRE = re.compile(r"^\d{1,5}(?:[.,]\d{1,3})?$")
UNITES_COTES = (1.0, 0.01, 0.001)  # cotes en m, cm, mm


@dataclass
class ResultatEchelle:
    n: float | None            # dénominateur : 50 pour 1/50
    source: str
    confiance: str            # vert, orange, rouge
    message: str = ""
    votes: int = 0

    @property
    def metres_par_point(self) -> float | None:
        return None if self.n is None else self.n * PT_EN_M


def echelles_dans_textes(textes: list[Texte], courantes: list[int]) -> list[int]:
    trouvees: list[int] = []
    for t in textes:
        brut = unicodedata.normalize("NFKD", t.texte).encode("ascii", "ignore").decode().lower()
        m = _RE_ECHELLE_MOT.search(brut)
        if m:
            n = int(m.group(1))
        else:
            m = _RE_ECHELLE_SEULE.match(t.texte.strip())
            if not m or int(m.group(1)) not in courantes:
                continue
            n = int(m.group(1))
        if n > 0 and n not in trouvees:
            trouvees.append(n)
    return trouvees


def _distance_point_segment(px: float, py: float, s: Segment) -> tuple[float, float]:
    """(distance, position relative 0..1 de la projection)."""
    dx, dy = s.x2 - s.x1, s.y2 - s.y1
    l2 = dx * dx + dy * dy
    if l2 == 0:
        return math.hypot(px - s.x1, py - s.y1), 0.0
    t = ((px - s.x1) * dx + (py - s.y1) * dy) / l2
    cx, cy = s.x1 + t * dx, s.y1 + t * dy
    return math.hypot(px - cx, py - cy), t


def echelle_par_cotes(segments: list[Segment], textes: list[Texte], votes_min: int,
                      ecart_max_pct: float) -> tuple[float, int] | None:
    """Chaque texte numérique posé au milieu d'une ligne parallèle vote pour une échelle ; on garde le plus grand
    groupe concordant (≥ votes_min textes distincts)."""
    candidats: list[tuple[float, int]] = []  # (n, indice texte)
    for i, t in enumerate(textes):
        valeur_txt = t.texte.strip()
        if not _RE_NOMBRE.match(valeur_txt):
            continue
        valeur = float(valeur_txt.replace(",", "."))
        if valeur <= 0:
            continue
        cx, cy = t.centre
        hauteur = max(t.taille, 1e-6)
        meilleur = None
        for s in segments:
            if s.longueur <= 0:
                continue
            angle_seg = math.degrees(math.atan2(s.y2 - s.y1, s.x2 - s.x1)) % 180
            ecart_angle = abs(((angle_seg - (t.angle % 180)) + 90) % 180 - 90)
            if ecart_angle > 5:
                continue
            d, pos = _distance_point_segment(cx, cy, s)
            if d <= 1.5 * hauteur and 0.2 <= pos <= 0.8 and (meilleur is None or d < meilleur[0]):
                meilleur = (d, s.longueur)
        if meilleur is None:
            continue
        for unite in UNITES_COTES:
            n = valeur * unite / (meilleur[1] * PT_EN_M)
            if 5 <= n <= 5000:
                candidats.append((n, i))
    meilleur_groupe: tuple[float, int] | None = None
    for n, _ in candidats:
        groupe = [(m, i) for m, i in candidats if abs(m - n) / n * 100 <= ecart_max_pct]
        votes = len({i for _, i in groupe})
        if votes >= votes_min and (meilleur_groupe is None or votes > meilleur_groupe[1]):
            moyenne = sum(m for m, _ in groupe) / len(groupe)
            meilleur_groupe = (moyenne, votes)
    return meilleur_groupe


def determiner_echelle(prim: Primitives, p: DetectionPlanDef, scan: bool = False) -> ResultatEchelle:
    cartouche = echelles_dans_textes(prim.textes, p.echelles_courantes)
    cotes = echelle_par_cotes(prim.segments, prim.textes, p.cotes_votes_min, p.cotes_ecart_max_pct)
    if len(cartouche) > 1:
        return ResultatEchelle(float(cartouche[0]), "cartouche", "rouge",
                               f"Plusieurs échelles indiquées ({', '.join(f'1/{n}' for n in cartouche)}) : "
                               "calez l'échelle sur une cote", votes=cotes[1] if cotes else 0)
    if cartouche and cotes:
        ecart = abs(cotes[0] - cartouche[0]) / cartouche[0] * 100
        if ecart <= p.echelle_desaccord_max_pct:
            return ResultatEchelle(float(cartouche[0]), "cartouche confirmée par les cotes", "vert",
                                   f"1/{cartouche[0]} confirmé par {cotes[1]} cotes", cotes[1])
        if scan and ecart <= p.echelle_desaccord_scan_max_pct:
            return ResultatEchelle(float(cartouche[0]), "cartouche (cotes du scan à ±{:.0f} %)".format(ecart), "orange",
                                   f"1/{cartouche[0]} lu dans le cartouche ; les cotes scannées donnent "
                                   f"1/{cotes[0]:.0f}, écart toléré sur un scan", cotes[1])
        return ResultatEchelle(float(cartouche[0]), "cartouche", "rouge",
                               f"Le cartouche indique 1/{cartouche[0]} mais les cotes donnent 1/{cotes[0]:.0f} "
                               f"({cotes[1]} cotes) : confirmez l'échelle", cotes[1])
    if cartouche:
        return ResultatEchelle(float(cartouche[0]), "cartouche", "orange",
                               f"1/{cartouche[0]} lu dans le cartouche, non vérifié par des cotes")
    if cotes:
        n_arrondi = min(p.echelles_courantes, key=lambda c: abs(c - cotes[0]))
        n = float(n_arrondi) if abs(n_arrondi - cotes[0]) / n_arrondi * 100 <= p.cotes_ecart_max_pct else cotes[0]
        return ResultatEchelle(n, "cotes", "orange", f"1/{n:.0f} déduit de {cotes[1]} cotes concordantes", cotes[1])
    return ResultatEchelle(None, "aucune", "rouge", "Échelle introuvable : calez-la sur une cote connue")
