"""PDF : inventaire des pages et rendu raster (le vectoriel arrive au lot 2)."""
from __future__ import annotations

from pathlib import Path

import pymupdf

POINT_EN_MM = 25.4 / 72


class ErreurPdf(ValueError):
    pass


def pages_pdf(chemin: Path) -> list[tuple[int, float, float]]:
    """(numéro de page à partir de 1, largeur mm, hauteur mm)."""
    try:
        with pymupdf.open(chemin) as doc:
            return [(i + 1, p.rect.width * POINT_EN_MM, p.rect.height * POINT_EN_MM) for i, p in enumerate(doc)]
    except Exception as exc:
        raise ErreurPdf(f"PDF illisible : {exc}") from exc


def rendre_page(chemin: Path, num_page: int, zoom: float, cache: Path) -> Path:
    zoom = max(0.1, min(zoom, 8.0))
    cible = cache / f"{chemin.stem}_p{num_page}_z{zoom:.2f}.png"
    if not cible.exists():
        cache.mkdir(parents=True, exist_ok=True)
        with pymupdf.open(chemin) as doc:
            pix = doc[num_page - 1].get_pixmap(matrix=pymupdf.Matrix(zoom, zoom), alpha=False)
            pix.save(cible)
    return cible
