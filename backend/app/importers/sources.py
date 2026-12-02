"""Source d'un plan : PDF vectoriel, scan (image ou PDF image) ou dessin DXF/DWG → primitives dans un repère de page.

Toute la suite (échelle, détection, questions, enregistrement) est commune. Les extractions coûteuses (scan :
vectorisation + OCR) sont mises en cache sur disque à côté du fichier.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

from app.detection.echelle import ResultatEchelle
from app.detection.primitives import Primitives, primitives_depuis_dict
from app.models import Fichier, PagePlan
from app.rules_engine.schemas import DetectionPlanDef

VERSION_CACHE = 3  # à incrémenter quand l'extraction change


@dataclass
class Source:
    prim: Primitives
    nature: str                                 # vectoriel, scan, dxf
    echelle_imposee: ResultatEchelle | None = None
    tolerance_pt: float | None = None           # bruit d'un scan, en points de page
    calques: list[str] = field(default_factory=list)
    calques_murs: list[str] = field(default_factory=list)
    infos: dict = field(default_factory=dict)


def chemin_dessin(fichier: Fichier) -> Path:
    """Chemin du fichier à lire : un DWG est lu dans sa conversion DXF."""
    chemin = Path(fichier.chemin)
    return chemin.with_suffix(".dxf") if fichier.type == "dwg" else chemin


def _cache(fichier: Fichier, page: PagePlan, cle: str) -> Path:
    return Path(fichier.chemin).parent / ".cache" / f"{fichier.hash[:16]}_p{page.num_page}_{cle}_v{VERSION_CACHE}.json"


def extraire_source(page: PagePlan, p: DetectionPlanDef) -> Source:
    fichier = page.fichier
    infos = page.infos or {}
    if fichier.type in ("dxf", "dwg"):
        from app.importers.dxf.lecteur import lire_dxf
        r = lire_dxf(chemin_dessin(fichier), p, infos.get("calques_murs"))
        ech = ResultatEchelle(r.echelle_n, f"unités du dessin ({r.unite})", r.unite_confiance,
                              f"dessin à l'échelle 1 en {r.unite}")
        return Source(r.prim, "dxf", ech, None, r.calques, r.calques_murs, r.infos)
    from app.importers.raster.lecteur import TOLERANCE_SCAN_PX, extraire_raster, page_pdf_scannee
    scan = fichier.type == "image" or page_pdf_scannee(Path(fichier.chemin), page.num_page)
    if not scan:
        from app.importers.pdf.extraction import extraire_page
        return Source(extraire_page(Path(fichier.chemin), page.num_page, p), "vectoriel")
    cache = _cache(fichier, page, "scan")
    if cache.exists():
        d = json.loads(cache.read_text(encoding="utf-8"))
        return _avec_vision(Source(primitives_depuis_dict(d["prim"]), "scan", None, d["tolerance_pt"],
                                   infos=d["infos"]), infos)
    r = extraire_raster(Path(fichier.chemin), page.num_page, fichier.type, p)
    tolerance = TOLERANCE_SCAN_PX * 72.0 / r.dpi
    cache.parent.mkdir(parents=True, exist_ok=True)
    cache.write_text(json.dumps({"prim": r.prim.en_dict(), "tolerance_pt": tolerance, "infos": r.infos},
                                default=float), encoding="utf-8")  # types NumPy éventuels convertis
    return _avec_vision(Source(r.prim, "scan", None, tolerance, infos=r.infos), infos)


def _avec_vision(src: Source, infos_page: dict) -> Source:
    """Textes lus par le modèle de vision (action utilisateur) : ils remplacent les étiquettes de l'OCR ; les cotes
    lues par l'OCR sont conservées."""
    textes_ia = infos_page.get("textes_ia")
    if textes_ia:
        from app.detection.primitives import Texte
        cotes = [t for t in src.prim.textes if t.texte.replace(",", "").replace(".", "").strip().isdigit()]
        src.prim.textes = cotes + [Texte(**t) for t in textes_ia]
        src.infos = src.infos | {"textes": "lus par l'IA (vision) + cotes OCR"}
    return src
