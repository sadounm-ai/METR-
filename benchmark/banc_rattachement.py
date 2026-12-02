"""Banc de rattachement DPGF (recette du lot 4 : ≥ 80 % des rattachements proposés sont justes).

Entrée : benchmark/reference_dpgf.xlsx, onglet « attendus » : fichier | regle_code | article_attendu (code ; vide =
aucun article ne doit être proposé). Les DPGF sont cherchés dans --dossier (par défaut samples/dpgf).
Mesures : précision des propositions (justes / proposées), couverture (proposées / attendues).
Usage : python benchmark/banc_rattachement.py [--reference …] [--dossier …]
"""
from __future__ import annotations

import argparse
import html
import sys
from collections import defaultdict
from datetime import datetime
from pathlib import Path

import openpyxl

RACINE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RACINE / "backend"))

from app.core.format_fr import nombre_fr  # noqa: E402
from app.dpgf.rattachement import ArticleCandidat, proposer  # noqa: E402
from app.importers.dpgf.lecteur import lire_dpgf  # noqa: E402
from app.rules_engine.chargeur import charger_dossier  # noqa: E402

SEUIL_RECETTE_PCT = 80.0


def executer(reference: Path, dossier: Path) -> dict:
    catalogue = charger_dossier(RACINE / "rules")
    regles = {r.code: r for lot in catalogue.lots.values() for r in lot.regles}
    attendus: dict[str, dict[str, str]] = defaultdict(dict)
    for fichier, regle, article, *_ in openpyxl.load_workbook(reference)["attendus"].iter_rows(min_row=2, values_only=True):
        if fichier:
            attendus[fichier][regle] = str(article or "")
    lignes = []
    for fichier, table in attendus.items():
        articles = lire_dpgf(dossier / fichier).articles
        candidats = [ArticleCandidat(i, a.code, a.libelle, a.unite, a.chapitre) for i, a in enumerate(articles)]
        props = proposer([regles[c] for c in table], candidats, catalogue.commun.rattachement)
        for code, attendu in table.items():
            meilleur = props[code][0] if props[code] else None
            propose = meilleur.article.code if meilleur else ""
            lignes.append({"fichier": fichier, "regle": code, "attendu": attendu, "propose": propose,
                           "score": meilleur.score if meilleur else None,
                           "justification": meilleur.justification if meilleur else "aucune proposition",
                           "juste": propose == attendu})
    proposees = [l for l in lignes if l["propose"]]
    justes = [l for l in proposees if l["juste"]]
    return {"lignes": lignes, "precision_pct": 100 * len(justes) / len(proposees) if proposees else 0.0,
            "couverture_pct": 100 * len(proposees) / len([l for l in lignes if l["attendu"]] or [1]),
            "justes": len(justes), "proposees": len(proposees)}


def rapport_html(res: dict, cible: Path) -> Path:
    cible.parent.mkdir(parents=True, exist_ok=True)
    lignes = "".join(
        f"<tr class={'ok' if l['juste'] else 'ko'}><td>{html.escape(l['fichier'])}</td><td>{l['regle']}</td>"
        f"<td>{l['attendu'] or '—'}</td><td>{l['propose'] or '—'}</td>"
        f"<td>{'' if l['score'] is None else nombre_fr(l['score'], 2)}</td><td>{html.escape(l['justification'])}</td></tr>"
        for l in res["lignes"])
    cible.write_text(f"""<!doctype html><html lang=fr><meta charset=utf-8><title>Banc de rattachement</title>
<style>body{{font-family:system-ui;margin:24px}}td,th{{padding:3px 8px;border-bottom:1px solid #ddd;text-align:left}}
.ko{{background:#fde2e2}}</style><h1>Banc de rattachement DPGF</h1>
<p>{datetime.now():%d/%m/%Y %H:%M} – précision {nombre_fr(res['precision_pct'], 1)} % ({res['justes']}/{res['proposees']})
– couverture {nombre_fr(res['couverture_pct'], 1)} % – critère ≥ {nombre_fr(SEUIL_RECETTE_PCT, 0)} %</p>
<table><tr><th>DPGF</th><th>Ouvrage</th><th>Attendu</th><th>Proposé</th><th>Score</th><th>Justification</th></tr>
{lignes}</table></html>""", encoding="utf-8")
    return cible


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--reference", type=Path, default=RACINE / "benchmark" / "reference_dpgf.xlsx")
    ap.add_argument("--dossier", type=Path, default=RACINE / "samples" / "dpgf")
    a = ap.parse_args()
    res = executer(a.reference, a.dossier)
    for l in res["lignes"]:
        print(f"{'OK' if l['juste'] else 'KO'}  {l['fichier']:<30} {l['regle']:<28} attendu {l['attendu'] or '—':<7} "
              f"proposé {l['propose'] or '—':<7} {'' if l['score'] is None else nombre_fr(l['score'], 2)}")
    print(f"\nPrécision {nombre_fr(res['precision_pct'], 1)} % ({res['justes']}/{res['proposees']}), couverture "
          f"{nombre_fr(res['couverture_pct'], 1)} %")
    print("Rapport :", rapport_html(res, RACINE / "benchmark" / "rapports" / "banc_rattachement.html"))
    return 0 if res["precision_pct"] >= SEUIL_RECETTE_PCT else 1


if __name__ == "__main__":
    sys.exit(main())
