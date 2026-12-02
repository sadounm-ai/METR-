"""Rendu PNG d'une page de plan pour la visionneuse : PDF (MuPDF), image (redimensionnée), DXF (tracé)."""
from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from app.importers.pdf.lecteur import rendre_page
from app.models import PagePlan

ZOOM_MAX = 8.0


def rendre(page: PagePlan, zoom: float, cache: Path, p) -> Path:
    fichier = page.fichier
    zoom = max(0.05, min(zoom, ZOOM_MAX))
    if fichier.type in ("pdf", "cctp"):
        return rendre_page(Path(fichier.chemin), page.num_page, zoom, cache)
    cible = cache / f"{fichier.type}_p{page.num_page}_z{zoom:.2f}.png"
    if cible.exists():
        return cible
    cache.mkdir(parents=True, exist_ok=True)
    infos = page.infos or {}
    if fichier.type == "image":
        with Image.open(fichier.chemin) as im:
            l = int(infos.get("largeur_pt", im.width) * zoom)
            h = int(infos.get("hauteur_pt", im.height) * zoom)
            im.convert("L").resize((max(1, l), max(1, h)), Image.LANCZOS).save(cible)
        return cible
    # DXF / DWG : tracé des primitives (repère de page en points)
    from app.importers.sources import extraire_source
    prim = extraire_source(page, p).prim
    img = Image.new("L", (max(1, int(prim.largeur * zoom)), max(1, int(prim.hauteur * zoom))), 255)
    d = ImageDraw.Draw(img)
    for s in prim.segments:
        d.line([(s.x1 * zoom, s.y1 * zoom), (s.x2 * zoom, s.y2 * zoom)], fill=0 if s.mur else 120,
               width=max(1, int(zoom * (1.2 if s.mur else 0.5))))
    for c in prim.courbes:
        d.line([(x * zoom, y * zoom) for x, y in c.points], fill=120, width=max(1, int(zoom * 0.5)))
    for t in prim.textes:
        try:
            police = ImageFont.load_default(size=max(6, int((t.y1 - t.y0) * zoom * 0.9)))
        except TypeError:  # Pillow ancien
            police = ImageFont.load_default()
        d.text((t.x0 * zoom, t.y0 * zoom), t.texte, fill=60, font=police)
    img.save(cible)
    return cible
