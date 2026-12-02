"""Banc de précision (CDC §7.1) et recette du lot 2 (§8) sur plans PDF vectoriels.

Entrée : benchmark/reference.xlsx
  onglet « plans »  : fichier | page | echelle_connue | commentaire
  onglet « pieces » : fichier | page | piece | surface_m2      (métré manuel de référence)
Les fichiers sont cherchés dans --dossier (par défaut samples/pdf/reference).
Appariement : par nom de pièce (insensible casse/accents) ; les pièces de référence sans nom sont appariées aux
pièces détectées restantes de surface la plus proche.
Critère lot 2 : par plan, ≥ 90 % des pièces détectées et écart de surface global ≤ 3 %.

Usage : python benchmark/banc_precision.py [--reference …] [--dossier …]
Rapport : benchmark/rapports/banc_precision.html
"""
from __future__ import annotations

import argparse
import hashlib
import html
import sys
import tempfile
import time
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

import openpyxl

RACINE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RACINE / "backend"))

from sqlalchemy import select  # noqa: E402

from app.core.db import SessionLocal, init_engine  # noqa: E402
from app.core.format_fr import nombre_fr  # noqa: E402
from app.detection.classification import normaliser  # noqa: E402
from app.importers.pdf.service import ECHELLE_A_CALER, caler_echelle  # noqa: E402
from app.importers.traitement import traiter_fichier  # noqa: E402
from app.models import Fichier, PagePlan, Piece, Projet  # noqa: E402
from app.rules_engine.chargeur import charger_dossier  # noqa: E402
from shapely import wkt  # noqa: E402

SEUIL_DETECTION_PCT = 90.0
SEUIL_ECART_PCT = 3.0


@dataclass
class LignePiece:
    reference: str
    surface_ref: float
    detectee: str = ""
    surface_det: float | None = None

    @property
    def ecart_pct(self) -> float | None:
        return None if self.surface_det is None else abs(self.surface_det - self.surface_ref) / self.surface_ref * 100


@dataclass
class ResultatPlan:
    fichier: str
    page: int
    echelle: str = ""
    echelle_source: str = ""
    calage_manuel: bool = False
    duree_s: float = 0.0
    lignes: list[LignePiece] = field(default_factory=list)
    en_trop: list[str] = field(default_factory=list)

    @property
    def taux_detection(self) -> float:
        return 100 * sum(l.surface_det is not None for l in self.lignes) / len(self.lignes)

    @property
    def ecart_global(self) -> float:
        ref = sum(l.surface_ref for l in self.lignes if l.surface_det is not None)
        det = sum(l.surface_det for l in self.lignes if l.surface_det is not None)
        return abs(det - ref) / ref * 100 if ref else 100.0

    @property
    def ecart_max(self) -> float:
        return max((l.ecart_pct for l in self.lignes if l.ecart_pct is not None), default=100.0)

    @property
    def conforme(self) -> bool:
        return self.taux_detection >= SEUIL_DETECTION_PCT and self.ecart_global <= SEUIL_ECART_PCT


def lire_reference(chemin: Path) -> tuple[dict, dict]:
    cl = openpyxl.load_workbook(chemin, data_only=True)
    plans = {}
    for fichier, page, echelle, *_ in cl["plans"].iter_rows(min_row=2, values_only=True):
        if fichier:
            plans[(fichier, int(page or 1))] = float(echelle) if echelle else None
    pieces: dict = {}
    for fichier, page, piece, surface in cl["pieces"].iter_rows(min_row=2, values_only=True):
        if fichier and surface is not None:
            pieces.setdefault((fichier, int(page or 1)), []).append((piece or "", float(surface)))
    return plans, pieces


def apparier(reference: list[tuple[str, float]], detectees: list[tuple[str, float]]) -> tuple[list[LignePiece], list[str]]:
    restantes = list(detectees)
    lignes = []
    for nom, surface in reference:
        ligne = LignePiece(nom or "(sans nom)", surface)
        if nom:
            for d in restantes:
                if normaliser(d[0]) == normaliser(nom):
                    ligne.detectee, ligne.surface_det = d
                    restantes.remove(d)
                    break
        lignes.append(ligne)
    for ligne in lignes:  # pièces sans nom : surface la plus proche parmi les détectées restantes
        if ligne.surface_det is None and ligne.reference == "(sans nom)" and restantes:
            d = min(restantes, key=lambda x: abs(x[1] - ligne.surface_ref))
            ligne.detectee, ligne.surface_det = d
            restantes.remove(d)
    return lignes, [f"{n} ({nombre_fr(s)} m²)" for n, s in restantes]


def executer(reference: Path = RACINE / "benchmark" / "reference.xlsx",
             dossier: Path = RACINE / "samples" / "pdf" / "reference") -> list[ResultatPlan]:
    plans, pieces_ref = lire_reference(reference)
    catalogue = charger_dossier(RACINE / "rules")
    resultats = []
    with tempfile.TemporaryDirectory() as tmp:
        init_engine(f"sqlite:///{Path(tmp, 'banc.db').as_posix()}")
        with SessionLocal() as s:
            for (nom_fichier, num_page), echelle_connue in plans.items():
                chemin = dossier / nom_fichier
                debut = time.perf_counter()
                projet = Projet(nom=f"Banc {nom_fichier}", lots=["peinture"])
                s.add(projet)
                s.flush()
                f = Fichier(projet_id=projet.id, type="pdf", nom=nom_fichier, chemin=str(chemin), niveau="",
                            hash=hashlib.sha256(chemin.read_bytes()).hexdigest(), taille=chemin.stat().st_size)
                s.add(f)
                s.flush()
                traiter_fichier(s, f, catalogue)
                page = s.scalar(select(PagePlan).where(PagePlan.fichier_id == f.id, PagePlan.num_page == num_page))
                res = ResultatPlan(nom_fichier, num_page)
                if page.statut_detection == ECHELLE_A_CALER and echelle_connue:
                    caler_echelle(s, page, echelle_connue, catalogue.commun, acteur="banc")
                    res.calage_manuel = True
                s.commit()
                res.duree_s = time.perf_counter() - debut
                res.echelle = f"1/{nombre_fr(page.echelle, 0)}" if page.echelle else "—"
                res.echelle_source = (page.infos or {}).get("echelle_source", "")
                detectees = [(p.nom, wkt.loads(p.geometrie).area)
                             for p in s.scalars(select(Piece).where(Piece.page_id == page.id))]
                res.lignes, res.en_trop = apparier(pieces_ref.get((nom_fichier, num_page), []), detectees)
                resultats.append(res)
    return resultats


def rapport_html(resultats: list[ResultatPlan], cible: Path) -> Path:
    cible.parent.mkdir(parents=True, exist_ok=True)
    blocs = []
    for r in resultats:
        lignes = "".join(
            f"<tr class={'ok' if (l.ecart_pct is not None and l.ecart_pct <= SEUIL_ECART_PCT) else 'ko'}>"
            f"<td>{html.escape(l.reference)}</td><td>{html.escape(l.detectee) or '—'}</td>"
            f"<td>{nombre_fr(l.surface_ref, 3)}</td><td>{'—' if l.surface_det is None else nombre_fr(l.surface_det, 3)}</td>"
            f"<td>{'non détectée' if l.ecart_pct is None else nombre_fr(l.ecart_pct, 2) + ' %'}</td></tr>"
            for l in r.lignes)
        blocs.append(f"""<h2>{html.escape(r.fichier)} – page {r.page} : {'✔ conforme' if r.conforme else '✖ non conforme'}</h2>
<p>Échelle {r.echelle} ({html.escape(r.echelle_source)}{' – calée à la main par le banc' if r.calage_manuel else ''}) ·
pièces détectées {nombre_fr(r.taux_detection, 1)} % · écart global {nombre_fr(r.ecart_global, 3)} % ·
écart max {nombre_fr(r.ecart_max, 3)} % · durée {nombre_fr(r.duree_s, 2)} s</p>
<table><tr><th>Référence</th><th>Détectée</th><th>Manuel (m²)</th><th>Détecté (m²)</th><th>Écart</th></tr>{lignes}</table>
<p>Pièces détectées hors référence : {html.escape(', '.join(r.en_trop)) or 'aucune'}</p>""")
    cible.write_text(f"""<!doctype html><html lang=fr><meta charset=utf-8><title>Banc de précision</title>
<style>body{{font-family:system-ui;margin:24px;max-width:1000px}}td,th{{padding:3px 10px;border-bottom:1px solid #ddd;text-align:right}}
td:nth-child(-n+2),th:nth-child(-n+2){{text-align:left}}.ko{{background:#fde2e2}}</style>
<h1>Banc de précision – plans PDF vectoriels</h1>
<p>{datetime.now():%d/%m/%Y %H:%M} – critère : ≥ {nombre_fr(SEUIL_DETECTION_PCT, 0)} % des pièces détectées et écart global
≤ {nombre_fr(SEUIL_ECART_PCT, 0)} % par plan – {sum(r.conforme for r in resultats)}/{len(resultats)} plans conformes</p>
{''.join(blocs)}</html>""", encoding="utf-8")
    return cible


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--reference", type=Path, default=RACINE / "benchmark" / "reference.xlsx")
    ap.add_argument("--dossier", type=Path, default=RACINE / "samples" / "pdf" / "reference")
    args = ap.parse_args()
    resultats = executer(args.reference, args.dossier)
    for r in resultats:
        print(f"{r.fichier:<36} {r.echelle:>6} {r.echelle_source:<36} détectées {nombre_fr(r.taux_detection, 1):>6} %"
              f"  écart global {nombre_fr(r.ecart_global, 3):>6} %  max {nombre_fr(r.ecart_max, 3):>6} %"
              f"  {nombre_fr(r.duree_s, 2)} s  {'OK' if r.conforme else 'KO'}"
              f"{'  (échelle calée à la main)' if r.calage_manuel else ''}")
        for l in r.lignes:
            if l.ecart_pct is None or l.ecart_pct > SEUIL_ECART_PCT:
                print(f"    ✖ {l.reference} : {'non détectée' if l.ecart_pct is None else nombre_fr(l.ecart_pct, 2) + ' %'}")
    print("Rapport :", rapport_html(resultats, RACINE / "benchmark" / "rapports" / "banc_precision.html"))
    return 0 if all(r.conforme for r in resultats) else 1


if __name__ == "__main__":
    sys.exit(main())
