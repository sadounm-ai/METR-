"""Plans scannés (images, PDF « image ») : vectorisation OpenCV et lecture des textes par OCR.

Sortie : des primitives dans le repère de la page en points (1 px = 72/dpi pt), comme un PDF vectoriel, pour
réutiliser toute la chaîne du lot 2 (échelle, détection, questions). Pas de redressement : la détection accepte
n'importe quel angle et l'aire d'une pièce ne dépend pas de la rotation.
"""
from __future__ import annotations

import logging
import os
import shutil
from dataclasses import dataclass, field
from pathlib import Path

import cv2
import numpy as np
import pymupdf

from app.detection.primitives import Primitives, Segment, Texte
from app.rules_engine.schemas import DetectionPlanDef

log = logging.getLogger(__name__)
DPI_RENDU_PDF = 300
DPI_PAR_DEFAUT = 200  # image sans résolution enregistrée (signalé)
# Bruit d'un scan : simplification des contours, tolérance d'accrochage et d'alignement (en pixels / degrés)
EPSILON_CONTOUR_PX = 2.5
TOLERANCE_SCAN_PX = 3.0
ANGLE_SCAN_DEG = 6.0


@dataclass
class ResultatRaster:
    prim: Primitives
    dpi: float
    dpi_connu: bool
    ocr: bool
    infos: dict = field(default_factory=dict)


def page_pdf_scannee(chemin: Path, num_page: int) -> bool:
    """Page faite d'une image couvrant l'essentiel de la page, sans (ou presque) traits vectoriels."""
    with pymupdf.open(chemin) as doc:
        page = doc[num_page - 1]
        surface = page.rect.width * page.rect.height
        couverture = 0.0
        for info in page.get_image_info():
            r = pymupdf.Rect(info["bbox"]) & page.rect
            couverture = max(couverture, r.width * r.height / surface if surface else 0)
        return couverture >= 0.6 and len(page.get_drawings()) < 30


def charger_pdf(chemin: Path, num_page: int) -> tuple[np.ndarray, float, float, float]:
    """Image en niveaux de gris de la page, dpi, largeur et hauteur de la page affichée en points."""
    with pymupdf.open(chemin) as doc:
        page = doc[num_page - 1]
        pix = page.get_pixmap(dpi=DPI_RENDU_PDF, colorspace=pymupdf.csGRAY)
        img = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.stride)[:, :pix.width].copy()
        return img, DPI_RENDU_PDF, page.rect.width, page.rect.height


def charger_image(chemin: Path) -> tuple[np.ndarray, float, bool]:
    from PIL import Image
    with Image.open(chemin) as im:
        dpi = im.info.get("dpi", (0, 0))[0]
        img = np.array(im.convert("L"))
    dpi_connu = bool(dpi and dpi > 30)
    return img, float(dpi) if dpi_connu else float(DPI_PAR_DEFAUT), dpi_connu


def _encre(gris: np.ndarray) -> np.ndarray:
    """Masque de l'encre : fond (papier jauni, ombres) normalisé puis seuil d'Otsu."""
    fond = cv2.morphologyEx(gris, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_RECT, (41, 41)))
    norm = cv2.divide(gris, fond, scale=255)
    _, masque = cv2.threshold(norm, 0, 255, cv2.THRESH_BINARY_INV | cv2.THRESH_OTSU)
    return masque


def _segments_contours(masque: np.ndarray, pt_px: float, aire_min_px: float, epsilon_px: float) -> list[Segment]:
    contours, _ = cv2.findContours(masque, cv2.RETR_LIST, cv2.CHAIN_APPROX_NONE)
    segs = []
    for c in contours:
        if cv2.contourArea(c) < aire_min_px and cv2.arcLength(c, True) < 4 * np.sqrt(aire_min_px):
            continue
        approx = cv2.approxPolyDP(c, epsilon_px, True).reshape(-1, 2).astype(float)
        if len(approx) < 2:
            continue
        for i in range(len(approx)):
            (x1, y1), (x2, y2) = approx[i], approx[(i + 1) % len(approx)]
            if (x1, y1) != (x2, y2):
                segs.append(Segment(x1 * pt_px, y1 * pt_px, x2 * pt_px, y2 * pt_px, 0.0, "scan-murs", True))
    return segs


def _recoller(lignes: list[tuple[float, float, float, float]], ecart_px: float, angle_deg: float = 1.5):
    """Recolle les morceaux colinéaires d'un même trait (le LSD coupe les longues lignes d'un scan)."""
    cos_max = np.cos(np.radians(angle_deg))
    lignes = [list(l) for l in lignes]
    fusion = True
    while fusion:
        fusion = False
        lignes.sort(key=lambda l: (min(l[0], l[2]), min(l[1], l[3])))
        for i in range(len(lignes)):
            a = lignes[i]
            if a is None:
                continue
            ua = np.array([a[2] - a[0], a[3] - a[1]], float)
            la = np.linalg.norm(ua)
            if not la:
                continue
            ua /= la
            for j in range(i + 1, len(lignes)):
                b = lignes[j]
                if b is None:
                    continue
                ub = np.array([b[2] - b[0], b[3] - b[1]], float)
                lb = np.linalg.norm(ub)
                if not lb or abs(ua @ ub / lb) < cos_max:
                    continue
                pts = np.array([a[:2], a[2:], b[:2], b[2:]], float)
                normale = np.array([-ua[1], ua[0]])
                if abs((pts[2] - pts[0]) @ normale) > ecart_px or abs((pts[3] - pts[0]) @ normale) > ecart_px:
                    continue
                t = (pts - pts[0]) @ ua
                ta, tb = sorted(t[:2]), sorted(t[2:])
                if tb[0] - ta[1] > ecart_px * 2 or ta[0] - tb[1] > ecart_px * 2:
                    continue  # trop éloignés le long du trait
                p0, p1 = pts[np.argmin(t)], pts[np.argmax(t)]
                lignes[i] = a = [p0[0], p0[1], p1[0], p1[1]]
                ua = (p1 - p0) / np.linalg.norm(p1 - p0)
                lignes[j] = None
                fusion = True
        lignes = [l for l in lignes if l is not None]
    return lignes


def _segments_fins(gris_sans_murs: np.ndarray, pt_px: float, longueur_min_px: float) -> list[Segment]:
    """Traits fins (cotes, vitrages, battants) : LSD sur l'image en niveaux de gris, où même un trait de 0,5 px
    laisse un gradient exploitable (la binarisation le fragmente)."""
    lsd = cv2.createLineSegmentDetector()
    brutes = lsd.detect(gris_sans_murs)[0]
    # forme (N, 1, 4) ou (N, 4) selon la version d'OpenCV
    lignes = [tuple(l) for l in (np.asarray(brutes).reshape(-1, 4) if brutes is not None else [])]
    lignes = _recoller([l for l in lignes if np.hypot(l[2] - l[0], l[3] - l[1]) >= 3], ecart_px=3)
    segs = []
    for x1, y1, x2, y2 in lignes:
        if np.hypot(x2 - x1, y2 - y1) >= longueur_min_px:
            segs.append(Segment(float(x1) * pt_px, float(y1) * pt_px, float(x2) * pt_px, float(y2) * pt_px, 0.1,
                                "scan-traits", False))
    return segs


def tesseract_disponible() -> bool:
    chemin = os.getenv("TESSERACT_PATH", "")
    if chemin:
        import pytesseract
        pytesseract.pytesseract.tesseract_cmd = chemin
        return Path(chemin).exists()
    return shutil.which("tesseract") is not None


def _blocs_texte(propre: np.ndarray, dpi: float) -> list[tuple[int, int, int, int]]:
    """Zones candidates : composantes de la taille d'un caractère (2 à 12 mm de haut sur le papier) regroupées en
    lignes par une dilatation horizontale."""
    _, encre = cv2.threshold(propre, 0, 255, cv2.THRESH_BINARY_INV | cv2.THRESH_OTSU)
    px_mm = dpi / 25.4
    n, et, st, _ = cv2.connectedComponentsWithStats(encre, connectivity=8)
    lettres = np.zeros_like(encre)
    for i in range(1, n):
        x, y, w, h, a = st[i]
        if (0.8 * px_mm <= h <= 12 * px_mm and w <= 15 * px_mm or 0.8 * px_mm <= w <= 12 * px_mm and h <= 15 * px_mm) \
                and a >= 4:
            lettres[et == i] = 255
    hauteur = int(2.5 * px_mm)
    horizontales = cv2.dilate(lettres, cv2.getStructuringElement(cv2.MORPH_RECT, (hauteur, max(1, hauteur // 4))))
    verticales = cv2.dilate(lettres, cv2.getStructuringElement(cv2.MORPH_RECT, (max(1, hauteur // 4), hauteur)))
    # une zone verticale n'est retenue que si elle ne se lit pas déjà comme une ligne horizontale
    n_h, et_h, st_h, _ = cv2.connectedComponentsWithStats(horizontales, connectivity=8)
    lignes = horizontales.copy()
    n_v, et_v, st_v, _ = cv2.connectedComponentsWithStats(verticales, connectivity=8)
    for i in range(1, n_v):
        x, y, w, h, _ = st_v[i]
        if h > 2.5 * w:
            lignes[y:y + h, x:x + w] = np.maximum(lignes[y:y + h, x:x + w], verticales[y:y + h, x:x + w])
    n, _, st, _ = cv2.connectedComponentsWithStats(lignes, connectivity=8)
    blocs = []
    for i in range(1, n):
        x, y, w, h, _ = st[i]
        if h >= 1.2 * px_mm and w >= 1.2 * px_mm:
            blocs.append((x, y, w, h))
    return blocs


def _lire_bloc(crop: np.ndarray) -> tuple[str, float]:
    import pytesseract
    d = pytesseract.image_to_data(crop, lang="fra", config="--psm 7", output_type=pytesseract.Output.DICT)
    mots = [(d["text"][i], float(d["conf"][i])) for i in range(len(d["text"])) if d["text"][i].strip()]
    if not mots:
        return "", 0.0
    return " ".join(m for m, _ in mots), sum(c for _, c in mots) / len(mots)


def _fusionner_lignes(textes: list[Texte]) -> list[Texte]:
    """Réunit les blocs voisins d'une même ligne horizontale (« Échelle : » + « 1/50 »)."""
    restants = sorted([t for t in textes if t.angle == 0.0], key=lambda t: (t.x0, t.y0))
    fusionnes: list[Texte] = []
    for t in restants:
        for f in fusionnes:
            h = max(f.y1 - f.y0, t.y1 - t.y0)
            if abs((f.y0 + f.y1) / 2 - (t.y0 + t.y1) / 2) < 0.5 * h and 0 <= t.x0 - f.x1 < 1.5 * h:
                f.texte, f.x1 = f"{f.texte} {t.texte}", max(f.x1, t.x1)
                f.y0, f.y1 = min(f.y0, t.y0), max(f.y1, t.y1)
                break
        else:
            fusionnes.append(Texte(t.texte, t.x0, t.y0, t.x1, t.y1, t.taille, t.angle))
    return fusionnes + [t for t in textes if t.angle != 0.0]


def _ocr(propre: np.ndarray, pt_px: float, confiance_min: float, dpi: float) -> list[Texte]:
    textes = []
    marge = int(dpi / 25.4)
    for x, y, w, h in _blocs_texte(propre, dpi):
        x0, y0 = max(0, x - marge), max(0, y - marge)
        crop = propre[y0:y + h + marge, x0:x + w + marge]
        angle = 0.0
        if h > 1.5 * w:  # texte vertical (cote tournée) : on essaie les deux sens de lecture
            essais = [(_lire_bloc(cv2.rotate(crop, cv2.ROTATE_90_CLOCKWISE)), 90.0),
                      (_lire_bloc(cv2.rotate(crop, cv2.ROTATE_90_COUNTERCLOCKWISE)), -90.0)]
            (texte, conf), angle = max(essais, key=lambda e: e[0][1])
        else:
            texte, conf = _lire_bloc(crop)
        if conf < confiance_min or not any(ch.isalnum() for ch in texte):
            continue
        taille = (w if angle else h) * pt_px
        textes.append(Texte(texte, float(x) * pt_px, float(y) * pt_px, float(x + w) * pt_px, float(y + h) * pt_px,
                            float(taille), angle))
    return _fusionner_lignes(textes)


def vectoriser(gris: np.ndarray, dpi: float, p: DetectionPlanDef, largeur_pt: float | None = None,
               hauteur_pt: float | None = None, dpi_connu: bool = True, ocr: bool = True) -> ResultatRaster:
    pt_px = 72.0 / dpi
    encre = _encre(gris)
    # murs : traits plus épais que le seuil (en points, converti en pixels) ; le reste disparaît à l'ouverture
    seuil_px = max(2, int(round(p.epaisseur_trait_mur_min_pt / pt_px)) + 1)
    noyau = cv2.getStructuringElement(cv2.MORPH_RECT, (seuil_px, seuil_px))
    murs = cv2.morphologyEx(encre, cv2.MORPH_OPEN, noyau)
    # petites taches restantes (lettres grasses, points) : retirées
    n, etiquettes, stats, _ = cv2.connectedComponentsWithStats(murs, connectivity=8)
    aire_min = (6 * seuil_px) ** 2
    px_mm = dpi / 25.4
    garder = np.zeros(n, dtype=bool)
    for i in range(1, n):
        x, y, w, h, aire = stats[i]
        # un mur est long (≥ 5 mm sur le papier) ; un petit élément isolé n'est gardé que s'il est plein (poteau) ;
        # les lettres grasses et symboles sont écartés
        plein = aire / max(w * h, 1) >= 0.7 and min(w, h) >= px_mm
        garder[i] = max(w, h) >= 5 * px_mm or plein
    murs = np.where(garder[etiquettes], 255, 0).astype(np.uint8)
    gris_sans_murs = gris.copy()
    gris_sans_murs[cv2.dilate(murs, noyau, iterations=2) > 0] = int(np.median(gris))
    segments = _segments_contours(murs, pt_px, aire_min_px=aire_min, epsilon_px=EPSILON_CONTOUR_PX)
    segments += _segments_fins(gris_sans_murs, pt_px, longueur_min_px=8 * seuil_px)
    textes = []
    if ocr:
        # OCR sur une image débarrassée des murs et des traits longs (étiquettes dans le mobilier, cotes)
        propre = gris.copy()
        propre[cv2.dilate(murs, noyau, iterations=2) > 0] = 255
        for sg in segments:
            if not sg.mur and np.hypot(sg.x2 - sg.x1, sg.y2 - sg.y1) / pt_px > 60 * seuil_px / 3:
                cv2.line(propre, (int(sg.x1 / pt_px), int(sg.y1 / pt_px)), (int(sg.x2 / pt_px), int(sg.y2 / pt_px)),
                         255, max(2, seuil_px))
        textes = _ocr(propre, pt_px, 55, dpi)
    h, w = gris.shape
    prim = Primitives(largeur_pt or w * pt_px, hauteur_pt or h * pt_px, segments, [], [], textes)
    infos = {"dpi": float(dpi), "dpi_connu": bool(dpi_connu), "ocr": ocr, "mots_ocr": len(textes),
             "traits_murs_px": int(np.count_nonzero(murs)), "seuil_mur_px": seuil_px}
    return ResultatRaster(prim, dpi, dpi_connu, ocr, infos)


def extraire_raster(chemin: Path, num_page: int, type_fichier: str, p: DetectionPlanDef) -> ResultatRaster:
    ocr = tesseract_disponible()
    if type_fichier == "image":
        gris, dpi, connu = charger_image(chemin)
        return vectoriser(gris, dpi, p, dpi_connu=connu, ocr=ocr)
    gris, dpi, l, h = charger_pdf(chemin, num_page)
    return vectoriser(gris, dpi, p, l, h, True, ocr)
