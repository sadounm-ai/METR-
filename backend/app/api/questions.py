from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import catalogue, projet_ou_404
from app.api.schemas import QuestionOut, Reponse
from app.core.db import get_session
from app.metre.questions import ReponseInvalide, repondre
from app.metre.service import calculer_projet
from app.models import QuestionAssistant

router = APIRouter(prefix="/api", tags=["questions"])


@router.get("/projets/{projet_id}/questions", response_model=list[QuestionOut])
def lister(projet_id: int, statut: str | None = None, s: Session = Depends(get_session)):
    projet_ou_404(s, projet_id)
    q = select(QuestionAssistant).where(QuestionAssistant.projet_id == projet_id)
    if statut:
        q = q.where(QuestionAssistant.statut == statut)
    return s.scalars(q.order_by(QuestionAssistant.statut, QuestionAssistant.id)).all()


@router.post("/questions/{question_id}/repondre", response_model=QuestionOut)
def repondre_question(question_id: int, r: Reponse, s: Session = Depends(get_session), cat=Depends(catalogue)):
    q = s.get(QuestionAssistant, question_id)
    if q is None:
        raise HTTPException(404, "Question introuvable")
    try:
        repondre(s, q, r.valeur, commun=cat.commun)
    except ReponseInvalide as exc:
        raise HTTPException(422, str(exc)) from exc
    s.commit()
    if r.relancer_calcul:
        calculer_projet(s, q.projet_id, cat)
    return q
