"""Outils de l'assistant (EF-43) : la seule façon dont le LLM agit sur le projet.

Chaque appel est exécuté localement et écrit dans le journal (acteur « assistant »). L'assistant lit, propose et
pose des questions ; il ne valide jamais un rattachement et ne crée aucune quantité.
"""
from __future__ import annotations

import json
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.journal import journaliser
from app.dpgf import service as dp
from app.edition import service as ed
from app.metre.questions import ReponseInvalide, _repondre_page
from app.metre.service import calculer_projet
from app.models import (ArticleDpgf, Fichier, LigneMetre, Ouverture, PagePlan, Piece, QuestionAssistant,
                        RattachementRegle, Regle)
from app.rules_engine.schemas import Catalogue

ACTEUR = "assistant"
MAX_LIGNES = 60


def _schema(proprietes: dict[str, dict]) -> dict:
    return {"type": "object", "properties": proprietes, "required": list(proprietes), "additionalProperties": False}


# Ordre et contenu stables (préfixe mis en cache côté API) : ne pas générer dynamiquement.
DEFINITIONS: list[dict] = [
    {"name": "lire_metre",
     "description": "Lit le métré du projet. rubrique : « resume » (totaux par ouvrage, questions ouvertes, état du "
                    "DPGF), « lignes » (lignes de métré, filtrables), « questions » (questions ouvertes) ou "
                    "« rattachements » (ouvrages ↔ articles du DPGF). Les filtres vides (\"\") ne filtrent pas.",
     "input_schema": _schema({
         "rubrique": {"type": "string", "enum": ["resume", "lignes", "questions", "rattachements"]},
         "piece": {"type": "string", "description": "Partie du nom de pièce, ou \"\""},
         "ouvrage": {"type": "string", "description": "Partie du libellé d'ouvrage, ou \"\""}})},
    {"name": "modifier_parametre",
     "description": "Modifie une donnée d'entrée du métré puis recalcule : HSP ou type (seche/humide) d'une pièce, "
                    "largeur/hauteur d'une baie, HSP ou hauteur des portes/fenêtres d'une page de plan. À n'utiliser "
                    "que pour une valeur donnée par l'utilisateur ou lue sur le projet, jamais supposée.",
     "input_schema": _schema({
         "objet": {"type": "string", "enum": ["piece", "ouverture", "page"]},
         "id": {"type": "integer"},
         "champ": {"type": "string", "enum": ["hsp", "type", "largeur", "hauteur", "hauteur_porte", "hauteur_fenetre"]},
         "valeur": {"type": "string", "description": "Valeur en mètres (virgule acceptée) ou seche/humide"}})},
    {"name": "poser_question",
     "description": "Pose une question à l'utilisateur quand une donnée manque ou est incertaine, avec une valeur "
                    "proposée qu'il pourra accepter ou corriger. objet : « piece:<id>:hsp », « piece:<id>:type », "
                    "« page:<id>:hsp », « ouverture:<id>:hauteur »… ou « projet:general ».",
     "input_schema": _schema({
         "objet": {"type": "string"}, "question": {"type": "string"},
         "valeur_proposee": {"type": "string", "description": "Valeur proposée, ou \"\""}})},
    {"name": "proposer_rattachement",
     "description": "Propose de rattacher un ouvrage métré (code de règle) à un article du DPGF importé (code "
                    "d'article). La proposition doit être validée par l'utilisateur.",
     "input_schema": _schema({
         "regle_code": {"type": "string"}, "article_code": {"type": "string"},
         "justification": {"type": "string"}})},
    {"name": "relancer_calcul",
     "description": "Relance le calcul complet du métré du projet (après des réponses ou des corrections).",
     "input_schema": _schema({})},
]
DEFINITIONS = [d | {"strict": True} for d in DEFINITIONS]
NOMS = [d["name"] for d in DEFINITIONS]


class ErreurOutil(ValueError):
    pass


def _pieces(s: Session, projet_id: int) -> list[Piece]:
    return list(s.scalars(select(Piece).join(PagePlan).join(Fichier).where(Fichier.projet_id == projet_id)))


def lire_metre(s: Session, projet_id: int, cat: Catalogue, rubrique: str, piece: str = "", ouvrage: str = "") -> dict:
    lignes = s.execute(select(LigneMetre, Regle.code, Piece).join(Regle, Regle.id == LigneMetre.regle_id)
                       .outerjoin(Piece, Piece.id == LigneMetre.piece_id)
                       .where(LigneMetre.projet_id == projet_id)).all()
    questions = list(s.scalars(select(QuestionAssistant).where(QuestionAssistant.projet_id == projet_id,
                                                               QuestionAssistant.statut == "ouverte")))
    if rubrique == "questions":
        return {"questions": [{"id": q.id, "objet": q.objet, "question": q.question,
                               "valeur_proposee": q.valeur_proposee} for q in questions]}
    if rubrique == "rattachements":
        out = []
        for r in s.scalars(select(RattachementRegle).where(RattachementRegle.projet_id == projet_id)):
            a = s.get(ArticleDpgf, r.article_id) if r.article_id else None
            out.append({"regle_code": r.regle_code, "statut": r.statut, "score": r.score,
                        "article": f"{a.code} {a.libelle}" if a else None, "justification": r.justification})
        articles = [{"code": a.code, "libelle": a.libelle[:140], "unite": a.unite}
                    for a in dp.articles_du_projet(s, projet_id)][:MAX_LIGNES]
        return {"rattachements": out, "articles_dpgf": articles}
    filtrees = [(l, code, p) for l, code, p in lignes
                if (not piece or (p is not None and piece.lower() in f"{p.numero} {p.nom}".lower()))
                and (not ouvrage or ouvrage.lower() in l.ouvrage.lower())]
    if rubrique == "lignes":
        return {"nombre": len(filtrees), "tronque": len(filtrees) > MAX_LIGNES, "lignes": [
            {"id": l.id, "piece": f"{p.numero} {p.nom}".strip() if p else "(sans géométrie)",
             "piece_id": p.id if p else None, "hsp": p.hsp if p else None, "type_piece": p.type if p else None,
             "ouvrage": l.ouvrage, "regle": code, "quantite": round(l.quantite, 3), "unite": l.unite,
             "forcee": l.forcee, "confiance": l.confiance, "calcul": l.formule_detail[:300]}
            for l, code, p in filtrees[:MAX_LIGNES]]}
    totaux: dict[str, dict] = {}
    for l, code, _ in filtrees:
        t = totaux.setdefault(code, {"ouvrage": l.ouvrage, "unite": l.unite, "quantite": 0.0, "lignes": 0,
                                     "a_verifier": 0})
        t["quantite"] = round(t["quantite"] + l.quantite, 3)
        t["lignes"] += 1
        t["a_verifier"] += l.confiance != "vert"
    return {"totaux_par_ouvrage": totaux, "pieces": len(_pieces(s, projet_id)), "questions_ouvertes": len(questions),
            "articles_dpgf": len(dp.articles_du_projet(s, projet_id))}


def modifier_parametre(s: Session, projet_id: int, cat: Catalogue, objet: str, id: int, champ: str, valeur: str) -> dict:
    if objet == "piece":
        piece = s.get(Piece, id)
        if piece is None or ed.projet_de_page(s, piece.page_id) != projet_id or champ not in ("hsp", "type"):
            raise ErreurOutil("Pièce introuvable dans ce projet, ou champ non modifiable (hsp, type)")
        v: Any = valeur.strip().lower().replace("è", "e") if champ == "type" else _nombre(valeur)
        t = ed.Transaction(s, projet_id, f"assistant : {champ} de la pièce « {piece.nom} » = {valeur}")
        ed.modifier_piece(t, piece, {champ: v}, cat.commun)
        bilan = t.valider(cat, acteur=ACTEUR)
        return {"ok": True, "piece": piece.nom, champ: v, "lignes_recalculees": bilan["lignes_calculees"]}
    if objet == "ouverture":
        ouv = s.get(Ouverture, id)
        if ouv is None or ed.projet_de_page(s, ouv.page_id) != projet_id or champ not in ("largeur", "hauteur"):
            raise ErreurOutil("Baie introuvable dans ce projet, ou champ non modifiable (largeur, hauteur)")
        t = ed.Transaction(s, projet_id, f"assistant : {champ} de la baie « {ouv.nom} » = {valeur}")
        ed.modifier_ouverture(t, ouv, {champ: _nombre(valeur)})
        bilan = t.valider(cat, acteur=ACTEUR)
        return {"ok": True, "baie": ouv.nom, champ: _nombre(valeur), "lignes_recalculees": bilan["lignes_calculees"]}
    if objet == "page":
        page = s.get(PagePlan, id)
        if page is None or page.fichier.projet_id != projet_id or champ not in ("hsp", "hauteur_porte", "hauteur_fenetre"):
            raise ErreurOutil("Page introuvable dans ce projet, ou champ non modifiable (hsp, hauteur_porte, "
                              "hauteur_fenetre)")
        for q in s.scalars(select(QuestionAssistant).where(QuestionAssistant.objet == f"page:{id}:{champ}",
                                                           QuestionAssistant.statut == "ouverte")):
            q.statut, q.valeur_retenue = "répondue", valeur
        avant, apres = _repondre_page(s, page, champ, valeur, cat.commun, ACTEUR)
        journaliser(s, acteur=ACTEUR, action=f"modification de {champ} (page {page.num_page})", projet_id=projet_id,
                    avant=avant, apres=apres)
        s.commit()
        bilan = calculer_projet(s, projet_id, cat, acteur=ACTEUR)
        return {"ok": True, **apres, "lignes_recalculees": bilan["lignes_calculees"]}
    raise ErreurOutil("objet : piece, ouverture ou page")


def _nombre(valeur: str) -> float:
    try:
        x = float(str(valeur).replace(",", ".").replace("m", "").strip())
    except ValueError as exc:
        raise ErreurOutil(f"« {valeur} » n'est pas un nombre") from exc
    if x <= 0:
        raise ErreurOutil("La valeur doit être positive")
    return x


def poser_question(s: Session, projet_id: int, cat: Catalogue, objet: str, question: str, valeur_proposee: str) -> dict:
    if not question.strip():
        raise ErreurOutil("Question vide")
    q = QuestionAssistant(projet_id=projet_id, objet=objet.strip() or "projet:general", question=question.strip(),
                          valeur_proposee=valeur_proposee.strip() or None)
    s.add(q)
    s.flush()
    return {"ok": True, "question_id": q.id}


def proposer_rattachement(s: Session, projet_id: int, cat: Catalogue, regle_code: str, article_code: str,
                          justification: str) -> dict:
    article = next((a for a in dp.articles_du_projet(s, projet_id) if a.code == article_code), None)
    if article is None:
        raise ErreurOutil(f"Article « {article_code} » absent des DPGF du projet")
    try:
        cat.regle(regle_code)
    except KeyError as exc:
        raise ErreurOutil(f"Ouvrage « {regle_code} » inconnu") from exc
    existant = s.scalar(select(RattachementRegle).where(RattachementRegle.projet_id == projet_id,
                                                        RattachementRegle.regle_code == regle_code))
    if existant is not None and existant.statut == dp.VALIDE:
        return {"ok": False, "raison": "rattachement déjà validé par l'utilisateur : non modifié"}
    r = dp.decider(s, projet_id, regle_code, dp.PROPOSE, article.id, acteur=ACTEUR)
    r.justification = f"proposé par l'assistant : {justification}"
    s.commit()
    return {"ok": True, "regle_code": regle_code, "article": article.code, "statut": "proposé (à valider)"}


def relancer_calcul(s: Session, projet_id: int, cat: Catalogue) -> dict:
    return calculer_projet(s, projet_id, cat, acteur=ACTEUR)


FONCTIONS = {"lire_metre": lire_metre, "modifier_parametre": modifier_parametre, "poser_question": poser_question,
             "proposer_rattachement": proposer_rattachement, "relancer_calcul": relancer_calcul}


def executer(s: Session, projet_id: int, cat: Catalogue, nom: str, entree: dict) -> tuple[str, bool]:
    """Exécute un outil ; renvoie (résultat JSON, erreur). Toujours journalisé."""
    if nom not in FONCTIONS:
        resultat, erreur = {"erreur": f"Outil inconnu : {nom}"}, True
    else:
        try:
            resultat, erreur = FONCTIONS[nom](s, projet_id, cat, **entree), False
        except (ErreurOutil, ReponseInvalide, ed.EditionInvalide, ValueError, PermissionError, TypeError) as exc:
            s.rollback()
            resultat, erreur = {"erreur": str(exc)}, True
    journaliser(s, acteur=ACTEUR, action=f"outil {nom}", projet_id=projet_id, avant=entree,
                apres=resultat if len(json.dumps(resultat, default=str)) < 4000 else {"resume": "résultat volumineux"})
    s.commit()
    return json.dumps(resultat, ensure_ascii=False, default=str), erreur
