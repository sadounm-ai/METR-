"""Application d'une réponse à une question (HSP, type de pièce, cote d'ouverture)."""
from __future__ import annotations

from sqlalchemy.orm import Session

from app.core.journal import journaliser
from app.importers.ifc.service import confiance_depuis_alertes
from app.models import Ouverture, PagePlan, Piece, QuestionAssistant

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


def lire_echelle(valeur: str) -> float:
    texte = valeur.replace(" ", "").replace(":", "/")
    if "/" in texte:
        num, _, den = texte.partition("/")
        if num != "1":
            raise ReponseInvalide("Échelle attendue sous la forme 1/50")
        texte = den
    return _nombre(texte)


def _repondre_page(s: Session, page: PagePlan, champ: str, valeur: str, commun, acteur: str) -> tuple[dict, dict]:
    from app.importers.pdf.service import PROPOSEE, caler_echelle  # import local : évite un cycle
    if champ == "echelle":
        if commun is None:
            raise ReponseInvalide("Catalogue de règles indisponible")
        n = lire_echelle(valeur)
        avant = {"echelle": page.echelle}
        caler_echelle(s, page, n, commun, acteur)
        return avant, {"echelle": n}
    if champ == "calques":
        from app.importers.pdf.service import analyser_page
        calques = [c.strip() for c in valeur.split(",") if c.strip()]
        connus = set((page.infos or {}).get("calques", []))
        inconnus = [c for c in calques if connus and c not in connus]
        if not calques or inconnus:
            raise ReponseInvalide(f"Calque(s) inconnu(s) : {', '.join(inconnus)}" if inconnus else "Aucun calque indiqué")
        page.infos = dict(page.infos or {}) | {"calques_murs": calques}
        s.flush()
        analyser_page(s, page, commun, acteur)
        return {}, {"calques_murs": calques}
    if champ not in {"hsp", "hauteur_porte", "hauteur_fenetre"}:
        raise ReponseInvalide(f"Champ inconnu : {champ}")
    x = _nombre(valeur)
    infos = dict(page.infos or {})
    infos["reponses"] = dict(infos.get("reponses", {})) | {champ: x}
    page.infos = infos
    modifies = 0
    if champ == "hsp":
        for piece in s.query(Piece).filter(Piece.page_id == page.id):
            attributs = dict(piece.attributs or {})
            if attributs.get("hsp_source") != PROPOSEE:
                continue
            piece.hsp = x
            alertes = dict(attributs.get("alertes", {}))
            alertes.pop("hsp", None)
            piece.attributs = attributs | {"alertes": alertes, "hsp_source": f"réponse {acteur} (niveau)"}
            piece.confiance = confiance_depuis_alertes(alertes)
            modifies += 1
    else:
        type_ouv = "porte" if champ == "hauteur_porte" else "fenetre"
        for o in s.query(Ouverture).filter(Ouverture.page_id == page.id, Ouverture.type == type_ouv):
            attributs = dict(o.attributs or {})
            if attributs.get("hauteur_source") != PROPOSEE:
                continue
            o.hauteur = x
            o.attributs = attributs | {"hauteur_source": f"réponse {acteur} (niveau)"}
            o.confiance = "orange" if attributs.get("confiance_type") == "orange" else "vert"
            modifies += 1
    return {}, {champ: x, "elements_modifies": modifies}


def repondre(s: Session, q: QuestionAssistant, valeur: str, acteur: str = "utilisateur", commun=None) -> None:
    nature, ident, champ = q.objet.split(":")
    if nature == "page":
        page = s.get(PagePlan, int(ident))
        if page is None:
            raise ReponseInvalide("Page introuvable")
        q.valeur_retenue = valeur
        q.statut = "répondue"
        s.flush()  # la ré-analyse de la page efface les questions encore ouvertes : celle-ci ne l'est plus
        avant, apres = _repondre_page(s, page, champ, valeur, commun, acteur)
        journaliser(s, acteur=acteur, action=f"réponse à la question {q.id} ({q.objet})", projet_id=q.projet_id,
                    avant=avant, apres=apres)
        return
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
