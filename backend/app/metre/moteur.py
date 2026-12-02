"""Moteur de métré : fonctions pures, sans base ni seuil en dur (tout vient de la règle YAML).

Chaque résultat porte le détail de sa formule pour la traçabilité (géométrie + règle + source).
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from app.core.format_fr import nombre_fr, unite_affichee
from app.rules_engine.formule import evaluer, variables_utilisees
from app.rules_engine.schemas import DeductionDef, RegleDef

LIBELLES_OUVERTURE = {"porte": "porte", "fenetre": "fenêtre"}
LIBELLES_VARIABLES = {"perimetre": "périmètre", "hsp": "HSP", "surface": "surface", "largeur": "largeur",
                      "hauteur": "hauteur", "allege": "allège", "surface_ouverture": "surface baie"}


class DonneeManquante(ValueError):
    def __init__(self, champ: str, objet: str):
        super().__init__(f"Donnée manquante « {champ} » pour {objet}")
        self.champ = champ
        self.objet = objet


@dataclass
class OuvertureCalc:
    id: int
    type: str  # porte, fenetre
    nom: str
    largeur: float | None
    hauteur: float | None
    allege: float | None = None

    @property
    def surface(self) -> float:
        if self.largeur is None or self.hauteur is None:
            raise DonneeManquante("largeur" if self.largeur is None else "hauteur", f"{self.type} {self.nom}")
        return self.largeur * self.hauteur


@dataclass
class PieceCalc:
    id: int
    nom: str
    surface: float
    perimetre: float
    hsp: float | None
    type: str | None
    ouvertures: list[OuvertureCalc] = field(default_factory=list)


@dataclass
class Deduction:
    ouverture_id: int
    libelle: str
    surface: float
    deduite: bool
    tableaux: float = 0.0


@dataclass
class ResultatLigne:
    regle_code: str
    piece_id: int
    quantite: float
    quantite_brute: float
    formule_detail: str
    deductions: list[Deduction] = field(default_factory=list)
    ouverture_id: int | None = None
    alerte: str = ""


def _filtre_ok(objet: object, filtre: dict[str, str]) -> bool:
    return all(str(getattr(objet, cle, None)) == valeur for cle, valeur in filtre.items())


def _formule_lisible(formule: str, variables: dict[str, float | None], resultat: float, unite: str) -> str:
    noms = sorted(variables_utilisees(formule), key=len, reverse=True)
    expr_noms = formule
    expr_vals = formule
    for nom in noms:
        expr_noms = re.sub(rf"\b{nom}\b", LIBELLES_VARIABLES.get(nom, nom), expr_noms)
        expr_vals = re.sub(rf"\b{nom}\b", nombre_fr(float(variables[nom])), expr_vals)
    expr_noms = expr_noms.replace("*", "×")
    return f"{expr_noms} = {expr_vals.replace('*', '×')} = {nombre_fr(resultat)} {unite}"


def _deductions(piece: PieceCalc, defs: list[DeductionDef]) -> list[Deduction]:
    resultats: list[Deduction] = []
    for d in defs:
        for o in piece.ouvertures:
            if o.type not in d.types:
                continue
            surf = o.surface
            deduite = surf > d.seuil_m2
            tableaux = 0.0
            if deduite and d.ajouter_tableaux:
                tableaux = (2 * o.hauteur + o.largeur) * d.profondeur_tableaux_m
            libelle = (f"{LIBELLES_OUVERTURE.get(o.type, o.type)} « {o.nom} » "
                       f"{nombre_fr(o.largeur)} × {nombre_fr(o.hauteur)} = {nombre_fr(surf)} m²")
            libelle += (f" déduite (> seuil {nombre_fr(d.seuil_m2)} m²)" if deduite
                        else f" non déduite (≤ seuil {nombre_fr(d.seuil_m2)} m²)")
            if tableaux:
                libelle += (f", tableaux (2 × {nombre_fr(o.hauteur)} + {nombre_fr(o.largeur)}) × "
                            f"{nombre_fr(d.profondeur_tableaux_m)} = {nombre_fr(tableaux)} m² ajoutés")
            resultats.append(Deduction(o.id, libelle, surf, deduite, tableaux))
    return resultats


def _variables_piece(piece: PieceCalc) -> dict[str, float | None]:
    return {"surface": piece.surface, "perimetre": piece.perimetre, "hsp": piece.hsp}


def _verifier(formule: str, variables: dict[str, float | None], objet: str) -> None:
    for nom in variables_utilisees(formule):
        if variables.get(nom) is None:
            raise DonneeManquante(nom, objet)


def calculer(regle: RegleDef, piece: PieceCalc) -> list[ResultatLigne]:
    """Applique une règle à une pièce. Renvoie 0..n lignes de métré."""
    if not _filtre_ok(piece, regle.filtre_pieces):
        return []
    unite = unite_affichee(regle.unite)

    if regle.portee == "ouverture":
        lignes = []
        for o in piece.ouvertures:
            if not _filtre_ok(o, regle.filtre_ouvertures):
                continue
            variables = _variables_piece(piece) | {
                "largeur": o.largeur, "hauteur": o.hauteur, "allege": o.allege,
                "surface_ouverture": None if o.largeur is None or o.hauteur is None else o.surface}
            _verifier(regle.formule, variables, f"{o.type} {o.nom}")
            q = evaluer(regle.formule, variables)
            detail = f"{o.nom} : {_formule_lisible(regle.formule, variables, q, unite)}"
            lignes.append(ResultatLigne(regle.code, piece.id, q, q, detail, ouverture_id=o.id))
        return lignes

    variables = _variables_piece(piece)
    _verifier(regle.formule, variables, f"pièce {piece.nom}")
    brut = evaluer(regle.formule, variables)
    deductions = _deductions(piece, regle.deductions)
    net = brut - sum(d.surface for d in deductions if d.deduite) + sum(d.tableaux for d in deductions)
    alerte = ""
    if net < 0:
        alerte = "Déductions supérieures à la quantité brute : quantité ramenée à 0, à vérifier"
        net = 0.0
    detail = _formule_lisible(regle.formule, variables, brut, unite)
    if deductions:
        detail += " ; " + " ; ".join(d.libelle for d in deductions)
        detail += f" ; net = {nombre_fr(net)} {unite}"
    return [ResultatLigne(regle.code, piece.id, net, brut, detail, deductions, alerte=alerte)]
