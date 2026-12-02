"""Exports du métré : Excel avec formules, plan de repérage PDF, CSV, JSON."""
from __future__ import annotations

import csv
import io
import json
import re
from datetime import datetime

from fastapi import APIRouter, Depends
from fastapi.responses import FileResponse, Response
from sqlalchemy.orm import Session

from app.api.deps import catalogue, projet_ou_404, reglages
from app.core.db import get_session
from app.core.format_fr import nombre_fr, unite_affichee
from app.core.journal import journaliser
from app.exports.donnees import rassembler
from app.exports.excel import exporter_excel

router = APIRouter(prefix="/api/projets", tags=["exports"])
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def _nom(projet, extension: str) -> str:
    base = re.sub(r"[^A-Za-z0-9_-]+", "_", projet.nom).strip("_")[:60] or "projet"
    return f"MetreLocal_{base}_{datetime.now():%Y%m%d_%H%M}.{extension}"


@router.get("/{projet_id}/export/excel")
def excel(projet_id: int, s: Session = Depends(get_session), cat=Depends(catalogue), cfg=Depends(reglages)):
    projet = projet_ou_404(s, projet_id)
    nom = _nom(projet, "xlsx")
    d = rassembler(s, projet_id, cat)
    from app.chiffrage.service import pu_par_article
    d.prix = pu_par_article(s, projet_id, cat)
    chemin = exporter_excel(d, cfg.data_dir / "exports" / str(projet_id) / nom)
    journaliser(s, acteur="utilisateur", action="export Excel", projet_id=projet_id, apres={"fichier": nom})
    s.commit()
    return FileResponse(chemin, media_type=XLSX, filename=nom)


@router.get("/{projet_id}/export/reperage")
def reperage(projet_id: int, s: Session = Depends(get_session), cat=Depends(catalogue), cfg=Depends(reglages)):
    from app.exports.reperage import exporter_reperage
    projet = projet_ou_404(s, projet_id)
    nom = _nom(projet, "pdf")
    chemin = exporter_reperage(s, rassembler(s, projet_id, cat), cfg.data_dir / "exports" / str(projet_id) / nom)
    journaliser(s, acteur="utilisateur", action="export du plan de repérage", projet_id=projet_id,
                apres={"fichier": nom})
    s.commit()
    return FileResponse(chemin, media_type="application/pdf", filename=nom)


def _lignes_plates(d) -> list[dict]:
    out = []
    for g in d.groupes:
        for l in g.lignes:
            out.append({"id": l.id, "niveau": g.niveau, "logement": g.logement, "piece": f"{g.numero} {g.nom}".strip(),
                        "lot": l.lot, "article": l.article, "ouvrage": l.ouvrage, "unite": unite_affichee(l.unite),
                        "quantite": l.quantite, "quantite_calculee": l.quantite_calculee, "forcee": l.forcee,
                        "commentaire": l.commentaire, "confiance": l.confiance, "regle": l.regle_code,
                        "source": g.source, "detail": l.formule_detail})
    return out


@router.get("/{projet_id}/export/csv")
def export_csv(projet_id: int, s: Session = Depends(get_session), cat=Depends(catalogue)):
    """CSV pour Excel français : séparateur « ; », virgule décimale, UTF-8 avec BOM."""
    projet = projet_ou_404(s, projet_id)
    lignes = _lignes_plates(rassembler(s, projet_id, cat))
    tampon = io.StringIO()
    colonnes = ["id", "niveau", "logement", "piece", "lot", "article", "ouvrage", "unite", "quantite",
                "quantite_calculee", "forcee", "commentaire", "confiance", "regle", "source", "detail"]
    w = csv.DictWriter(tampon, fieldnames=colonnes, delimiter=";")
    w.writeheader()
    for l in lignes:
        w.writerow(l | {"quantite": nombre_fr(l["quantite"], 3).replace(" ", ""),
                        "quantite_calculee": "" if l["quantite_calculee"] is None
                        else nombre_fr(l["quantite_calculee"], 3).replace(" ", ""),
                        "forcee": "oui" if l["forcee"] else "non"})
    return Response("﻿" + tampon.getvalue(), media_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition": f'attachment; filename="{_nom(projet, "csv")}"'})


@router.get("/{projet_id}/export/json")
def export_json(projet_id: int, s: Session = Depends(get_session), cat=Depends(catalogue)):
    projet = projet_ou_404(s, projet_id)
    d = rassembler(s, projet_id, cat)
    corps = {"projet": {"id": projet.id, "nom": projet.nom, "adresse": projet.adresse, "phase": projet.phase,
                        "lots": projet.lots}, "date": d.date.isoformat(), "lignes": _lignes_plates(d)}
    return Response(json.dumps(corps, ensure_ascii=False, indent=2), media_type="application/json",
                    headers={"Content-Disposition": f'attachment; filename="{_nom(projet, "json")}"'})
