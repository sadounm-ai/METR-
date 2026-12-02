from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import catalogue, projet_ou_404, reglages
from app.api.schemas import ProjetIn, ProjetMaj, ProjetOut
from app.core.db import get_session
from app.core.journal import journaliser
from app.core.copie import dupliquer_projet
from app.metre.service import calculer_projet
from app.models import Projet

router = APIRouter(prefix="/api/projets", tags=["projets"])


def _verifier_lots(lots: list[str], cat) -> None:
    inconnus = [l for l in lots if l not in cat.lots]
    if inconnus:
        raise HTTPException(422, f"Lot(s) inconnu(s) : {', '.join(inconnus)}. Disponibles : {', '.join(cat.lots)}")


@router.get("", response_model=list[ProjetOut])
def lister(archives: bool = False, s: Session = Depends(get_session)):
    return s.scalars(select(Projet).where(Projet.archive == archives).order_by(Projet.date_creation.desc())).all()


@router.post("", response_model=ProjetOut, status_code=201)
def creer(donnees: ProjetIn, s: Session = Depends(get_session), cat=Depends(catalogue)):
    _verifier_lots(donnees.lots, cat)
    p = Projet(**donnees.model_dump())
    s.add(p)
    s.flush()
    journaliser(s, acteur="utilisateur", action="création du projet", projet_id=p.id, apres=donnees.model_dump())
    s.commit()
    return p


@router.get("/{projet_id}", response_model=ProjetOut)
def lire(projet_id: int, s: Session = Depends(get_session)):
    return projet_ou_404(s, projet_id)


@router.patch("/{projet_id}", response_model=ProjetOut)
def modifier(projet_id: int, maj: ProjetMaj, s: Session = Depends(get_session), cat=Depends(catalogue)):
    p = projet_ou_404(s, projet_id)
    champs = maj.model_dump(exclude_none=True)
    if "lots" in champs:
        _verifier_lots(champs["lots"], cat)
    avant = {k: getattr(p, k) for k in champs}
    for k, v in champs.items():
        setattr(p, k, v)
    journaliser(s, acteur="utilisateur", action="modification du projet", projet_id=p.id, avant=avant, apres=champs)
    s.commit()
    return p


@router.post("/{projet_id}/archiver", response_model=ProjetOut)
def archiver(projet_id: int, archive: bool = True, s: Session = Depends(get_session)):
    p = projet_ou_404(s, projet_id)
    p.archive = archive
    journaliser(s, acteur="utilisateur", action="archivage" if archive else "désarchivage", projet_id=p.id)
    s.commit()
    return p


@router.post("/{projet_id}/dupliquer", response_model=ProjetOut, status_code=201)
def dupliquer(projet_id: int, s: Session = Depends(get_session), cat=Depends(catalogue), cfg=Depends(reglages)):
    """Copie complète : fichiers, détection, corrections manuelles, réponses, quantités forcées, DPGF et
    rattachements. Le métré de la copie est recalculé."""
    source = projet_ou_404(s, projet_id)
    copie = dupliquer_projet(s, source, cfg.data_dir)
    journaliser(s, acteur="utilisateur", action=f"duplication du projet {source.id}", projet_id=copie.id)
    s.commit()
    calculer_projet(s, copie.id, cat)
    return copie
