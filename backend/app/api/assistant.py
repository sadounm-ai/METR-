from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import Integer, cast, func, select
from sqlalchemy.orm import Session

from app.api.deps import catalogue, projet_ou_404, reglages
from app.assistant.llm import ErreurLLM
from app.assistant.service import action_rapide, converser
from app.core.db import get_session
from app.dpgf.service import articles_du_projet
from app.models import AppelLlm, MessageAssistant

router = APIRouter(prefix="/api/projets", tags=["assistant"])


class Demande(BaseModel):
    texte: str = Field(min_length=1, max_length=4000)


class Action(BaseModel):
    action: str


def _msg(m: MessageAssistant) -> dict:
    return {"id": m.id, "date": m.date, "role": m.role, "contenu": m.contenu, "details": m.details or {}}


@router.get("/{projet_id}/assistant/messages")
def messages(projet_id: int, s: Session = Depends(get_session)):
    projet_ou_404(s, projet_id)
    return [_msg(m) for m in s.scalars(select(MessageAssistant).where(MessageAssistant.projet_id == projet_id)
                                       .order_by(MessageAssistant.id))]


@router.post("/{projet_id}/assistant/messages")
def envoyer(projet_id: int, d: Demande, s: Session = Depends(get_session), cat=Depends(catalogue),
            cfg=Depends(reglages)):
    projet_ou_404(s, projet_id)
    if not cfg.llm_enabled:
        raise HTTPException(409, "Assistant IA désactivé (LLM_ENABLED=false) : utilisez les actions rapides")
    try:
        return [_msg(m) for m in converser(s, projet_id, d.texte, cfg, cat)]
    except ErreurLLM as exc:
        raise HTTPException(502, str(exc)) from exc


@router.post("/{projet_id}/assistant/action")
def action(projet_id: int, d: Action, s: Session = Depends(get_session), cat=Depends(catalogue)):
    projet_ou_404(s, projet_id)
    if d.action == "rattacher" and not articles_du_projet(s, projet_id):
        raise HTTPException(409, "Importez d'abord un DPGF (Excel ou CSV)")
    try:
        return {"texte": action_rapide(s, projet_id, d.action, cat)}
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


@router.get("/{projet_id}/assistant/appels")
def appels(projet_id: int, s: Session = Depends(get_session)):
    """Consommation du LLM (CDC §7 : journal des appels avec jetons)."""
    projet_ou_404(s, projet_id)
    tot = s.execute(select(func.count(AppelLlm.id), func.coalesce(func.sum(AppelLlm.jetons_entree), 0),
                           func.coalesce(func.sum(AppelLlm.jetons_sortie), 0),
                           func.coalesce(func.sum(AppelLlm.jetons_cache_lus), 0),
                           func.coalesce(func.sum(cast(AppelLlm.depuis_cache, Integer)), 0))
                    .where(AppelLlm.projet_id == projet_id)).one()
    return {"appels": tot[0], "jetons_entree": tot[1], "jetons_sortie": tot[2], "jetons_cache_lus": tot[3],
            "reponses_depuis_cache": int(tot[4])}
