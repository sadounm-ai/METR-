"""Édition manuelle du plan, annulation, quantités manuelles."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import catalogue, projet_ou_404
from app.core.db import get_session
from app.core.journal import journaliser
from app.edition import service as ed
from app.models import Edition, LigneMetre, Mur, Ouverture, PagePlan, Piece, Regle

router = APIRouter(prefix="/api", tags=["édition"])

Point = tuple[float, float]


class PieceIn(BaseModel):
    contour: list[Point] = Field(min_length=3)
    nom: str = ""
    numero: str = ""
    logement: str = ""
    type: str | None = None
    hsp: float | None = Field(default=None, gt=0)


class PieceMaj(BaseModel):
    contour: list[Point] | None = None
    nom: str | None = None
    numero: str | None = None
    logement: str | None = None
    type: str | None = None
    hsp: float | None = None
    revetement_sol: str | None = None


class OuvertureIn(BaseModel):
    type: str
    position: Point
    largeur: float
    hauteur: float
    allege: float | None = None
    nom: str | None = None


class OuvertureMaj(BaseModel):
    type: str | None = None
    largeur: float | None = None
    hauteur: float | None = None
    allege: float | None = None
    nom: str | None = None


class MurIn(BaseModel):
    axe: list[Point] = Field(min_length=2, max_length=2)
    epaisseur: float
    type: str = "Mur"
    hauteur: float | None = None


class LigneManuelle(BaseModel):
    regle_code: str
    quantite: float = Field(ge=0)
    commentaire: str


def _page(s: Session, page_id: int) -> PagePlan:
    page = s.get(PagePlan, page_id)
    if page is None:
        raise HTTPException(404, "Page introuvable")
    return page


def _objet(s: Session, modele, ident: int):
    obj = s.get(modele, ident)
    if obj is None:
        raise HTTPException(404, "Élément introuvable")
    return obj


def _executer(s: Session, projet_id: int, libelle: str, cat, action):
    t = ed.Transaction(s, projet_id, libelle)
    try:
        resultat = action(t)
        bilan = t.valider(cat)
    except ed.EditionInvalide as exc:
        s.rollback()
        raise HTTPException(422, str(exc)) from exc
    return resultat, bilan


def _piece_out(p: Piece) -> dict:
    return {"id": p.id, "nom": p.nom, "numero": p.numero, "type": p.type, "hsp": p.hsp, "source": p.source,
            "confiance": p.confiance}


@router.post("/pages/{page_id}/pieces", status_code=201)
def creer_piece(page_id: int, d: PieceIn, s: Session = Depends(get_session), cat=Depends(catalogue)):
    page = _page(s, page_id)
    piece, bilan = _executer(s, page.fichier.projet_id, f"création de la pièce « {d.nom or 'Pièce'} »", cat,
                             lambda t: ed.creer_piece(t, page, d.model_dump(), cat.commun))
    return _piece_out(s.get(Piece, piece.id)) | {"bilan": bilan}


@router.patch("/pieces/{piece_id}")
def modifier_piece(piece_id: int, d: PieceMaj, s: Session = Depends(get_session), cat=Depends(catalogue)):
    piece = _objet(s, Piece, piece_id)
    champs = d.model_dump(exclude_none=True)
    quoi = "contour" if "contour" in champs else ", ".join(champs)
    _, bilan = _executer(s, ed.projet_de_page(s, piece.page_id), f"pièce « {piece.nom} » ({quoi})", cat,
                         lambda t: ed.modifier_piece(t, piece, champs, cat.commun))
    return _piece_out(s.get(Piece, piece_id)) | {"bilan": bilan}


@router.delete("/pieces/{piece_id}")
def supprimer_piece(piece_id: int, s: Session = Depends(get_session), cat=Depends(catalogue)):
    piece = _objet(s, Piece, piece_id)
    _, bilan = _executer(s, ed.projet_de_page(s, piece.page_id), f"suppression de la pièce « {piece.nom} »", cat,
                         lambda t: ed.supprimer_piece(t, piece))
    return {"supprime": piece_id, "bilan": bilan}


@router.post("/pages/{page_id}/ouvertures", status_code=201)
def creer_ouverture(page_id: int, d: OuvertureIn, s: Session = Depends(get_session), cat=Depends(catalogue)):
    page = _page(s, page_id)
    ouv, bilan = _executer(s, page.fichier.projet_id, f"pose d'une {d.type}", cat,
                           lambda t: ed.creer_ouverture(t, page, d.model_dump(), cat.commun))
    return {"id": ouv.id, "nom": ouv.nom, "type": ouv.type, "bilan": bilan}


@router.patch("/ouvertures/{ouv_id}")
def modifier_ouverture(ouv_id: int, d: OuvertureMaj, s: Session = Depends(get_session), cat=Depends(catalogue)):
    ouv = _objet(s, Ouverture, ouv_id)
    champs = d.model_dump(exclude_none=True)
    _, bilan = _executer(s, ed.projet_de_page(s, ouv.page_id), f"baie « {ouv.nom} » ({', '.join(champs)})", cat,
                         lambda t: ed.modifier_ouverture(t, ouv, champs))
    return {"id": ouv_id, "bilan": bilan}


@router.delete("/ouvertures/{ouv_id}")
def supprimer_ouverture(ouv_id: int, s: Session = Depends(get_session), cat=Depends(catalogue)):
    ouv = _objet(s, Ouverture, ouv_id)
    _, bilan = _executer(s, ed.projet_de_page(s, ouv.page_id), f"suppression de la baie « {ouv.nom} »", cat,
                         lambda t: t.supprimer(ouv))
    return {"supprime": ouv_id, "bilan": bilan}


@router.post("/pages/{page_id}/murs", status_code=201)
def creer_mur(page_id: int, d: MurIn, s: Session = Depends(get_session), cat=Depends(catalogue)):
    page = _page(s, page_id)
    mur, bilan = _executer(s, page.fichier.projet_id, "création d'un mur", cat,
                           lambda t: ed.creer_mur(t, page, d.model_dump()))
    return {"id": mur.id, "longueur": mur.longueur, "epaisseur": mur.epaisseur, "bilan": bilan}


@router.delete("/murs/{mur_id}")
def supprimer_mur(mur_id: int, s: Session = Depends(get_session), cat=Depends(catalogue)):
    mur = _objet(s, Mur, mur_id)
    _, bilan = _executer(s, ed.projet_de_page(s, mur.page_id), "suppression d'un mur", cat,
                         lambda t: t.supprimer(mur))
    return {"supprime": mur_id, "bilan": bilan}


@router.post("/projets/{projet_id}/annuler")
def annuler(projet_id: int, s: Session = Depends(get_session), cat=Depends(catalogue)):
    projet_ou_404(s, projet_id)
    try:
        return ed.annuler(s, projet_id, cat)
    except ed.RienAFaire as exc:
        raise HTTPException(409, str(exc)) from exc


@router.post("/projets/{projet_id}/retablir")
def retablir(projet_id: int, s: Session = Depends(get_session), cat=Depends(catalogue)):
    projet_ou_404(s, projet_id)
    try:
        return ed.retablir(s, projet_id, cat)
    except ed.RienAFaire as exc:
        raise HTTPException(409, str(exc)) from exc


@router.get("/projets/{projet_id}/historique")
def historique(projet_id: int, s: Session = Depends(get_session)):
    projet_ou_404(s, projet_id)
    eds = s.scalars(select(Edition).where(Edition.projet_id == projet_id).order_by(Edition.id)).all()
    return {"annulables": [e.libelle for e in eds if not e.annulee][::-1],
            "retablissables": [e.libelle for e in eds if e.annulee]}


@router.post("/projets/{projet_id}/lignes", status_code=201)
def ligne_manuelle(projet_id: int, d: LigneManuelle, s: Session = Depends(get_session), cat=Depends(catalogue)):
    """Quantité sans géométrie (EF-33) : obligatoirement forcée et commentée (règle de traçabilité §6)."""
    projet_ou_404(s, projet_id)
    if not d.commentaire.strip():
        raise HTTPException(422, "Une quantité sans géométrie exige un commentaire")
    try:
        regle_def = cat.regle(d.regle_code)
    except KeyError as exc:
        raise HTTPException(422, f"Règle inconnue : {d.regle_code}") from exc
    regle = s.scalar(select(Regle).where(Regle.code == d.regle_code))
    l = LigneMetre(projet_id=projet_id, regle_id=regle.id, lot=regle_def.lot, ouvrage=regle_def.ouvrage,
                   unite=regle_def.unite, quantite=d.quantite, quantite_calculee=None, forcee=True,
                   commentaire=d.commentaire.strip(), formule_detail="Quantité saisie sans géométrie",
                   confiance="orange", article_dpgf_defaut=regle_def.article_dpgf_defaut)
    s.add(l)
    s.flush()
    journaliser(s, acteur="utilisateur", action=f"quantité manuelle ligne {l.id}", projet_id=projet_id,
                apres=d.model_dump())
    s.commit()
    return {"id": l.id}


@router.delete("/lignes/{ligne_id}")
def supprimer_ligne(ligne_id: int, s: Session = Depends(get_session)):
    l = s.get(LigneMetre, ligne_id)
    if l is None:
        raise HTTPException(404, "Ligne introuvable")
    if l.piece_id is not None:
        raise HTTPException(409, "Ligne issue d'une géométrie : modifiez la pièce ou forcez la quantité")
    journaliser(s, acteur="utilisateur", action=f"suppression de la ligne {l.id}", projet_id=l.projet_id,
                avant={"ouvrage": l.ouvrage, "quantite": l.quantite, "commentaire": l.commentaire})
    s.delete(l)
    s.commit()
    return {"supprime": ligne_id}
