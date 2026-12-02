"""DPGF importé et rattachement des ouvrages métrés à ses articles (EF-50, EF-51)."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import catalogue, projet_ou_404
from app.core.db import get_session
from app.dpgf import service as dp
from app.models import ArticleDpgf, Fichier, LigneMetre, RattachementRegle, Regle

router = APIRouter(prefix="/api/projets", tags=["DPGF"])


class Decision(BaseModel):
    article_id: int | None = None


class ValiderTout(BaseModel):
    score_min: float = 0.8


def _article(a: ArticleDpgf | None) -> dict | None:
    if a is None:
        return None
    return {"id": a.id, "code": a.code, "libelle": a.libelle, "unite": a.unite, "quantite_client": a.quantite_client,
            "pu": a.pu, "chapitre": a.chapitre, "lot": a.lot}


@router.get("/{projet_id}/dpgf/articles")
def articles(projet_id: int, s: Session = Depends(get_session)):
    projet_ou_404(s, projet_id)
    rows = s.execute(select(ArticleDpgf, Fichier.nom).join(Fichier).where(Fichier.projet_id == projet_id,
                                                                          Fichier.type == "dpgf")
                     .order_by(ArticleDpgf.fichier_id, ArticleDpgf.ordre)).all()
    return [_article(a) | {"fichier": nom} for a, nom in rows]


@router.post("/{projet_id}/rattachements/proposer")
def proposer(projet_id: int, s: Session = Depends(get_session), cat=Depends(catalogue)):
    projet_ou_404(s, projet_id)
    if not dp.articles_du_projet(s, projet_id):
        raise HTTPException(409, "Aucun DPGF importé dans ce projet")
    return dp.proposer_rattachements(s, projet_id, cat, acteur="utilisateur")


@router.get("/{projet_id}/rattachements")
def lister(projet_id: int, s: Session = Depends(get_session), cat=Depends(catalogue)):
    projet = projet_ou_404(s, projet_id)
    decisions = {r.regle_code: r for r in s.scalars(select(RattachementRegle)
                                                     .where(RattachementRegle.projet_id == projet_id))}
    quantites = dict(s.execute(select(Regle.code, func.sum(LigneMetre.quantite)).join(Regle, Regle.id == LigneMetre.regle_id)
                               .where(LigneMetre.projet_id == projet_id).group_by(Regle.code)).all())
    out = []
    for regle in dp.regles_du_projet(projet, cat):
        r = decisions.get(regle.code)
        out.append({
            "regle_code": regle.code, "lot": regle.lot, "ouvrage": regle.ouvrage, "unite": regle.unite,
            "article_defaut": regle.article_dpgf_defaut, "quantite_metree": quantites.get(regle.code),
            "statut": r.statut if r else None, "score": r.score if r else None,
            "justification": r.justification if r else "", "acteur": r.acteur if r else None,
            "article": _article(s.get(ArticleDpgf, r.article_id)) if r and r.article_id else None,
            "alternatives": [_article(s.get(ArticleDpgf, i)) for i in (r.alternatives or [])] if r else [],
        })
    return out


def _decider(s, projet_id, regle_code, statut, article_id):
    try:
        r = dp.decider(s, projet_id, regle_code, statut, article_id)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    return {"regle_code": r.regle_code, "statut": r.statut, "article_id": r.article_id}


@router.post("/{projet_id}/rattachements/{regle_code}/valider")
def valider(projet_id: int, regle_code: str, d: Decision, s: Session = Depends(get_session)):
    projet_ou_404(s, projet_id)
    return _decider(s, projet_id, regle_code, dp.VALIDE, d.article_id)


@router.post("/{projet_id}/rattachements/{regle_code}/rejeter")
def rejeter(projet_id: int, regle_code: str, s: Session = Depends(get_session)):
    projet_ou_404(s, projet_id)
    return _decider(s, projet_id, regle_code, dp.REJETE, None)


@router.post("/{projet_id}/rattachements/valider-tout")
def valider_tout(projet_id: int, d: ValiderTout, s: Session = Depends(get_session)):
    projet_ou_404(s, projet_id)
    valides = []
    for r in list(s.scalars(select(RattachementRegle).where(RattachementRegle.projet_id == projet_id,
                                                            RattachementRegle.statut == dp.PROPOSE))):
        if r.article_id is not None and r.score >= d.score_min:
            dp.decider(s, projet_id, r.regle_code, dp.VALIDE)
            valides.append(r.regle_code)
    return {"valides": valides}
