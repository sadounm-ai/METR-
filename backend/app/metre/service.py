"""Calcul du métré d'un projet : lit les pièces en base, applique les règles YAML, conserve les quantités forcées."""
from __future__ import annotations

from datetime import datetime

from shapely import wkt
from shapely.geometry import Polygon
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.journal import journaliser
from app.core.format_fr import nombre_fr
from app.metre.moteur import (DonneeManquante, MurCalc, OuvertureCalc, PieceCalc, calculer, calculer_mur,
                              calculer_ouverture)
from app.models import Fichier, LigneMetre, Mur, Ouverture, PagePlan, Piece, PieceOuverture, Projet, Regle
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


def ouvertures_du_projet(s: Session, projet_id: int) -> list[Ouverture]:
    return list(s.scalars(select(Ouverture).join(PagePlan).join(Fichier)
                          .where(Fichier.projet_id == projet_id).order_by(Ouverture.page_id, Ouverture.nom)))


def murs_du_projet(s: Session, projet_id: int) -> list[Mur]:
    return list(s.scalars(select(Mur).join(PagePlan).join(Fichier)
                          .where(Fichier.projet_id == projet_id).order_by(Mur.page_id, Mur.id)))


def _sol(geom, piece: Piece, commun) -> dict:
    """Surface brute (contour extérieur), emprises (trous du polygone) et revêtement de sol de la pièce."""
    exterieur = Polygon(geom.exterior) if isinstance(geom, Polygon) else geom
    emprises = [Polygon(i).area for i in geom.interiors] if isinstance(geom, Polygon) else []
    revetement = (piece.attributs or {}).get("revetement_sol")
    if not revetement:
        type_ = piece.type or commun.type_piece_par_defaut
        revetement = commun.revetements_sol.par_defaut.get(type_)
    return {"surface_brute": exterieur.area, "emprises": emprises, "revetement_sol": revetement}


def _ouvertures_par_mur(murs: list[Mur], ouvertures: list[Ouverture]) -> dict[int, list[Ouverture]]:
    """Maquette : lien explicite (mur hôte). Plan détecté : mur le plus proche de la baie, sur la même page."""
    res: dict[int, list[Ouverture]] = {}
    axes = {m.id: wkt.loads(m.geometrie_axe) for m in murs}
    for o in ouvertures:
        mur_id = o.mur_id
        if mur_id is None and o.geometrie:
            centre = wkt.loads(o.geometrie).centroid
            candidats = [(axes[m.id].distance(centre), m.id) for m in murs
                         if m.page_id == o.page_id and axes[m.id].distance(centre) <= (m.epaisseur or 0.2) + 0.30]
            mur_id = min(candidats)[1] if candidats else None
        if mur_id is not None:
            res.setdefault(mur_id, []).append(o)
    return res


def _hauteur_mur(m: Mur, pieces: list[Piece], geometries: dict, hsp_defaut: float) -> tuple[float, str]:
    """Hauteur du mur (maquette), sinon HSP la plus haute des pièces contiguës, sinon HSP par défaut (à vérifier)."""
    if m.hauteur:
        return m.hauteur, "mur"
    axe = wkt.loads(m.geometrie_axe)
    marge = (m.epaisseur or 0.2) / 2 + 0.05
    hsps = [p.hsp for p in pieces if p.page_id == m.page_id and p.hsp
            and geometries[p.id].buffer(marge).intersection(axe).length > 0.10]
    if hsps:
        return max(hsps), "HSP des pièces contiguës"
    return hsp_defaut, "HSP par défaut, à vérifier"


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
    forcees = {(l.regle_id, l.piece_id, l.ouverture_id, l.mur_id): l for l in anciennes if l.forcee}
    total_avant = len(anciennes)
    for l in anciennes:
        if not l.forcee:
            s.delete(l)
    s.flush()

    pieces = pieces_du_projet(s, projet_id)
    ouvertures = ouvertures_du_projet(s, projet_id)
    murs = murs_du_projet(s, projet_id)
    liens = s.execute(select(PieceOuverture.piece_id, PieceOuverture.ouverture_id)
                      .where(PieceOuverture.piece_id.in_([p.id for p in pieces]))).all()
    ouv_index = {o.id: o for o in ouvertures}
    ouv_par_piece: dict[int, list[Ouverture]] = {}
    pieces_par_ouv: dict[int, list[int]] = {}
    for pid, oid in liens:
        if oid in ouv_index:
            ouv_par_piece.setdefault(pid, []).append(ouv_index[oid])
            pieces_par_ouv.setdefault(oid, []).append(pid)
    commun = catalogue.commun
    maintenant = datetime.now()
    compteur = {"creees": 0, "forcees": 0}
    erreurs: list[str] = []

    def enregistrer(regle, r, confiance: str, page_id: int | None) -> None:
        regle_db = regles_db[regle.code]
        if r.alerte:
            confiance = "rouge"
        detail = r.formule_detail + (f" ⚠ {r.alerte}" if r.alerte else "")
        cle = (regle_db.id, r.piece_id, r.ouverture_id, r.mur_id)
        if cle in forcees:
            l = forcees.pop(cle)
            l.quantite_calculee, l.formule_detail, l.confiance = r.quantite, detail, confiance
            l.date_calcul = maintenant
            compteur["forcees"] += 1
            return
        s.add(LigneMetre(projet_id=projet_id, regle_id=regle_db.id, piece_id=r.piece_id,
                         ouverture_id=r.ouverture_id, mur_id=r.mur_id, page_id=page_id, lot=regle.lot,
                         ouvrage=r.ouvrage or regle.ouvrage, unite=regle.unite, quantite=r.quantite,
                         quantite_calculee=r.quantite, formule_detail=detail, confiance=confiance,
                         article_dpgf_defaut=regle.article_dpgf_defaut, date_calcul=maintenant))
        compteur["creees"] += 1

    def calc_ouv(o: Ouverture) -> OuvertureCalc:
        return OuvertureCalc(o.id, o.type, o.nom, o.largeur, o.hauteur, o.allege)

    # 1. Portée pièce (et baies par pièce)
    regles_piece = [r for r in regles if r.portee == "piece" or (r.portee == "ouverture" and r.par_piece)]
    geometries: dict[int, object] = {}
    for p in pieces:
        geom = wkt.loads(p.geometrie)
        geometries[p.id] = geom
        ouvs = sorted(ouv_par_piece.get(p.id, []), key=lambda o: o.nom)
        calc = PieceCalc(id=p.id, nom=p.nom, surface=geom.area, perimetre=geom.length, hsp=p.hsp, type=p.type,
                         ouvertures=[calc_ouv(o) for o in ouvs], **_sol(geom, p, commun))
        conf_ouv = {o.id: o.confiance for o in ouvs}
        for regle in regles_piece:
            try:
                resultats = calculer(regle, calc)
            except DonneeManquante as exc:
                erreurs.append(f"{regle.ouvrage} – {p.nom} : {exc}")
                continue
            for r in resultats:
                concernees = [r.ouverture_id] if r.ouverture_id else [d.ouverture_id for d in r.deductions]
                enregistrer(regle, r, _pire(p.confiance, *[conf_ouv.get(i, "vert") for i in concernees if i]),
                            p.page_id)

    # 2. Baies comptées une seule fois (menuiseries) : rattachées à la première pièce desservie
    regles_ouv = [r for r in regles if r.portee == "ouverture" and not r.par_piece]
    for o in ouvertures if regles_ouv else []:
        pid = min(pieces_par_ouv.get(o.id, []), default=None)
        for regle in regles_ouv:
            try:
                for r in calculer_ouverture(regle, calc_ouv(o), pid):
                    enregistrer(regle, r, o.confiance, o.page_id)
            except DonneeManquante as exc:
                erreurs.append(f"{regle.ouvrage} – {o.nom} : {exc}")

    # 3. Portée mur (cloisons)
    regles_mur = [r for r in regles if r.portee == "mur"]
    if regles_mur:
        ouv_par_mur = _ouvertures_par_mur(murs, ouvertures)
        for m in murs:
            hauteur, source_h = _hauteur_mur(m, pieces, geometries, commun.hsp_par_defaut)
            ouvs = sorted(ouv_par_mur.get(m.id, []), key=lambda o: o.nom)
            calc = MurCalc(m.id, (m.attributs or {}).get("nom") or f"Mur {m.id}", m.type, m.epaisseur, m.longueur,
                           hauteur, [calc_ouv(o) for o in ouvs], longueur_inclut_baies=bool(m.guid))
            for regle in regles_mur:
                try:
                    resultats = calculer_mur(regle, calc)
                except DonneeManquante as exc:
                    erreurs.append(f"{regle.ouvrage} – {calc.nom} : {exc}")
                    continue
                for r in resultats:
                    confiance = _pire(m.confiance, *[o.confiance for o in ouvs])
                    if source_h != "mur":
                        r.formule_detail = f"hauteur {nombre_fr(hauteur)} m ({source_h}) ; " + r.formule_detail
                        confiance = _pire(confiance, "orange" if source_h.startswith("HSP") else "rouge")
                    enregistrer(regle, r, confiance, m.page_id)
    creees, maj_forcees = compteur["creees"], compteur["forcees"]
    bilan = {"lots": lots, "pieces": len(pieces), "lignes_calculees": creees, "lignes_forcees_conservees": maj_forcees,
             "lignes_forcees_orphelines": len(forcees), "non_calculees": erreurs}
    journaliser(s, acteur=acteur, action="calcul du métré", projet_id=projet_id,
                avant={"lignes": total_avant}, apres=bilan)
    s.flush()
    from app.dpgf.service import appliquer_aux_lignes  # import local : évite un cycle
    appliquer_aux_lignes(s, projet_id)
    s.commit()
    return bilan
