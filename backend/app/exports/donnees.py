"""Rassemble le métré d'un projet, organisé par pièce, avec tout ce qu'il faut pour le justifier."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime

from shapely import wkt
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Fichier, LigneMetre, Ouverture, PagePlan, Piece, PieceOuverture, Projet, Regle
from app.rules_engine.schemas import Catalogue, DeductionDef, RegleDef


@dataclass
class OuvertureExport:
    id: int
    nom: str
    type: str
    largeur: float | None
    hauteur: float | None
    allege: float | None


@dataclass
class LigneExport:
    id: int
    regle_code: str
    regle: RegleDef | None
    lot: str
    ouvrage: str
    unite: str
    article: str
    quantite: float
    quantite_calculee: float | None
    forcee: bool
    commentaire: str
    confiance: str
    formule_detail: str
    ouverture: OuvertureExport | None = None
    deductions: list[tuple[DeductionDef, OuvertureExport]] = field(default_factory=list)


@dataclass
class GroupePiece:
    piece_id: int | None
    page_id: int | None
    niveau: str
    logement: str
    numero: str
    nom: str
    type: str | None
    surface: float | None
    perimetre: float | None
    hsp: float | None
    source: str
    geometrie: str = ""
    lignes: list[LigneExport] = field(default_factory=list)


@dataclass
class DonneesMetre:
    projet: Projet
    date: datetime
    groupes: list[GroupePiece]
    catalogue: Catalogue
    quantites_client: dict[tuple[str, str], float | None] = field(default_factory=dict)

    @property
    def lignes(self) -> list[LigneExport]:
        return [l for g in self.groupes for l in g.lignes]


def _ouv(o: Ouverture) -> OuvertureExport:
    return OuvertureExport(o.id, o.nom, o.type, o.largeur, o.hauteur, o.allege)


def rassembler(s: Session, projet_id: int, catalogue: Catalogue) -> DonneesMetre:
    projet = s.get(Projet, projet_id)
    rows = s.execute(
        select(LigneMetre, Regle, Piece, PagePlan, Fichier)
        .join(Regle, Regle.id == LigneMetre.regle_id)
        .outerjoin(Piece, Piece.id == LigneMetre.piece_id)
        .outerjoin(PagePlan, PagePlan.id == LigneMetre.page_id)
        .outerjoin(Fichier, Fichier.id == PagePlan.fichier_id)
        .where(LigneMetre.projet_id == projet_id)
        .order_by(Fichier.niveau, PagePlan.id, Piece.logement, Piece.numero, Piece.nom, Piece.id, Regle.id,
                  LigneMetre.id)).all()
    ouvertures: dict[int, list[Ouverture]] = {}
    ids_pieces = {p.id for _, _, p, _, _ in rows if p is not None}
    for pid, o in s.execute(select(PieceOuverture.piece_id, Ouverture)
                            .join(Ouverture, Ouverture.id == PieceOuverture.ouverture_id)
                            .where(PieceOuverture.piece_id.in_(ids_pieces))).all():
        ouvertures.setdefault(pid, []).append(o)
    from app.dpgf.service import articles_valides  # import local : évite un cycle
    valides = articles_valides(s, projet_id)
    groupes: dict[object, GroupePiece] = {}
    for l, regle, piece, page, fichier in rows:
        try:
            rdef = catalogue.regle(regle.code)
        except KeyError:
            rdef = None  # règle retirée des YAML : la valeur reste, sans formule
        cle = piece.id if piece is not None else "manuel"
        if cle not in groupes:
            if piece is None:
                groupes[cle] = GroupePiece(None, None, "", "", "", "Quantités sans géométrie (saisies à la main)",
                                           None, None, None, None, "saisie")
            else:
                g = wkt.loads(piece.geometrie)
                niveau = (fichier.niveau or page.libelle) if fichier else ""
                source = f"{fichier.nom} – {page.libelle}" if fichier and page else ""
                groupes[cle] = GroupePiece(piece.id, piece.page_id, niveau, piece.logement, piece.numero, piece.nom,
                                           piece.type, g.area, g.length, piece.hsp, source, piece.geometrie)
        ouvs = sorted(ouvertures.get(piece.id, []), key=lambda o: o.nom) if piece is not None else []
        article, ouvrage = l.article_dpgf_defaut, l.ouvrage
        if regle.code in valides:  # rattachement validé : code et libellé du DPGF du client
            article, ouvrage = valides[regle.code].code, valides[regle.code].libelle
        ligne = LigneExport(l.id, regle.code, rdef, l.lot, ouvrage, l.unite, article, l.quantite,
                            l.quantite_calculee, l.forcee, l.commentaire, l.confiance, l.formule_detail)
        if l.ouverture_id:
            o = next((x for x in ouvs if x.id == l.ouverture_id), None) or s.get(Ouverture, l.ouverture_id)
            ligne.ouverture = _ouv(o) if o is not None else None
        elif rdef is not None and piece is not None:
            ligne.deductions = [(d, _ouv(o)) for d in rdef.deductions for o in ouvs if o.type in d.types]
        groupes[cle].lignes.append(ligne)
    ordonnes = [g for k, g in groupes.items() if k != "manuel"] + ([groupes["manuel"]] if "manuel" in groupes else [])
    clients = {(a.code, a.libelle): a.quantite_client for a in valides.values()}
    return DonneesMetre(projet, datetime.now(), ordonnes, catalogue, clients)
