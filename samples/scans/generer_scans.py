"""Simule le scan des 3 plans de référence (impression puis numérisation) et complète benchmark/reference.xlsx.

Dégradations : 300 dpi, niveaux de gris, papier grisé, inclinaison 0,6°, flou, bruit, compression JPEG.
Sorties : *_scan.jpg (JPEG, résolution dans le fichier) et *_scan.pdf (PDF ne contenant qu'une image).
Les surfaces de référence sont celles des plans d'origine (métré manuel).
"""
from __future__ import annotations

import io
import sys
from pathlib import Path

import cv2
import numpy as np
import openpyxl
import pymupdf
from PIL import Image

ICI = Path(__file__).parent
RACINE = Path(__file__).resolve().parents[2]
DPI = 300


def scanner(pdf: Path, sortie_png: Path, sortie_pdf: Path, angle: float = 0.6, graine: int = 0) -> None:
    rnd = np.random.default_rng(graine)
    with pymupdf.open(pdf) as doc:
        page = doc[0]
        pix = page.get_pixmap(dpi=DPI, colorspace=pymupdf.csGRAY)
        largeur_pt, hauteur_pt = page.rect.width, page.rect.height
    img = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.width).astype(np.float32)
    img = 235 - (255 - img) * 0.9                                   # papier gris, encre un peu pâle
    h, w = img.shape
    m = cv2.getRotationMatrix2D((w / 2, h / 2), angle, 1.0)
    img = cv2.warpAffine(img, m, (w, h), borderValue=235)          # feuille légèrement de travers
    img = cv2.GaussianBlur(img, (0, 0), 0.8)
    img += rnd.normal(0, 6, img.shape)                             # grain du scanner
    img = np.clip(img, 0, 255).astype(np.uint8)
    ok, jpeg = cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, 70])
    img = cv2.imdecode(jpeg, cv2.IMREAD_GRAYSCALE)
    Image.fromarray(img).save(sortie_png, dpi=(DPI, DPI), quality=70)
    doc = pymupdf.open()
    p = doc.new_page(width=largeur_pt, height=hauteur_pt)
    p.insert_image(p.rect, stream=jpeg.tobytes())
    doc.save(sortie_pdf)


def generer(dossier_plans: Path = RACINE / "samples" / "pdf" / "reference", dossier: Path = ICI,
            reference: Path = RACINE / "benchmark" / "reference.xlsx") -> list[str]:
    dossier.mkdir(parents=True, exist_ok=True)
    cl = openpyxl.load_workbook(reference)
    plans, pieces = cl["plans"], cl["pieces"]
    lignes_plans = [r for r in plans.iter_rows(min_row=2, values_only=True) if r[0]]
    lignes_pieces = [r for r in pieces.iter_rows(min_row=2, values_only=True) if r[0]]
    sources = [r for r in lignes_plans if not str(r[0]).endswith(("_scan.jpg", "_scan.pdf"))]
    nouveaux = []
    for i, (fichier, page, echelle, *_) in enumerate(sources):
        if not str(fichier).endswith(".pdf"):
            continue
        base = Path(fichier).stem
        png, pdf = dossier / f"{base}_scan.jpg", dossier / f"{base}_scan.pdf"
        scanner(dossier_plans / fichier, png, pdf, angle=0.6 if i % 2 == 0 else -0.5, graine=i)
        for cible in (png, pdf):
            nouveaux.append((cible.name, page, echelle, f"scan simulé de {fichier} (300 dpi, inclinaison ±0,6°, bruit, JPEG)"))
            nouveaux += [("__piece__", cible.name, page, p, s) for f, page_p, p, s in lignes_pieces if f == fichier]
    # réécriture idempotente
    for feuille in (plans, pieces):
        feuille.delete_rows(2, feuille.max_row)
    for r in sources + [n for n in nouveaux if n[0] != "__piece__"]:
        plans.append(list(r))
    for r in [r for r in lignes_pieces if not str(r[0]).endswith(("_scan.jpg", "_scan.pdf"))] + \
             [n[1:] for n in nouveaux if n[0] == "__piece__"]:
        pieces.append(list(r))
    cl.save(reference)
    return [n[0] for n in nouveaux if n[0] != "__piece__"]


if __name__ == "__main__":
    print(generer())
