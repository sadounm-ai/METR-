"""Rattachement ouverture ↔ pièce par contact géométrique entre l'emprise de la baie et le contour de la pièce."""
from __future__ import annotations

from collections.abc import Hashable, Mapping

from shapely.geometry.base import BaseGeometry


def associer_ouvertures(pieces: Mapping[Hashable, BaseGeometry],
                        ouvertures: Mapping[Hashable, tuple[BaseGeometry, float | None]],
                        tolerance: float, ratio_min: float) -> list[tuple[Hashable, Hashable, float]]:
    """Renvoie (piece, ouverture, longueur de contact en m).

    Une ouverture est rattachée à une pièce si le contour de la pièce longe l'emprise de la baie
    (élargie de `tolerance`) sur au moins `ratio_min` × largeur de la baie. Un simple contact en coin
    ne suffit donc pas.
    """
    liens = []
    for oid, (emprise, largeur) in ouvertures.items():
        if emprise is None or emprise.is_empty:
            continue
        zone = emprise.buffer(tolerance, join_style="mitre")
        if not largeur:
            rect = emprise.minimum_rotated_rectangle
            cotes = [rect.exterior.coords[i] for i in range(3)]
            largeur = max(((cotes[i + 1][0] - cotes[i][0]) ** 2 + (cotes[i + 1][1] - cotes[i][1]) ** 2) ** 0.5
                          for i in range(2))
        for pid, poly in pieces.items():
            contact = poly.boundary.intersection(zone).length
            if contact >= ratio_min * largeur:
                liens.append((pid, oid, contact))
    return liens
