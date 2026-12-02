from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import catalogue, projet_ou_404, reglages
from app.api.schemas import JournalOut
from app.core.db import get_session
from app.models import Journal

router = APIRouter(prefix="/api", tags=["divers"])


@router.get("/sante")
def sante():
    return {"statut": "ok", "application": "MétréLocal"}


@router.get("/config")
def config(cfg=Depends(reglages)):
    """Configuration visible par l'interface (jamais la clé API)."""
    modele = (cfg.ollama_model if cfg.llm_provider == "ollama" else cfg.llm_model) if cfg.llm_enabled else None
    return {"llm_enabled": cfg.llm_enabled, "llm_provider": cfg.llm_provider if cfg.llm_enabled else None,
            "llm_model": modele,
            "cle_api_presente": bool(cfg.anthropic_api_key)}


@router.get("/regles")
def regles(cat=Depends(catalogue)):
    return {"commun": cat.commun.model_dump(),
            "lots": {k: v.model_dump() for k, v in cat.lots.items()}}


@router.get("/projets/{projet_id}/journal", response_model=list[JournalOut])
def journal(projet_id: int, s: Session = Depends(get_session)):
    projet_ou_404(s, projet_id)
    return s.scalars(select(Journal).where(Journal.projet_id == projet_id).order_by(Journal.id.desc())).all()
