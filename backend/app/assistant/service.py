"""Conversation avec l'assistant : boucle d'outils exécutée localement.

Seuls partent vers le LLM : le message de l'utilisateur, un court résumé du projet et les résultats des outils (des
extraits, jamais un fichier). Aucun appel si LLM_ENABLED est faux.
"""
from __future__ import annotations

import json

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.assistant import outils
from app.assistant.llm import Adaptateur, ErreurLLM, chronometre, construire
from app.core.config import Settings
from app.core.journal import journaliser
from app.models import AppelLlm, MessageAssistant, Projet
from app.rules_engine.schemas import Catalogue

# Prompt système figé (pas de date ni d'identifiant) : préfixe stable pour le cache de l'API.
SYSTEME = """Tu es l'assistant de MétréLocal, un logiciel de métré bâtiment utilisé par un économiste de la \
construction français. Tu l'aides à vérifier et compléter le métré d'un projet.

Règles :
- Tu n'agis sur le projet qu'avec les outils fournis. Commence par lire le métré (lire_metre) avant de répondre sur \
des quantités.
- Tu n'inventes jamais une quantité, une dimension ou une hauteur. Si une donnée manque ou est incertaine, utilise \
poser_question avec une valeur proposée ; l'utilisateur décidera.
- N'utilise modifier_parametre que pour une valeur que l'utilisateur vient de donner explicitement.
- Pour le DPGF, tu proposes des rattachements (proposer_rattachement) ; seul l'utilisateur les valide.
- Réponds en français, brièvement, avec les unités m, m², m³, ml, U et la virgule décimale. Cite les pièces et les \
valeurs utilisées pour que chaque chiffre soit traçable."""

HISTORIQUE_MAX = 10


def _resume_projet(s: Session, projet: Projet, cat: Catalogue) -> str:
    r = outils.lire_metre(s, projet.id, cat, "resume")
    lots = ", ".join(cat.lots[l].lot for l in (projet.lots or cat.lots) if l in cat.lots)
    return (f"Projet « {projet.nom} » (phase {projet.phase or '?'}), lots : {lots}. {r['pieces']} pièce(s), "
            f"{sum(t['lignes'] for t in r['totaux_par_ouvrage'].values())} ligne(s) de métré, "
            f"{r['questions_ouvertes']} question(s) ouverte(s), {r['articles_dpgf']} article(s) de DPGF importé(s).")


def _journaliser_appel(s: Session, projet_id: int, a: Adaptateur, rep, duree: float) -> None:
    s.add(AppelLlm(projet_id=projet_id, fournisseur=a.fournisseur, modele=rep.modele or a.modele,
                   empreinte=getattr(a, "derniere_empreinte", ""), depuis_cache=rep.depuis_cache,
                   jetons_entree=rep.jetons_entree, jetons_sortie=rep.jetons_sortie,
                   jetons_cache_lus=rep.jetons_cache_lus, duree_s=duree, arret=rep.arret))


def converser(s: Session, projet_id: int, texte: str, cfg: Settings, cat: Catalogue,
              adaptateur: Adaptateur | None = None) -> list[MessageAssistant]:
    if not cfg.llm_enabled:
        raise ErreurLLM("Assistant IA désactivé (LLM_ENABLED=false) : aucun appel n'est fait")
    projet = s.get(Projet, projet_id)
    adaptateur = adaptateur or construire(cfg)
    anciens = list(s.scalars(select(MessageAssistant).where(MessageAssistant.projet_id == projet_id,
                                                            MessageAssistant.role.in_(["utilisateur", "assistant"]))
                             .order_by(MessageAssistant.id.desc()).limit(HISTORIQUE_MAX)))[::-1]
    nouveaux = [MessageAssistant(projet_id=projet_id, role="utilisateur", contenu=texte)]
    s.add(nouveaux[0])
    journaliser(s, acteur="utilisateur", action="demande à l'assistant", projet_id=projet_id, apres={"texte": texte})
    s.commit()
    # Historique : textes seulement (les détails d'outils des tours précédents ne sont pas renvoyés)
    messages: list[dict] = []
    for m in anciens:
        role = "user" if m.role == "utilisateur" else "assistant"
        if messages and messages[-1]["role"] == role:
            messages[-1]["texte"] += "\n" + m.contenu
        else:
            messages.append({"role": role, "texte": m.contenu})
    if messages and messages[0]["role"] == "assistant":
        messages.pop(0)
    if messages and messages[-1]["role"] == "user":
        messages.pop()
    messages.append({"role": "user", "texte": f"[Contexte] {_resume_projet(s, projet, cat)}\n\n[Demande] {texte}"})

    for _ in range(cfg.llm_max_tours):
        fin = chronometre()
        rep = adaptateur.appeler(SYSTEME, messages, outils.DEFINITIONS)
        _journaliser_appel(s, projet_id, adaptateur, rep, fin())
        messages.append({"role": "assistant", "texte": rep.texte, "appels": rep.appels, "natif": rep.natif})
        if rep.arret == "pause":
            continue
        if rep.arret == "outils" and rep.appels:
            resultats = []
            for appel in rep.appels:
                contenu, erreur = outils.executer(s, projet_id, cat, appel["nom"], appel["entree"])
                resultats.append({"id": appel["id"], "nom": appel["nom"], "contenu": contenu, "erreur": erreur})
                msg = MessageAssistant(projet_id=projet_id, role="outil", contenu=appel["nom"],
                                       details={"entree": appel["entree"], "resultat": json.loads(contenu),
                                                "erreur": erreur})
                s.add(msg)
                nouveaux.append(msg)
            messages.append({"role": "outils", "resultats": resultats})
            s.commit()
            continue
        if rep.arret == "refus":
            final = "Je ne peux pas traiter cette demande."
        elif rep.arret == "limite":
            final = (rep.texte + "\n\n(réponse tronquée)").strip()
        else:
            final = rep.texte or "(pas de réponse)"
        break
    else:
        final = "Je m'arrête : trop d'étapes pour cette demande. Reformulez-la plus précisément."
    msg = MessageAssistant(projet_id=projet_id, role="assistant", contenu=final)
    s.add(msg)
    nouveaux.append(msg)
    journaliser(s, acteur="assistant", action="réponse de l'assistant", projet_id=projet_id, apres={"texte": final[:500]})
    s.commit()
    return nouveaux


def action_rapide(s: Session, projet_id: int, action: str, cat: Catalogue) -> str:
    """Actions sans LLM (mode hors ligne, EF-44), déclenchées par l'utilisateur."""
    from app.dpgf.service import proposer_rattachements
    from app.metre.service import calculer_projet
    if action == "resume":
        r = outils.lire_metre(s, projet_id, cat, "resume")
        lignes = [f"• {t['ouvrage']} : {t['quantite']:.2f} {t['unite']}".replace(".", ",").replace("m2", "m²")
                  + (f" ({t['a_verifier']} ligne(s) à vérifier)" if t["a_verifier"] else "")
                  for t in r["totaux_par_ouvrage"].values()]
        return "\n".join([f"{r['pieces']} pièce(s), {r['questions_ouvertes']} question(s) ouverte(s)."] + lignes)
    if action == "relancer":
        b = calculer_projet(s, projet_id, cat)
        return f"Métré recalculé : {b['lignes_calculees']} ligne(s), {b['lignes_forcees_conservees']} forcée(s) conservée(s)."
    if action == "rattacher":
        b = proposer_rattachements(s, projet_id, cat, acteur="utilisateur")
        return (f"Rattachements proposés : {b['proposes']} ; sans proposition : {b['sans_proposition']} ; "
                f"décisions conservées : {b['decisions_conservees']}.")
    raise ValueError("Action inconnue")
