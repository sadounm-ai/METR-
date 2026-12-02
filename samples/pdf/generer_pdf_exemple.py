"""Génère samples/pdf/plan_exemple.pdf : plan vectoriel A3 du logement d'exemple au 1/50 (pour le lot 0)."""
from __future__ import annotations

import sys
from pathlib import Path

import pymupdf

MM = 72 / 25.4
ECHELLE = 50  # 1/50 : 1 m = 20 mm papier
PIECES = [("Chambre 1", 0.0, 0.0, 4.0, 3.0), ("Séjour", 4.1, 0.0, 9.1, 4.0),
          ("Salle de bain", 0.0, 3.1, 2.0, 5.6), ("Cellier", 2.1, 3.1, 4.0, 4.0)]


def generer(sortie: Path) -> Path:
    doc = pymupdf.open()
    page = doc.new_page(width=420 * MM, height=297 * MM)
    ox, oy = 60 * MM, 240 * MM

    def pt(x, y):
        return pymupdf.Point(ox + x * 1000 / ECHELLE * MM, oy - y * 1000 / ECHELLE * MM)

    for nom, x0, y0, x1, y1 in PIECES:
        page.draw_rect(pymupdf.Rect(pt(x0, y1), pt(x1, y0)), color=(0, 0, 0), width=0.8)
        c = pt((x0 + x1) / 2, (y0 + y1) / 2)
        page.insert_text(pymupdf.Point(c.x - 15 * MM, c.y), nom, fontsize=9)
        page.insert_text(pymupdf.Point(c.x - 15 * MM, c.y + 4 * MM),
                         f"{(x1 - x0) * (y1 - y0):.2f} m²".replace(".", ","), fontsize=7)
    page.draw_rect(pymupdf.Rect(pt(-0.2, 5.8), pt(9.3, -0.2)), color=(0, 0, 0), width=2)
    page.insert_text(pymupdf.Point(300 * MM, 280 * MM), "MétréLocal – plan d'exemple – RDC – échelle 1/50",
                     fontsize=10)
    sortie.parent.mkdir(parents=True, exist_ok=True)
    doc.save(sortie)
    return sortie


if __name__ == "__main__":
    cible = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).with_name("plan_exemple.pdf")
    print(generer(cible))
