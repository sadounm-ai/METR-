"""Édition manuelle du plan (EF-32) avec annulation (EF-34).

Chaque modification passe par une `Transaction` : l'état avant/après des objets touchés est mémorisé dans la table
`edition`, puis le rattachement des baies de la page et le métré du projet sont recalculés, et l'action est journalisée.
"""
from __future__ import annotations

import math
from typing import Any

from shapely import wkt
from shapely.geometry import LineString, Point, Polygon
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.journal import journaliser
from app.detection.classification import classer_piece
from app.detection.rattachement import associer_ouvertures
from app.importers.ifc.service import confiance_depuis_alertes
from app.metre.service import calculer_projet
from app.models import Edition, Mur, Ouverture, PagePlan, Piece, PieceOuverture, QuestionAssistant
from app.rules_engine.schemas import Catalogue, CommunDef

MODELES: dict[str, Any] = {"piece": Piece, "ouverture": Ouverture, "mur": Mur}
MANUEL = "manuel"


class EditionInvalide(ValueError):
    pass


class RienAFaire(LookupError):
    pass


def _type_de(obj) -> str:
    return next(k for k, m in MODELES.items() if isinstance(obj, m))


def instantane(obj) -> dict:
    return {c.name: getattr(obj, c.name) for c in obj.__table__.columns}


def projet_de_page(s: Session, page_id: int) -> int:
    page = s.get(PagePlan, page_id)
    if page is None:
        raise LookupError("Page introuvable")
    return page.fichier.projet_id


def relier_page(s: Session, page_id: int, commun: CommunDef) -> None:
    """Recalcule les liens baie ↔ pièce d'une page à partir des géométries."""
    pieces = list(s.scalars(select(Piece).where(Piece.page_id == page_id)))
    ouvertures = list(s.scalars(select(Ouverture).where(Ouverture.page_id == page_id)))
    s.execute(delete(PieceOuverture).where(PieceOuverture.piece_id.in_([p.id for p in pieces])))
    s.execute(delete(PieceOuverture).where(PieceOuverture.ouverture_id.in_([o.id for o in ouvertures])))
    liens = associer_ouvertures({p.id: wkt.loads(p.geometrie) for p in pieces},
                                {o.id: (wkt.loads(o.geometrie) if o.geometrie else None, o.largeur) for o in ouvertures},
                                commun.detection.tolerance_contact_m, commun.detection.ratio_contact_min)
    for pid, oid, contact in liens:
        s.add(PieceOuverture(piece_id=pid, ouverture_id=oid, contact_m=round(contact, 4)))
    s.flush()


class Transaction:
    def __init__(self, s: Session, projet_id: int, libelle: str):
        self.s, self.projet_id, self.libelle = s, projet_id, libelle
        self.avants: dict[tuple[str, int], dict | None] = {}
        self.objets: dict[tuple[str, int], Any] = {}
        self.pages: set[int] = set()

    def modifier(self, obj) -> None:
        cle = (_type_de(obj), obj.id)
        if cle not in self.avants:
            self.avants[cle] = instantane(obj)
        self.objets[cle] = obj
        self.pages.add(obj.page_id)

    def creer(self, obj) -> None:
        self.s.add(obj)
        self.s.flush()
        cle = (_type_de(obj), obj.id)
        self.avants.setdefault(cle, None)
        self.objets[cle] = obj
        self.pages.add(obj.page_id)

    def supprimer(self, obj) -> None:
        self.modifier(obj)
        self.s.delete(obj)

    def valider(self, catalogue: Catalogue, acteur: str = "utilisateur") -> dict:
        s = self.s
        s.flush()
        operations = []
        for (genre, ident), avant in self.avants.items():
            obj = s.get(MODELES[genre], ident)
            operations.append({"type": genre, "id": ident, "avant": avant,
                               "apres": instantane(obj) if obj is not None else None})
        # une nouvelle édition rend impossible le « rétablir » des éditions annulées
        s.execute(delete(Edition).where(Edition.projet_id == self.projet_id, Edition.annulee.is_(True)))
        s.add(Edition(projet_id=self.projet_id, libelle=self.libelle, pages=sorted(self.pages),
                      operations=_serialisable(operations)))
        for page_id in self.pages:
            relier_page(s, page_id, catalogue.commun)
        journaliser(s, acteur=acteur, action=f"édition : {self.libelle}", projet_id=self.projet_id,
                    avant=[o["avant"] for o in operations], apres=[o["apres"] for o in operations])
        s.commit()
        return calculer_projet(s, self.projet_id, catalogue, acteur=acteur)


def _serialisable(valeur):
    if isinstance(valeur, dict):
        return {k: _serialisable(v) for k, v in valeur.items()}
    if isinstance(valeur, list):
        return [_serialisable(v) for v in valeur]
    return valeur


def _restaurer(s: Session, genre: str, ident: int, etat: dict | None) -> None:
    modele = MODELES[genre]
    obj = s.get(modele, ident)
    if etat is None:
        if obj is not None:
            s.delete(obj)
        return
    if obj is None:
        s.add(modele(**etat))
    else:
        for k, v in etat.items():
            setattr(obj, k, v)


def annuler(s: Session, projet_id: int, catalogue: Catalogue, acteur: str = "utilisateur") -> dict:
    ed = s.scalar(select(Edition).where(Edition.projet_id == projet_id, Edition.annulee.is_(False))
                  .order_by(Edition.id.desc()))
    if ed is None:
        raise RienAFaire("Aucune modification à annuler")
    for op in reversed(ed.operations):
        _restaurer(s, op["type"], op["id"], op["avant"])
    s.flush()
    ed.annulee = True
    for page_id in ed.pages:
        relier_page(s, page_id, catalogue.commun)
    journaliser(s, acteur=acteur, action=f"annulation : {ed.libelle}", projet_id=projet_id)
    s.commit()
    return {"libelle": ed.libelle, **calculer_projet(s, projet_id, catalogue, acteur=acteur)}


def retablir(s: Session, projet_id: int, catalogue: Catalogue, acteur: str = "utilisateur") -> dict:
    ed = s.scalar(select(Edition).where(Edition.projet_id == projet_id, Edition.annulee.is_(True))
                  .order_by(Edition.id))
    if ed is None:
        raise RienAFaire("Aucune modification à rétablir")
    for op in ed.operations:
        _restaurer(s, op["type"], op["id"], op["apres"])
    s.flush()
    ed.annulee = False
    for page_id in ed.pages:
        relier_page(s, page_id, catalogue.commun)
    journaliser(s, acteur=acteur, action=f"rétablissement : {ed.libelle}", projet_id=projet_id)
    s.commit()
    return {"libelle": ed.libelle, **calculer_projet(s, projet_id, catalogue, acteur=acteur)}


# --- opérations -----------------------------------------------------------------------------------------------
def polygone_valide(contour: list[list[float]]) -> Polygon:
    if len(contour) < 3:
        raise EditionInvalide("Un contour de pièce demande au moins 3 sommets")
    poly = Polygon(contour)
    if not poly.is_valid or poly.area <= 0:
        raise EditionInvalide("Contour invalide : les côtés se croisent ou la surface est nulle")
    return poly


def _clore_questions(s: Session, objets: list[str], statut: str = "sans objet") -> None:
    for q in s.scalars(select(QuestionAssistant).where(QuestionAssistant.objet.in_(objets),
                                                       QuestionAssistant.statut == "ouverte")):
        q.statut = statut


def modifier_piece(t: Transaction, piece: Piece, champs: dict, commun: CommunDef) -> None:
    t.modifier(piece)
    attributs = dict(piece.attributs or {})
    alertes = dict(attributs.get("alertes", {}))
    if "contour" in champs:
        piece.geometrie = polygone_valide(champs["contour"]).wkt
        piece.source = MANUEL
        for cle in ("surface", "nom", "etiquettes", "echelle"):
            alertes.pop(cle, None)  # géométrie validée par l'utilisateur
        attributs["contour_modifie"] = True
    for champ in ("nom", "numero", "logement"):
        if champs.get(champ) is not None:
            setattr(piece, champ, champs[champ])
            if champ == "nom":
                alertes.pop("nom", None)
                alertes.pop("etiquettes", None)
    if champs.get("type") is not None:
        if champs["type"] not in ("seche", "humide"):
            raise EditionInvalide("Type de pièce : seche ou humide")
        piece.type = champs["type"]
        alertes.pop("type", None)
        _clore_questions(t.s, [f"piece:{piece.id}:type"], "répondue")
    if champs.get("hsp") is not None:
        if champs["hsp"] <= 0:
            raise EditionInvalide("La HSP doit être positive")
        piece.hsp = champs["hsp"]
        alertes.pop("hsp", None)
        attributs["hsp_source"] = "saisie utilisateur"
        _clore_questions(t.s, [f"piece:{piece.id}:hsp"], "répondue")
    if champs.get("revetement_sol") is not None:
        choix = commun.revetements_sol.revetements
        if champs["revetement_sol"] not in choix:
            raise EditionInvalide(f"Revêtement de sol inconnu : choisir parmi {', '.join(choix)}")
        attributs["revetement_sol"] = champs["revetement_sol"]
    attributs["alertes"] = alertes
    piece.attributs = attributs
    piece.confiance = confiance_depuis_alertes(alertes)


def creer_piece(t: Transaction, page: PagePlan, donnees: dict, commun: CommunDef) -> Piece:
    poly = polygone_valide(donnees["contour"])
    nom = donnees.get("nom") or "Pièce"
    alertes: dict[str, str] = {}
    type_piece = donnees.get("type") or classer_piece(nom, commun.classification)
    if type_piece is None:
        type_piece = commun.type_piece_par_defaut
        alertes["type"] = "rouge:type sec/humide non précisé, valeur proposée à confirmer"
    hsp, source = donnees.get("hsp"), "saisie utilisateur"
    if hsp is None:
        reponse = (page.infos or {}).get("reponses", {}).get("hsp")
        hsp, source = (float(reponse), "réponse utilisateur (niveau)") if reponse else (commun.hsp_par_defaut,
                                                                                        "valeur proposée")
        if not reponse:
            alertes["hsp"] = "rouge:HSP non précisée, valeur par défaut proposée à confirmer"
    piece = Piece(page_id=page.id, nom=nom, numero=donnees.get("numero") or "", logement=donnees.get("logement") or "",
                  type=type_piece, hsp=hsp, geometrie=poly.wkt, confiance=confiance_depuis_alertes(alertes),
                  source=MANUEL, attributs={"alertes": alertes, "hsp_source": source})
    t.creer(piece)
    projet_id = t.projet_id
    if "type" in alertes:
        t.s.add(QuestionAssistant(projet_id=projet_id, objet=f"piece:{piece.id}:type", valeur_proposee=type_piece,
                                  question=f"La pièce « {nom} » est-elle sèche ou humide ? Proposition : {type_piece}."))
    if "hsp" in alertes:
        t.s.add(QuestionAssistant(projet_id=projet_id, objet=f"piece:{piece.id}:hsp", valeur_proposee=str(hsp),
                                  question=f"Quelle est la HSP de la pièce « {nom} » ? Valeur proposée : {hsp} m."))
    return piece


def supprimer_piece(t: Transaction, piece: Piece) -> None:
    _clore_questions(t.s, [f"piece:{piece.id}:hsp", f"piece:{piece.id}:type"])
    t.supprimer(piece)


def _bord_le_plus_proche(pieces: list[Piece], point: Point, rayon: float):
    meilleur = None
    for p in pieces:
        poly = wkt.loads(p.geometrie)
        coords = list(poly.exterior.coords)
        for a, b in zip(coords, coords[1:]):
            bord = LineString([a, b])
            d = bord.distance(point)
            if d <= rayon and (meilleur is None or d < meilleur[0]):
                meilleur = (d, p, poly, bord)
    return meilleur


def creer_ouverture(t: Transaction, page: PagePlan, donnees: dict, commun: CommunDef) -> Ouverture:
    """Baie posée par un clic près du bord d'une pièce : rectangle de largeur donnée, épaisseur = écart jusqu'à la
    pièce voisine (cloison) ou épaisseur par défaut (façade)."""
    s = t.s
    largeur, hauteur = donnees["largeur"], donnees["hauteur"]
    if largeur <= 0 or hauteur <= 0:
        raise EditionInvalide("Largeur et hauteur doivent être positives")
    if donnees["type"] not in ("porte", "fenetre"):
        raise EditionInvalide("Type de baie : porte ou fenetre")
    p_max = commun.detection_plan.epaisseur_mur_max_m
    tol = commun.detection.tolerance_contact_m
    pieces = list(s.scalars(select(Piece).where(Piece.page_id == page.id)))
    clic = Point(donnees["position"])
    trouve = _bord_le_plus_proche(pieces, clic, p_max)
    if trouve is None:
        raise EditionInvalide("Cliquez sur le bord d'une pièce pour y poser la baie")
    _, piece, poly, bord = trouve
    (ax, ay), (bx, by) = bord.coords
    l = math.hypot(bx - ax, by - ay)
    ux, uy = (bx - ax) / l, (by - ay) / l
    c = bord.interpolate(bord.project(clic))
    nx, ny = -uy, ux
    if poly.contains(Point(c.x + nx * 0.01, c.y + ny * 0.01)):
        nx, ny = -nx, -ny  # normale sortante de la pièce cliquée
    # épaisseur : distance jusqu'à la pièce voisine de l'autre côté du mur, sinon valeur proposée (façade)
    rayon = LineString([(c.x + nx * 0.005, c.y + ny * 0.005), (c.x + nx * p_max, c.y + ny * p_max)])
    distances = [Point(c.x, c.y).distance(inter) for autre in pieces if autre.id != piece.id
                 for inter in [wkt.loads(autre.geometrie).boundary.intersection(rayon)] if not inter.is_empty]
    profondeur = min(distances) if distances else commun.valeurs_proposees.profondeur_baie_m
    demi = largeur / 2
    coins = [(c.x - ux * demi - nx * tol / 2, c.y - uy * demi - ny * tol / 2),
             (c.x + ux * demi - nx * tol / 2, c.y + uy * demi - ny * tol / 2),
             (c.x + ux * demi + nx * (profondeur + tol / 2), c.y + uy * demi + ny * (profondeur + tol / 2)),
             (c.x - ux * demi + nx * (profondeur + tol / 2), c.y - uy * demi + ny * (profondeur + tol / 2))]
    existants = [o.nom for o in s.scalars(select(Ouverture).where(Ouverture.page_id == page.id,
                                                                   Ouverture.type == donnees["type"]))]
    prefixe = "P" if donnees["type"] == "porte" else "F"
    numero = 1
    while f"{prefixe}{numero}" in existants:
        numero += 1
    allege = donnees.get("allege")
    if allege is None and donnees["type"] == "fenetre":
        allege = commun.valeurs_proposees.allege_fenetre_m
    ouv = Ouverture(page_id=page.id, type=donnees["type"], nom=donnees.get("nom") or f"{prefixe}{numero}",
                    largeur=largeur, hauteur=hauteur, allege=allege, geometrie=Polygon(coins).wkt, confiance="vert",
                    attributs={"source": MANUEL, "hauteur_source": "saisie utilisateur", "indice": "posée à la main"})
    t.creer(ouv)
    return ouv


def modifier_ouverture(t: Transaction, ouv: Ouverture, champs: dict) -> None:
    t.modifier(ouv)
    for champ in ("largeur", "hauteur", "allege"):
        if champs.get(champ) is not None:
            if champs[champ] < 0 or (champ != "allege" and champs[champ] == 0):
                raise EditionInvalide(f"Valeur de {champ} invalide")
            setattr(ouv, champ, champs[champ])
    if champs.get("type") is not None:
        if champs["type"] not in ("porte", "fenetre"):
            raise EditionInvalide("Type de baie : porte ou fenetre")
        ouv.type = champs["type"]
    if champs.get("nom"):
        ouv.nom = champs["nom"]
    attributs = dict(ouv.attributs or {})
    attributs |= {"source": MANUEL, "hauteur_source": "saisie utilisateur"}
    ouv.attributs = attributs
    ouv.confiance = "vert"
    _clore_questions(t.s, [f"ouverture:{ouv.id}:largeur", f"ouverture:{ouv.id}:hauteur"], "répondue")


def creer_mur(t: Transaction, page: PagePlan, donnees: dict) -> Mur:
    axe = LineString(donnees["axe"])
    if axe.length <= 0 or donnees["epaisseur"] <= 0:
        raise EditionInvalide("Axe de longueur nulle ou épaisseur invalide")
    mur = Mur(page_id=page.id, geometrie_axe=axe.wkt, emprise=axe.buffer(donnees["epaisseur"] / 2,
                                                                         cap_style="flat").wkt,
              epaisseur=donnees["epaisseur"], longueur=round(axe.length, 4), hauteur=donnees.get("hauteur"),
              type=donnees.get("type") or "Mur", confiance="vert", attributs={"source": MANUEL})
    t.creer(mur)
    return mur
