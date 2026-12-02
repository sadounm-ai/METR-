"""Calcul du métré d'un projet : lit les pièces en base, applique les règles YAML, conserve les quantités forcées."""
from __future__ import annotations

from datetime import datetime

from shapely import wkt
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.journal import journaliser
from app.metre.moteur import DonneeManquante, OuvertureCalc, PieceCalc, calculer
from app.models import Fichier, LigneMetre, Ouverture, PagePlan, Piece, PieceOuverture, Projet, Regle
from app.rules_engine.schemas import Catalogue

ORDRE_CONFIANCE = ("vert", "orange", "rouge")


def synchroniser_regles(s: Session, catalogue: Catalogue) -> dict[str, Regle]:
    """Recopie les règles YAML dans la table `regle` (le YAML reste la référence)."""
    existantes = {r.code: r for r in s.scalars(select(Regle))}
    for lot in catalogue.lots.values():
        for d in lot.regles:
            r = existantes.get(d.code) or Regle(code=d.code)
            r.lot, r.ouvrage, r.unite, r.formule = lot.lot, d.ouvrage, d.unite, d.formule
            r.deductions_json = [x.model_dump() for x in d.deductions]
            r.definition = d.model_dump()
            s.add(r)
            existantes[d.code] = r
    s.flush()
    return existantes


def pieces_du_projet(s: Session, projet_id: int) -> list[Piece]:
    return list(s.scalars(select(Piece).join(PagePlan).join(Fichier)
                          .where(Fichier.projet_id == projet_id).order_by(Piece.page_id, Piece.numero, Piece.id)))


def _pire(*niveaux: str) -> str:
    return max(niveaux, key=ORDRE_CONFIANCE.index)


def calculer_projet(s: Session, projet_id: int, catalogue: Catalogue, lots: list[str] | None = None,
                    acteur: str = "utilisateur") -> dict:
    projet = s.get(Projet, projet_id)
    if projet is None:
        raise KeyError(projet_id)
    lots = lots or projet.lots or list(catalogue.lots)
    inconnus = [l for l in lots if l not in catalogue.lots]
    if inconnus:
        raise ValueError(f"Lot(s) sans fichier de règles : {', '.join(inconnus)}")
    regles_db = synchroniser_regles(s, catalogue)
    regles = [r for l in lots for r in catalogue.lots[l].regles]
    codes = {r.code for r in regles}
    ids_regles = {regles_db[c].id for c in codes}

    anciennes = list(s.scalars(select(LigneMetre).where(LigneMetre.projet_id == projet_id,
                                                        LigneMetre.regle_id.in_(ids_regles))))
    forcees = {(l.regle_id, l.piece_id, l.ouverture_id): l for l in anciennes if l.forcee}
    total_avant = len(anciennes)
    for l in anciennes:
        if not l.forcee:
            s.delete(l)
    s.flush()

    pieces = pieces_du_projet(s, projet_id)
    liens = s.execute(select(PieceOuverture.piece_id, Ouverture)
                      .join(Ouverture, Ouverture.id == PieceOuverture.ouverture_id)
                      .where(PieceOuverture.piece_id.in_([p.id for p in pieces]))).all()
    ouv_par_piece: dict[int, list[Ouverture]] = {}
    for pid, o in liens:
        ouv_par_piece.setdefault(pid, []).append(o)

    creees, maj_forcees, erreurs = 0, 0, []
    maintenant = datetime.now()
    for p in pieces:
        geom = wkt.loads(p.geometrie)
        ouvs = sorted(ouv_par_piece.get(p.id, []), key=lambda o: o.nom)
        calc = PieceCalc(id=p.id, nom=p.nom, surface=geom.area, perimetre=geom.length, hsp=p.hsp, type=p.type,
                         ouvertures=[OuvertureCalc(o.id, o.type, o.nom, o.largeur, o.hauteur, o.allege) for o in ouvs])
        conf_ouv = {o.id: o.confiance for o in ouvs}
        for regle in regles:
            try:
                resultats = calculer(regle, calc)
            except DonneeManquante as exc:
                erreurs.append(f"{regle.ouvrage} – {p.nom} : {exc}")
                continue
            regle_db = regles_db[regle.code]
            for r in resultats:
                concernees = [r.ouverture_id] if r.ouverture_id else [d.ouverture_id for d in r.deductions]
                confiance = _pire(p.confiance, *[conf_ouv.get(i, "vert") for i in concernees])
                if r.alerte:
                    confiance = "rouge"
                detail = r.formule_detail + (f" ⚠ {r.alerte}" if r.alerte else "")
                cle = (regle_db.id, p.id, r.ouverture_id)
                if cle in forcees:
                    l = forcees.pop(cle)
                    l.quantite_calculee, l.formule_detail, l.confiance = r.quantite, detail, confiance
                    l.date_calcul = maintenant
                    maj_forcees += 1
                    continue
                s.add(LigneMetre(projet_id=projet_id, regle_id=regle_db.id, piece_id=p.id,
                                 ouverture_id=r.ouverture_id, page_id=p.page_id, lot=regle.lot,
                                 ouvrage=regle.ouvrage, unite=regle.unite, quantite=r.quantite,
                                 quantite_calculee=r.quantite, formule_detail=detail, confiance=confiance,
                                 article_dpgf_defaut=regle.article_dpgf_defaut, date_calcul=maintenant))
                creees += 1
    bilan = {"lots": lots, "pieces": len(pieces), "lignes_calculees": creees, "lignes_forcees_conservees": maj_forcees,
             "lignes_forcees_orphelines": len(forcees), "non_calculees": erreurs}
    journaliser(s, acteur=acteur, action="calcul du métré", projet_id=projet_id,
                avant={"lignes": total_avant}, apres=bilan)
    s.flush()
    from app.dpgf.service import appliquer_aux_lignes  # import local : évite un cycle
    appliquer_aux_lignes(s, projet_id)
    s.commit()
    return bilan
