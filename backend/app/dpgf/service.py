"""DPGF du projet : import, propositions de rattachement, décisions de l'utilisateur."""
from __future__ import annotations

from pathlib import Path

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.journal import journaliser
from app.dpgf.rattachement import ArticleCandidat, proposer
from app.importers.dpgf.lecteur import lire_dpgf
from app.models import ArticleDpgf, Fichier, LigneMetre, Projet, Rattachement, RattachementRegle, Regle
from app.rules_engine.schemas import Catalogue

PROPOSE, VALIDE, REJETE = "proposé", "validé", "rejeté"


def importer_dpgf(s: Session, fichier: Fichier) -> dict:
    res = lire_dpgf(Path(fichier.chemin))
    s.execute(delete(ArticleDpgf).where(ArticleDpgf.fichier_id == fichier.id))
    for a in res.articles:
        s.add(ArticleDpgf(fichier_id=fichier.id, code=a.code, libelle=a.libelle, unite=a.unite,
                          quantite_client=a.quantite, pu=a.pu, lot=a.lot, chapitre=a.chapitre, ordre=a.ordre,
                          ligne_source=a.ligne))
    s.flush()
    chapitres = {a.chapitre for a in res.articles if a.chapitre}
    return {"articles": len(res.articles), "chapitres": len(chapitres), "avertissements": res.avertissements,
            "colonnes": res.colonnes}


def articles_du_projet(s: Session, projet_id: int) -> list[ArticleDpgf]:
    return list(s.scalars(select(ArticleDpgf).join(Fichier).where(Fichier.projet_id == projet_id, Fichier.type == "dpgf")
                          .order_by(ArticleDpgf.fichier_id, ArticleDpgf.ordre)))


def regles_du_projet(projet: Projet, catalogue: Catalogue):
    lots = projet.lots or list(catalogue.lots)
    return [r for l in lots if l in catalogue.lots for r in catalogue.lots[l].regles]


def proposer_rattachements(s: Session, projet_id: int, catalogue: Catalogue, acteur: str = "systeme") -> dict:
    """Propose un article pour chaque ouvrage ; les décisions déjà prises (validé, rejeté) sont conservées."""
    projet = s.get(Projet, projet_id)
    articles = articles_du_projet(s, projet_id)
    candidats = [ArticleCandidat(a.id, a.code, a.libelle, a.unite, a.chapitre or "") for a in articles]
    propositions = proposer(regles_du_projet(projet, catalogue), candidats, catalogue.commun.rattachement)
    existants = {r.regle_code: r for r in s.scalars(select(RattachementRegle)
                                                     .where(RattachementRegle.projet_id == projet_id))}
    bilan = {"proposes": 0, "sans_proposition": 0, "decisions_conservees": 0}
    for code, evals in propositions.items():
        r = existants.get(code)
        if r is not None and r.statut in (VALIDE, REJETE):
            bilan["decisions_conservees"] += 1
            continue
        if r is None:
            r = RattachementRegle(projet_id=projet_id, regle_code=code)
            s.add(r)
        if evals:
            meilleur = evals[0]
            r.article_id, r.score, r.justification = meilleur.article.id, meilleur.score, meilleur.justification
            r.alternatives = [e.article.id for e in evals[1:]]
            bilan["proposes"] += 1
        else:
            r.article_id, r.score, r.alternatives = None, 0.0, []
            r.justification = "aucun article du DPGF ne correspond (support, type de pièce ou unité)"
            bilan["sans_proposition"] += 1
        r.statut, r.acteur = PROPOSE, acteur
    journaliser(s, acteur=acteur, action="propositions de rattachement au DPGF", projet_id=projet_id, apres=bilan)
    s.flush()
    appliquer_aux_lignes(s, projet_id)
    s.commit()
    return bilan


def decider(s: Session, projet_id: int, regle_code: str, statut: str, article_id: int | None = None,
            acteur: str = "utilisateur") -> RattachementRegle:
    if statut not in (VALIDE, REJETE, PROPOSE):
        raise ValueError("Statut inconnu")
    if acteur == "assistant" and statut == VALIDE:
        raise PermissionError("L'assistant propose ; seul l'utilisateur valide un rattachement")
    r = s.scalar(select(RattachementRegle).where(RattachementRegle.projet_id == projet_id,
                                                 RattachementRegle.regle_code == regle_code))
    if r is None:
        r = RattachementRegle(projet_id=projet_id, regle_code=regle_code, statut=PROPOSE)
        s.add(r)
    avant = {"article_id": r.article_id, "statut": r.statut}
    if article_id is not None:
        if article_id not in {a.id for a in articles_du_projet(s, projet_id)}:
            raise ValueError("Article inconnu dans les DPGF du projet")
        if article_id != r.article_id:
            r.article_id = article_id
            r.justification = f"choisi par {acteur}"
            r.score = 1.0 if acteur == "utilisateur" else r.score
    if statut == VALIDE and r.article_id is None:
        raise ValueError("Aucun article à valider : choisissez un article")
    r.statut, r.acteur = statut, acteur
    journaliser(s, acteur=acteur, action=f"rattachement {regle_code} : {statut}", projet_id=projet_id, avant=avant,
                apres={"article_id": r.article_id, "statut": statut})
    s.flush()
    appliquer_aux_lignes(s, projet_id)
    s.commit()
    return r


def appliquer_aux_lignes(s: Session, projet_id: int) -> None:
    """Table `rattachement` (CDC §6) : une ligne par ligne de métré, dérivée des décisions par ouvrage."""
    ids_lignes = list(s.scalars(select(LigneMetre.id).where(LigneMetre.projet_id == projet_id)))
    s.execute(delete(Rattachement).where(Rattachement.ligne_metre_id.in_(ids_lignes)))
    decisions = {r.regle_code: r for r in s.scalars(select(RattachementRegle)
                                                     .where(RattachementRegle.projet_id == projet_id))
                 if r.article_id is not None and r.statut != REJETE}
    if not decisions:
        return
    for l, code in s.execute(select(LigneMetre, Regle.code).join(Regle, Regle.id == LigneMetre.regle_id)
                             .where(LigneMetre.projet_id == projet_id)).all():
        d = decisions.get(code)
        if d is not None:
            s.add(Rattachement(ligne_metre_id=l.id, article_id=d.article_id, statut=d.statut, score=d.score))
    s.flush()


def articles_valides(s: Session, projet_id: int) -> dict[str, ArticleDpgf]:
    """Règle → article DPGF validé (utilisé par le tableau et les exports)."""
    out = {}
    for r in s.scalars(select(RattachementRegle).where(RattachementRegle.projet_id == projet_id,
                                                       RattachementRegle.statut == VALIDE)):
        a = s.get(ArticleDpgf, r.article_id) if r.article_id else None
        if a is not None:
            out[r.regle_code] = a
    return out
