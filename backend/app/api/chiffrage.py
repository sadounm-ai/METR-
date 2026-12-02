"""Chiffrage (EF-53), bibliothèque de prix et comparaison avec le DPGF du client (EF-54)."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import catalogue, projet_ou_404
from app.chiffrage import service as ch
from app.core.db import get_session
from app.models import Prix

router = APIRouter(prefix="/api", tags=["chiffrage"])


class PuSaisi(BaseModel):
    article: str
    ouvrage: str
    pu: float | None = None  # None : revenir au PU de la bibliothèque ou du DPGF


@router.get("/prix")
def bibliotheque(s: Session = Depends(get_session)):
    return [{"id": p.id, "code": p.code, "libelle": p.libelle, "unite": p.unite, "pu": p.pu, "source": p.source}
            for p in s.scalars(select(Prix).order_by(Prix.source, Prix.code))]


@router.get("/projets/{projet_id}/chiffrage")
def chiffrage(projet_id: int, s: Session = Depends(get_session), cat=Depends(catalogue)):
    projet_ou_404(s, projet_id)
    return ch.chiffrer(s, projet_id, cat)


@router.put("/projets/{projet_id}/chiffrage/prix")
def saisir(projet_id: int, p: PuSaisi, s: Session = Depends(get_session)):
    projet_ou_404(s, projet_id)
    try:
        ch.saisir_pu(s, projet_id, p.article, p.ouvrage, p.pu)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    return {"ok": True}


@router.get("/projets/{projet_id}/comparaison")
def comparaison(projet_id: int, s: Session = Depends(get_session), cat=Depends(catalogue)):
    projet_ou_404(s, projet_id)
    return ch.comparer(s, projet_id, cat)
