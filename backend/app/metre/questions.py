"""Application d'une réponse à une question (HSP, type de pièce, cote d'ouverture)."""
from __future__ import annotations

from sqlalchemy.orm import Session

from app.core.journal import journaliser
from app.importers.ifc.service import confiance_depuis_alertes
from app.models import Ouverture, Piece, QuestionAssistant

TYPES_PIECE = {"seche", "humide"}


class ReponseInvalide(ValueError):
    pass


def _nombre(valeur: str) -> float:
    try:
        x = float(valeur.replace(",", ".").replace("m", "").strip())
    except ValueError as exc:
        raise ReponseInvalide(f"« {valeur} » n'est pas un nombre") from exc
    if x <= 0:
        raise ReponseInvalide("La valeur doit être strictement positive")
    return x


def repondre(s: Session, q: QuestionAssistant, valeur: str, acteur: str = "utilisateur") -> None:
    nature, ident, champ = q.objet.split(":")
    if nature == "piece":
        piece = s.get(Piece, int(ident))
        if piece is None:
            raise ReponseInvalide("Pièce introuvable")
        avant = {"hsp": piece.hsp, "type": piece.type, "confiance": piece.confiance}
        if champ == "hsp":
            piece.hsp = _nombre(valeur)
        elif champ == "type":
            v = valeur.strip().lower().replace("è", "e")
            if v not in TYPES_PIECE:
                raise ReponseInvalide("Réponses possibles : seche ou humide")
            piece.type = v
        else:
            raise ReponseInvalide(f"Champ inconnu : {champ}")
        attributs = dict(piece.attributs or {})
        alertes = dict(attributs.get("alertes", {}))
        alertes.pop(champ, None)
        attributs["alertes"] = alertes
        attributs[f"{champ}_source"] = f"réponse {acteur}"
        piece.attributs = attributs
        piece.confiance = confiance_depuis_alertes(alertes)
        apres = {"hsp": piece.hsp, "type": piece.type, "confiance": piece.confiance}
    elif nature == "ouverture":
        ouv = s.get(Ouverture, int(ident))
        if ouv is None or champ not in {"largeur", "hauteur"}:
            raise ReponseInvalide("Ouverture ou champ introuvable")
        avant = {champ: getattr(ouv, champ)}
        setattr(ouv, champ, _nombre(valeur))
        if ouv.largeur and ouv.hauteur:
            ouv.confiance = "vert"
        apres = {champ: getattr(ouv, champ)}
    else:
        raise ReponseInvalide(f"Objet inconnu : {q.objet}")
    q.valeur_retenue = valeur
    q.statut = "répondue"
    journaliser(s, acteur=acteur, action=f"réponse à la question {q.id} ({q.objet})", projet_id=q.projet_id,
                avant=avant, apres=apres)
