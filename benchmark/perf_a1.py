"""Mesure de performance (CDC §7) : plan A1 vectoriel chargé, 9 logements T3 au 1/50 (72 pièces) + bruit graphique.

Usage : python benchmark/perf_a1.py [nombre_de_traits_de_bruit]
"""
from __future__ import annotations

import random
import sys
import tempfile
import time
from pathlib import Path

import pymupdf

RACINE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RACINE / "backend"))
sys.path.insert(0, str(RACINE / "samples" / "pdf"))

from shapely.geometry import LineString  # noqa: E402

from app.detection.echelle import PT_EN_M, determiner_echelle  # noqa: E402
from app.detection.plan_vectoriel import EntreePlan, detecter  # noqa: E402
from app.importers.pdf.extraction import extraire_page  # noqa: E402
from app.rules_engine.chargeur import charger_dossier  # noqa: E402


def generer_a1(chemin: Path, bruit: int) -> None:
    import generer_plans_reference as g
    tmp = chemin.with_name("t3.pdf")
    g.plan_logement(tmp)
    src = pymupdf.open(tmp)
    doc = pymupdf.open()
    page = doc.new_page(width=841 * 72 / 25.4, height=594 * 72 / 25.4)  # A1 paysage
    w, h = 270 * 72 / 25.4, 180 * 72 / 25.4  # chaque logement : zone du plan d'origine (sans cartouche)
    clip = pymupdf.Rect(40 * 72 / 25.4, 80 * 72 / 25.4, 40 * 72 / 25.4 + w, 80 * 72 / 25.4 + h)
    for i in range(3):
        for j in range(3):
            cible = pymupdf.Rect(10 + i * (w + 10), 10 + j * (h + 10), 10 + i * (w + 10) + w, 10 + j * (h + 10) + h)
            page.show_pdf_page(cible, src, 0, clip=clip)
    rnd = random.Random(1)
    for _ in range(bruit):  # mobilier, hachures, trames : traits fins
        x, y = rnd.uniform(20, page.rect.width - 20), rnd.uniform(20, page.rect.height - 80)
        page.draw_line((x, y), (x + rnd.uniform(-8, 8), y + rnd.uniform(-8, 8)), width=0.15)
    page.insert_text((page.rect.width - 300, page.rect.height - 30), "Échelle 1/50", fontsize=10)
    doc.save(chemin)


def main() -> None:
    bruit = int(sys.argv[1]) if len(sys.argv) > 1 else 20000
    commun = charger_dossier(RACINE / "rules").commun
    with tempfile.TemporaryDirectory() as d:
        chemin = Path(d) / "a1.pdf"
        generer_a1(chemin, bruit)
        t0 = time.perf_counter()
        prim = extraire_page(chemin, 1, commun.detection_plan)
        t1 = time.perf_counter()
        ech = determiner_echelle(prim, commun.detection_plan)
        k, hauteur = ech.n * PT_EN_M, prim.hauteur
        reel = prim.transformer(lambda x, y: (k * x, k * (hauteur - y)), k)
        entree = EntreePlan([LineString([(s.x1, s.y1), (s.x2, s.y2)]) for s in reel.segments if s.mur],
                            [LineString([(s.x1, s.y1), (s.x2, s.y2)]) for s in reel.segments if not s.mur],
                            [c.points for c in reel.courbes], reel.textes)
        t2 = time.perf_counter()
        res = detecter(entree, commun)
        t3 = time.perf_counter()
    print(f"A1 : {len(prim.segments)} traits ({sum(s.mur for s in prim.segments)} murs), {len(prim.textes)} textes, "
          f"échelle 1/{ech.n:.0f} ({ech.source})")
    print(f"extraction {t1 - t0:.1f} s · échelle {t2 - t1:.1f} s · détection {t3 - t2:.1f} s · total {t3 - t0:.1f} s")
    print(f"{len(res.pieces)} pièces, {len(res.ouvertures)} baies, {len(res.murs)} murs (attendu : 72 pièces, 126 baies)")


if __name__ == "__main__":
    main()
