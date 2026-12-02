from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from shapely import wkt
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import catalogue, projet_ou_404
from app.api.schemas import LigneForcage, LigneOut
from app.core.db import get_session
from app.core.journal import journaliser
from app.metre.service import calculer_projet
from app.models import ElementIfc, Fichier, LigneMetre, Mur, Ouverture, PagePlan, Piece, PieceOuverture, Regle

router = APIRouter(prefix="/api", tags=["métré"])


@router.post("/projets/{projet_id}/metre/calculer")
def calculer(projet_id: int, lot: list[str] | None = Query(None), s: Session = Depends(get_session), cat=Depends(catalogue)):
    projet_ou_404(s, projet_id)
    try:
        return calculer_projet(s, projet_id, cat, lot)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


def _ligne_out(l: LigneMetre, regle: Regle, piece: Piece | None, page: PagePlan | None, fichier: Fichier | None,
               valides: dict | None = None):
    source = ""
    if fichier is not None and page is not None:
        source = f"{fichier.nom} – {page.libelle}"
    return LigneOut(
        id=l.id, lot=l.lot, ouvrage=l.ouvrage, unite=l.unite, quantite=l.quantite,
        quantite_calculee=l.quantite_calculee, formule_detail=l.formule_detail, forcee=l.forcee,
        commentaire=l.commentaire, confiance=l.confiance, article_dpgf_defaut=l.article_dpgf_defaut,
        article_dpgf=(valides or {}).get(regle.code).code if (valides or {}).get(regle.code) else "",
        regle_code=regle.code, piece_id=l.piece_id, piece_nom=piece.nom if piece else "",
        piece_numero=piece.numero if piece else "", logement=piece.logement if piece else "",
        niveau=(fichier.niveau or page.libelle) if fichier and page else "", ouverture_id=l.ouverture_id,
        page_id=l.page_id, source=source, mur_id=l.mur_id)


@router.get("/projets/{projet_id}/metre", response_model=list[LigneOut])
def lignes(projet_id: int, s: Session = Depends(get_session)):
    projet_ou_404(s, projet_id)
    rows = s.execute(
        select(LigneMetre, Regle, Piece, PagePlan, Fichier)
        .join(Regle, Regle.id == LigneMetre.regle_id)
        .outerjoin(Piece, Piece.id == LigneMetre.piece_id)
        .outerjoin(PagePlan, PagePlan.id == LigneMetre.page_id)
        .outerjoin(Fichier, Fichier.id == PagePlan.fichier_id)
        .where(LigneMetre.projet_id == projet_id)
        .order_by(LigneMetre.lot, Regle.id, PagePlan.id, Piece.numero, LigneMetre.id)).all()
    from app.dpgf.service import articles_valides
    valides = articles_valides(s, projet_id)
    return [_ligne_out(*r, valides=valides) for r in rows]


@router.patch("/lignes/{ligne_id}", response_model=LigneOut)
def forcer(ligne_id: int, f: LigneForcage, s: Session = Depends(get_session)):
    l = s.get(LigneMetre, ligne_id)
    if l is None:
        raise HTTPException(404, "Ligne introuvable")
    avant = {"quantite": l.quantite, "forcee": l.forcee, "commentaire": l.commentaire}
    if f.quantite is None:
        l.quantite, l.forcee, l.commentaire = l.quantite_calculee or 0.0, False, f.commentaire
    else:
        if not f.commentaire.strip():
            raise HTTPException(422, "Une quantité forcée exige un commentaire")
        if f.quantite < 0:
            raise HTTPException(422, "Quantité négative interdite")
        l.quantite, l.forcee, l.commentaire = f.quantite, True, f.commentaire.strip()
    journaliser(s, acteur="utilisateur", action=f"forçage de la ligne {l.id}" if l.forcee else
                f"retour au calcul de la ligne {l.id}", projet_id=l.projet_id, avant=avant,
                apres={"quantite": l.quantite, "forcee": l.forcee, "commentaire": l.commentaire})
    s.commit()
    page = s.get(PagePlan, l.page_id) if l.page_id else None
    return _ligne_out(l, s.get(Regle, l.regle_id), s.get(Piece, l.piece_id) if l.piece_id else None, page,
                      page.fichier if page else None)


def _coords(texte: str) -> list[list[float]]:
    if not texte:
        return []
    g = wkt.loads(texte)
    if g.geom_type == "Polygon":
        return [[round(x, 4), round(y, 4)] for x, y in g.exterior.coords]
    return [[round(x, 4), round(y, 4)] for x, y in g.coords]


@router.get("/pages/{page_id}/geometries")
def geometries(page_id: int, s: Session = Depends(get_session), cat=Depends(catalogue)):
    sols = cat.commun.revetements_sol
    page = s.get(PagePlan, page_id)
    if page is None:
        raise HTTPException(404, "Page introuvable")
    pieces = s.scalars(select(Piece).where(Piece.page_id == page_id)).all()
    liens = s.execute(select(PieceOuverture).where(PieceOuverture.piece_id.in_([p.id for p in pieces]))).scalars()
    ouv_par_piece: dict[int, list[int]] = {}
    for l in liens:
        ouv_par_piece.setdefault(l.piece_id, []).append(l.ouverture_id)
    out_pieces = []
    for p in pieces:
        g = wkt.loads(p.geometrie)
        out_pieces.append({
            "id": p.id, "nom": p.nom, "numero": p.numero, "logement": p.logement, "type": p.type, "hsp": p.hsp,
            "source": p.source,
            "confiance": p.confiance, "surface": g.area, "perimetre": g.length, "contour": _coords(p.geometrie),
            "centre": [g.representative_point().x, g.representative_point().y],
            "alertes": (p.attributs or {}).get("alertes", {}), "hsp_source": (p.attributs or {}).get("hsp_source", ""),
            "ouvertures": ouv_par_piece.get(p.id, []),
            "revetement_sol": (p.attributs or {}).get("revetement_sol")
            or sols.par_defaut.get(p.type or cat.commun.type_piece_par_defaut, ""),
            "revetement_propose": not (p.attributs or {}).get("revetement_sol")})
    return {
        "revetements_sol": sols.revetements,
        "page": {"id": page.id, "libelle": page.libelle, "type": page.fichier.type, "echelle": page.echelle,
                 "matrice": page.matrice_transformation, "statut": page.statut_detection, "infos": page.infos or {}},
        "pieces": out_pieces,
        "murs": [{"id": m.id, "type": m.type, "epaisseur": m.epaisseur, "longueur": m.longueur,
                  "source": (m.attributs or {}).get("source", "auto"),
                  "contour": _coords(m.emprise), "axe": _coords(m.geometrie_axe)}
                 for m in s.scalars(select(Mur).where(Mur.page_id == page_id))],
        "ouvertures": [{"id": o.id, "type": o.type, "nom": o.nom, "largeur": o.largeur, "hauteur": o.hauteur,
                        "allege": o.allege, "confiance": o.confiance, "contour": _coords(o.geometrie),
                        "indice": (o.attributs or {}).get("indice", ""),
                        "source": (o.attributs or {}).get("source", "auto"),
                        "hauteur_source": (o.attributs or {}).get("hauteur_source", "")}
                       for o in s.scalars(select(Ouverture).where(Ouverture.page_id == page_id))],
        "elements": [{"id": e.id, "classe": e.classe, "nom": e.nom, "type": e.type, "qto": e.qto}
                     for e in s.scalars(select(ElementIfc).where(ElementIfc.page_id == page_id))],
    }
