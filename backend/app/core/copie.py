"""Duplication profonde d'un projet (fichiers copiés, identifiants renumérotés, corrections conservées)."""
from __future__ import annotations

import re
import shutil
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import (ArticleDpgf, ElementIfc, Fichier, LigneMetre, Mur, Ouverture, PagePlan, Piece,
                        PieceOuverture, Projet, QuestionAssistant, RattachementRegle)


def _cloner(obj, **remplacements):
    valeurs = {c.name: getattr(obj, c.name) for c in obj.__table__.columns if c.name != "id"}
    valeurs.update(remplacements)
    return type(obj)(**valeurs)


def dupliquer_projet(s: Session, source: Projet, data_dir: Path) -> Projet:
    copie = Projet(nom=f"{source.nom} (copie)", adresse=source.adresse, phase=source.phase, lots=list(source.lots),
                   parametres=dict(source.parametres or {}))
    s.add(copie)
    s.flush()
    dossier = data_dir / "projets" / str(copie.id) / "fichiers"
    dossier.mkdir(parents=True, exist_ok=True)
    ids: dict[str, dict[int, int]] = {k: {} for k in ("fichier", "page", "piece", "mur", "ouverture", "article")}

    def ajouter(genre: str, ancien, nouveau):
        s.add(nouveau)
        s.flush()
        ids[genre][ancien.id] = nouveau.id

    for f in s.scalars(select(Fichier).where(Fichier.projet_id == source.id)):
        cible = dossier / Path(f.chemin).name
        shutil.copy2(f.chemin, cible)
        ajouter("fichier", f, _cloner(f, projet_id=copie.id, chemin=str(cible)))
    for p in s.scalars(select(PagePlan).where(PagePlan.fichier_id.in_(ids["fichier"]))):
        ajouter("page", p, _cloner(p, fichier_id=ids["fichier"][p.fichier_id]))
    pages = list(ids["page"])
    for m in s.scalars(select(Mur).where(Mur.page_id.in_(pages))):
        ajouter("mur", m, _cloner(m, page_id=ids["page"][m.page_id]))
    for o in s.scalars(select(Ouverture).where(Ouverture.page_id.in_(pages))):
        ajouter("ouverture", o, _cloner(o, page_id=ids["page"][o.page_id],
                                        mur_id=ids["mur"].get(o.mur_id) if o.mur_id else None))
    for p in s.scalars(select(Piece).where(Piece.page_id.in_(pages))):
        ajouter("piece", p, _cloner(p, page_id=ids["page"][p.page_id]))
    for e in s.scalars(select(ElementIfc).where(ElementIfc.page_id.in_(pages))):
        s.add(_cloner(e, page_id=ids["page"][e.page_id]))
    for lien in s.scalars(select(PieceOuverture).where(PieceOuverture.piece_id.in_(ids["piece"]))):
        s.add(PieceOuverture(piece_id=ids["piece"][lien.piece_id], ouverture_id=ids["ouverture"][lien.ouverture_id],
                             contact_m=lien.contact_m))
    for a in s.scalars(select(ArticleDpgf).where(ArticleDpgf.fichier_id.in_(ids["fichier"]))):
        ajouter("article", a, _cloner(a, fichier_id=ids["fichier"][a.fichier_id]))
    for r in s.scalars(select(RattachementRegle).where(RattachementRegle.projet_id == source.id)):
        s.add(_cloner(r, projet_id=copie.id, article_id=ids["article"].get(r.article_id) if r.article_id else None,
                      alternatives=[ids["article"].get(a) for a in (r.alternatives or []) if a in ids["article"]]))
    correspondance = {"piece": ids["piece"], "ouverture": ids["ouverture"], "page": ids["page"]}
    for q in s.scalars(select(QuestionAssistant).where(QuestionAssistant.projet_id == source.id)):
        m = re.match(r"^(piece|ouverture|page):(\d+):(.+)$", q.objet)
        if m and int(m.group(2)) in correspondance[m.group(1)]:
            objet = f"{m.group(1)}:{correspondance[m.group(1)][int(m.group(2))]}:{m.group(3)}"
        elif m:
            continue  # objet disparu
        else:
            objet = q.objet
        s.add(_cloner(q, projet_id=copie.id, objet=objet))
    # quantités forcées et sans géométrie (les autres lignes seront recalculées)
    for l in s.scalars(select(LigneMetre).where(LigneMetre.projet_id == source.id, LigneMetre.forcee.is_(True))):
        s.add(_cloner(l, projet_id=copie.id, piece_id=ids["piece"].get(l.piece_id) if l.piece_id else None,
                      page_id=ids["page"].get(l.page_id) if l.page_id else None,
                      ouverture_id=ids["ouverture"].get(l.ouverture_id) if l.ouverture_id else None))
    s.flush()
    return copie
