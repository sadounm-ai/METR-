from __future__ import annotations

import hashlib
from pathlib import Path
import re

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.api.deps import catalogue, projet_ou_404, reglages
from app.api.schemas import FichierMaj, FichierOut, PageOut, RefusImport, ResultatImport
from app.core.db import get_session
from app.core.journal import journaliser
from app.importers.pdf.lecteur import rendre_page
from app.importers.registry import FormatNonPrisEnCharge, identifier_type
from app.importers.traitement import traiter_fichier
from app.models import Fichier, PagePlan

router = APIRouter(prefix="/api", tags=["fichiers"])


def _nom_sur(nom: str) -> str:
    return re.sub(r"[^A-Za-z0-9._-]+", "_", nom)[-120:] or "fichier"


@router.get("/projets/{projet_id}/fichiers", response_model=list[FichierOut])
def lister(projet_id: int, s: Session = Depends(get_session)):
    projet_ou_404(s, projet_id)
    return s.scalars(select(Fichier).options(selectinload(Fichier.pages)).where(Fichier.projet_id == projet_id)
                     .order_by(Fichier.niveau, Fichier.nom)).all()


@router.post("/projets/{projet_id}/fichiers", response_model=ResultatImport)
async def importer(projet_id: int, fichiers: list[UploadFile] = File(...), niveau: str = Form(""),
                   type: str | None = Form(None), s: Session = Depends(get_session), cat=Depends(catalogue),
                   cfg=Depends(reglages)):
    projet_ou_404(s, projet_id)
    dossier = cfg.data_dir / "projets" / str(projet_id) / "fichiers"
    dossier.mkdir(parents=True, exist_ok=True)
    importes, refuses = [], []
    for up in fichiers:
        nom = up.filename or "fichier"
        try:
            type_fichier = identifier_type(nom, type or None)
        except FormatNonPrisEnCharge as exc:
            refuses.append(RefusImport(nom=nom, message=str(exc)))
            journaliser(s, acteur="systeme", action=f"import refusé « {nom} »", projet_id=projet_id,
                        apres={"message": str(exc)})
            continue
        contenu = await up.read()
        empreinte = hashlib.sha256(contenu).hexdigest()
        cible = dossier / f"{empreinte[:12]}_{_nom_sur(nom)}"
        cible.write_bytes(contenu)
        f = Fichier(projet_id=projet_id, type=type_fichier, nom=nom, chemin=str(cible), niveau=niveau,
                    hash=empreinte, taille=len(contenu))
        s.add(f)
        s.flush()
        traiter_fichier(s, f, cat)
        importes.append(f.id)
    s.commit()
    if not importes and refuses:
        raise HTTPException(415, detail={"refuses": [r.model_dump() for r in refuses]})
    out = s.scalars(select(Fichier).options(selectinload(Fichier.pages)).where(Fichier.id.in_(importes))).all()
    return ResultatImport(importes=[FichierOut.model_validate(f) for f in out], refuses=refuses)


@router.patch("/fichiers/{fichier_id}", response_model=FichierOut)
def modifier(fichier_id: int, maj: FichierMaj, s: Session = Depends(get_session)):
    f = s.get(Fichier, fichier_id)
    if f is None:
        raise HTTPException(404, "Fichier introuvable")
    if maj.niveau is not None:
        journaliser(s, acteur="utilisateur", action=f"classement du fichier « {f.nom} »", projet_id=f.projet_id,
                    avant={"niveau": f.niveau}, apres={"niveau": maj.niveau})
        f.niveau = maj.niveau
    s.commit()
    s.refresh(f)
    return f


@router.get("/fichiers/{fichier_id}/pages", response_model=list[PageOut])
def pages(fichier_id: int, s: Session = Depends(get_session)):
    return s.scalars(select(PagePlan).where(PagePlan.fichier_id == fichier_id).order_by(PagePlan.num_page)).all()


@router.get("/pages/{page_id}/image")
def image_page(page_id: int, zoom: float = 1.5, s: Session = Depends(get_session), cfg=Depends(reglages)):
    page = s.get(PagePlan, page_id)
    if page is None:
        raise HTTPException(404, "Page introuvable")
    f = page.fichier
    if f.type not in {"pdf", "cctp"}:
        raise HTTPException(400, "Rendu image disponible pour les PDF uniquement (IFC : voir /geometries)")
    png = rendre_page(Path(f.chemin), page.num_page, zoom, cfg.data_dir / "cache" / f.hash[:12])
    return FileResponse(png, media_type="image/png")



