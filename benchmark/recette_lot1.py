"""Recette du lot 1 (CDC §8) : surfaces de murs et plafonds par pièce identiques au calcul manuel à 1 % près.

Usage (depuis la racine) : python benchmark/recette_lot1.py
Produit un tableau en console et benchmark/rapports/recette_lot1.html.
"""
from __future__ import annotations

import html
import sys
import tempfile
from datetime import datetime
from pathlib import Path

import yaml

RACINE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RACINE / "backend"))

from sqlalchemy import select  # noqa: E402

from app.core.db import SessionLocal, init_engine  # noqa: E402
from app.core.format_fr import nombre_fr  # noqa: E402
from app.importers.traitement import traiter_fichier  # noqa: E402
from app.metre.service import calculer_projet  # noqa: E402
from app.models import Fichier, LigneMetre, Piece, Projet, Regle  # noqa: E402
from app.rules_engine.chargeur import charger_dossier  # noqa: E402


def executer(reference: Path = RACINE / "benchmark" / "reference_lot1.yaml") -> dict:
    ref = yaml.safe_load(reference.read_text(encoding="utf-8"))
    catalogue = charger_dossier(RACINE / "rules")
    with tempfile.TemporaryDirectory() as tmp:
        init_engine(f"sqlite:///{Path(tmp, 'recette.db').as_posix()}")
        with SessionLocal() as s:
            projet = Projet(nom="Recette lot 1", lots=["peinture"])
            s.add(projet)
            s.flush()
            chemin = RACINE / ref["fichier"]
            f = Fichier(projet_id=projet.id, type="ifc", nom=chemin.name, chemin=str(chemin), niveau="RDC",
                        hash="recette", taille=chemin.stat().st_size)
            s.add(f)
            s.flush()
            traiter_fichier(s, f, catalogue)
            calculer_projet(s, projet.id, catalogue, acteur="systeme")
            calcule = {(p.nom, r.code): l.quantite for l, p, r in s.execute(
                select(LigneMetre, Piece, Regle).join(Piece, Piece.id == LigneMetre.piece_id)
                .join(Regle, Regle.id == LigneMetre.regle_id).where(LigneMetre.projet_id == projet.id))}
    lignes = []
    for piece, attendus in ref["pieces"].items():
        for code, attendu in attendus.items():
            obtenu = calcule.get((piece, code))
            ecart = None if obtenu is None else abs(obtenu - attendu) / attendu * 100
            lignes.append({"piece": piece, "regle": code, "attendu": attendu, "obtenu": obtenu, "ecart_pct": ecart,
                           "ok": ecart is not None and ecart <= ref["tolerance_pct"]})
    total_att = sum(l["attendu"] for l in lignes)
    total_obt = sum(l["obtenu"] or 0 for l in lignes)
    return {"tolerance_pct": ref["tolerance_pct"], "lignes": lignes, "conformes": sum(l["ok"] for l in lignes),
            "ecart_max_pct": max(100.0 if l["ecart_pct"] is None else l["ecart_pct"] for l in lignes),
            "ecart_global_pct": abs(total_obt - total_att) / total_att * 100, "total_attendu": total_att,
            "total_obtenu": total_obt}


def rapport_html(res: dict, cible: Path) -> Path:
    cible.parent.mkdir(parents=True, exist_ok=True)
    lignes = "".join(
        f"<tr class={'ok' if l['ok'] else 'ko'}><td>{html.escape(l['piece'])}</td><td>{l['regle']}</td>"
        f"<td>{nombre_fr(l['attendu'], 3)}</td><td>{'—' if l['obtenu'] is None else nombre_fr(l['obtenu'], 3)}</td>"
        f"<td>{'—' if l['ecart_pct'] is None else nombre_fr(l['ecart_pct'], 3)} %</td><td>{'✔' if l['ok'] else '✖'}</td></tr>"
        for l in res["lignes"])
    cible.write_text(f"""<!doctype html><html lang=fr><meta charset=utf-8><title>Recette lot 1</title>
<style>body{{font-family:system-ui;margin:24px}}td,th{{padding:4px 10px;border-bottom:1px solid #ddd;text-align:right}}
td:first-child,td:nth-child(2){{text-align:left}}.ko{{background:#fde2e2}}</style>
<h1>Recette lot 1 – métré IFC peinture</h1><p>{datetime.now():%d/%m/%Y %H:%M} – tolérance {nombre_fr(res['tolerance_pct'], 1)} %</p>
<table><tr><th>Pièce</th><th>Règle</th><th>Manuel (m²)</th><th>Calculé (m²)</th><th>Écart</th><th></th></tr>{lignes}</table>
<p>{res['conformes']}/{len(res['lignes'])} conformes – écart max {nombre_fr(res['ecart_max_pct'], 4)} % –
écart global {nombre_fr(res['ecart_global_pct'], 4)} %</p></html>""", encoding="utf-8")
    return cible


if __name__ == "__main__":
    res = executer()
    print(f"{'Pièce':<15}{'Règle':<28}{'Manuel':>10}{'Calculé':>10}{'Écart':>10}")
    for l in res["lignes"]:
        print(f"{l['piece']:<15}{l['regle']:<28}{nombre_fr(l['attendu'], 3):>10}"
              f"{'—' if l['obtenu'] is None else nombre_fr(l['obtenu'], 3):>10}"
              f"{'—' if l['ecart_pct'] is None else nombre_fr(l['ecart_pct'], 3) + ' %':>10} {'OK' if l['ok'] else 'KO'}")
    print(f"\n{res['conformes']}/{len(res['lignes'])} conformes (tolérance {nombre_fr(res['tolerance_pct'], 1)} %) ; "
          f"écart max {nombre_fr(res['ecart_max_pct'], 4)} % ; total manuel {nombre_fr(res['total_attendu'], 3)} m², "
          f"total calculé {nombre_fr(res['total_obtenu'], 3)} m²")
    print("Rapport :", rapport_html(res, RACINE / "benchmark" / "rapports" / "recette_lot1.html"))
    sys.exit(0 if res["conformes"] == len(res["lignes"]) else 1)
