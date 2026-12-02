from __future__ import annotations

from fastapi import HTTPException, Request
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.models import Projet
from app.rules_engine.schemas import Catalogue


def catalogue(request: Request) -> Catalogue:
    return request.app.state.catalogue


def reglages(request: Request) -> Settings:
    return request.app.state.settings


def projet_ou_404(s: Session, projet_id: int) -> Projet:
    p = s.get(Projet, projet_id)
    if p is None:
        raise HTTPException(404, "Projet introuvable")
    return p
