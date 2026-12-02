"""Moteur de métré : fonctions pures, sans base ni seuil en dur (tout vient de la règle YAML).

Portées : pièce (murs, plafonds, sols, plinthes, faïence…), baie (par pièce ou une seule fois : menuiseries), mur
(cloisons). Chaque résultat porte le détail de sa formule pour la traçabilité (géométrie + règle + source).
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from app.core.format_fr import nombre_fr, unite_affichee
from app.detection.classification import normaliser
from app.rules_engine.formule import evaluer, variables_utilisees
from app.rules_engine.schemas import DeductionDef, RegleDef

LIBELLES_OUVERTURE = {"porte": "porte", "fenetre": "fenêtre"}
LIBELLES_VARIABLES = {"perimetre": "périmètre", "hsp": "HSP", "surface": "surface", "largeur": "largeur",
                      "hauteur": "hauteur", "allege": "allège", "surface_ouverture": "surface baie",
                      "surface_brute": "surface brute", "longueur": "longueur", "epaisseur": "épaisseur"}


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
    surface_brute: float | None = None       # avant déduction des emprises (trous)
    emprises: list[float] = field(default_factory=list)   # surfaces des emprises fixes (gaines, poteaux)
    revetement_sol: str | None = None


@dataclass
class MurCalc:
    id: int
    nom: str
    type: str
    epaisseur: float | None
    longueur: float | None
    hauteur: float | None
    ouvertures: list[OuvertureCalc] = field(default_factory=list)
    # Maquette IFC : la longueur du mur passe par ses baies ; plan détecté : la baie interrompt le mur
    longueur_inclut_baies: bool = True


@dataclass
class Deduction:
    ouverture_id: int | None
    libelle: str
    surface: float          # quantité déduite (m² ou m selon la mesure)
    deduite: bool
    tableaux: float = 0.0


@dataclass
class ResultatLigne:
    regle_code: str
    piece_id: int | None
    quantite: float
    quantite_brute: float
    formule_detail: str
    deductions: list[Deduction] = field(default_factory=list)
    ouverture_id: int | None = None
    alerte: str = ""
    mur_id: int | None = None
    ouvrage: str = ""


# --- filtres --------------------------------------------------------------------------------------------------
def _filtre_ok(objet: object, filtre: dict) -> bool:
    for cle, attendu in filtre.items():
        if cle == "nom_contient":
            mots = attendu if isinstance(attendu, list) else [attendu]
            nom = f" {normaliser(getattr(objet, 'nom', '') or '')} "
            if not any(f" {normaliser(m)}" in nom for m in mots):
                return False
        elif cle.endswith("_contient"):
            valeur = normaliser(str(getattr(objet, cle[: -len("_contient")], "") or ""))
            mots = attendu if isinstance(attendu, list) else [attendu]
            if not any(normaliser(m) in valeur for m in mots):
                return False
        elif cle.endswith(("_min", "_max")):
            valeur = getattr(objet, cle[:-4], None)
            if valeur is None:
                return False
            if cle.endswith("_min") and valeur < float(attendu) or cle.endswith("_max") and valeur > float(attendu):
                return False
        elif str(getattr(objet, cle, None)) != str(attendu):
            return False
    return True


def _formule_lisible(formule: str, variables: dict[str, float | None], resultat: float, unite: str) -> str:
    noms = sorted(variables_utilisees(formule), key=len, reverse=True)
    expr_noms = formule
    expr_vals = formule
    for nom in noms:
        expr_noms = re.sub(rf"\b{nom}\b", LIBELLES_VARIABLES.get(nom, nom.replace("_", " ")), expr_noms)
        expr_vals = re.sub(rf"\b{nom}\b", nombre_fr(float(variables[nom])), expr_vals)
    expr_noms = expr_noms.replace("*", "×")
    if not noms:
        return f"{nombre_fr(resultat, 2 if resultat % 1 else 0)} {unite}"
    if formule.strip() in noms:  # formule réduite à une grandeur : « périmètre = 12,40 ml »
        return f"{expr_noms} = {nombre_fr(resultat)} {unite}"
    return f"{expr_noms} = {expr_vals.replace('*', '×')} = {nombre_fr(resultat)} {unite}"


def _libelle_ouvrage(regle: RegleDef, valeurs: dict[str, float | None]) -> str:
    """« Bloc-porte {largeur} × {hauteur} m » → « Bloc-porte 0,90 × 2,04 m » (comptage par dimension)."""
    def remplacer(m):
        v = valeurs.get(m.group(1))
        return nombre_fr(v) if v is not None else "?"
    return re.sub(r"\{(\w+)\}", remplacer, regle.ouvrage)


# --- déductions -----------------------------------------------------------------------------------------------
def _deductions(ouvertures: list[OuvertureCalc], emprises: list[float], regle: RegleDef,
                hsp: float | None = None) -> list[Deduction]:
    resultats: list[Deduction] = []
    for d in regle.deductions:
        if d.objet == "emprise":
            for i, a in enumerate(emprises, start=1):
                deduite = a > d.seuil_m2
                libelle = (f"emprise n° {i} = {nombre_fr(a)} m² "
                           + (f"déduite (> seuil {nombre_fr(d.seuil_m2)} m²)" if deduite
                              else f"non déduite (≤ seuil {nombre_fr(d.seuil_m2)} m²)"))
                resultats.append(Deduction(None, libelle, a, deduite))
            continue
        for o in ouvertures:
            if o.type not in d.types:
                continue
            nom = f"{LIBELLES_OUVERTURE.get(o.type, o.type)} « {o.nom} »"
            if d.mesure == "largeur":
                if o.largeur is None:
                    raise DonneeManquante("largeur", f"{o.type} {o.nom}")
                val, seuil = o.largeur, d.seuil_m
                libelle = f"{nom} largeur {nombre_fr(val)} m"
                unite, tableaux = "m", 0.0
            else:
                surf = o.surface
                if d.zone_hauteur:
                    plafond = regle.constantes[d.zone_hauteur]
                    if hsp is not None:
                        plafond = min(plafond, hsp)
                    a = o.allege or 0.0
                    utile = max(0.0, min(a + o.hauteur, plafond) - a)
                    val = o.largeur * utile
                    libelle = (f"{nom} {nombre_fr(o.largeur)} × {nombre_fr(utile)} (partie sous "
                               f"{nombre_fr(plafond)} m) = {nombre_fr(val)} m²")
                else:
                    val = surf
                    libelle = f"{nom} {nombre_fr(o.largeur)} × {nombre_fr(o.hauteur)} = {nombre_fr(val)} m²"
                seuil, unite = d.seuil_m2, "m²"
                tableaux = 0.0
            deduite = val > seuil
            if deduite and d.ajouter_tableaux:
                tableaux = (2 * o.hauteur + o.largeur) * d.profondeur_tableaux_m
            libelle += (f" déduite (> seuil {nombre_fr(seuil)} {unite})" if deduite
                        else f" non déduite (≤ seuil {nombre_fr(seuil)} {unite})")
            if tableaux:
                libelle += (f", tableaux (2 × {nombre_fr(o.hauteur)} + {nombre_fr(o.largeur)}) × "
                            f"{nombre_fr(d.profondeur_tableaux_m)} = {nombre_fr(tableaux)} m² ajoutés")
            resultats.append(Deduction(o.id, libelle, val, deduite, tableaux))
    return resultats


def _verifier(formule: str, variables: dict[str, float | None], objet: str) -> None:
    for nom in variables_utilisees(formule):
        if variables.get(nom) is None:
            raise DonneeManquante(nom, objet)


def _net(brut: float, deductions: list[Deduction]) -> tuple[float, str]:
    net = brut - sum(d.surface for d in deductions if d.deduite) + sum(d.tableaux for d in deductions)
    if net < 0:
        return 0.0, "Déductions supérieures à la quantité brute : quantité ramenée à 0, à vérifier"
    return net, ""


def _ligne_nette(regle: RegleDef, variables: dict, deductions: list[Deduction], unite: str, prefixe: str = "",
                 **ids) -> ResultatLigne:
    brut = evaluer(regle.formule, variables)
    net, alerte = _net(brut, deductions)
    detail = prefixe + _formule_lisible(regle.formule, variables, brut, unite)
    if deductions:
        detail += " ; " + " ; ".join(d.libelle for d in deductions) + f" ; net = {nombre_fr(net)} {unite}"
    return ResultatLigne(regle.code, quantite=net, quantite_brute=brut, formule_detail=detail, deductions=deductions,
                         alerte=alerte, ouvrage=_libelle_ouvrage(regle, variables), **ids)


def _variables_ouverture(o: OuvertureCalc) -> dict[str, float | None]:
    return {"largeur": o.largeur, "hauteur": o.hauteur, "allege": o.allege,
            "surface_ouverture": None if o.largeur is None or o.hauteur is None else o.surface}


# --- portées --------------------------------------------------------------------------------------------------
def calculer(regle: RegleDef, piece: PieceCalc) -> list[ResultatLigne]:
    """Applique une règle de portée pièce (ou baie par pièce) à une pièce. Renvoie 0..n lignes de métré."""
    if not _filtre_ok(piece, regle.filtre_pieces):
        return []
    unite = unite_affichee(regle.unite)
    variables = {"surface": piece.surface, "perimetre": piece.perimetre, "hsp": piece.hsp,
                 "surface_brute": piece.surface_brute if piece.surface_brute is not None else piece.surface}
    variables |= regle.constantes

    if regle.portee == "ouverture":
        lignes = []
        for o in piece.ouvertures:
            if not _filtre_ok(o, regle.filtre_ouvertures):
                continue
            v = variables | _variables_ouverture(o)
            _verifier(regle.formule, v, f"{o.type} {o.nom}")
            q = evaluer(regle.formule, v)
            detail = f"{o.nom} : {_formule_lisible(regle.formule, v, q, unite)}"
            lignes.append(ResultatLigne(regle.code, piece.id, q, q, detail, ouverture_id=o.id,
                                        ouvrage=_libelle_ouvrage(regle, v)))
        return lignes

    _verifier(regle.formule, variables, f"pièce {piece.nom}")
    deductions = _deductions(piece.ouvertures, piece.emprises, regle, piece.hsp)
    return [_ligne_nette(regle, variables, deductions, unite, piece_id=piece.id)]


def calculer_ouverture(regle: RegleDef, o: OuvertureCalc, piece_id: int | None = None) -> list[ResultatLigne]:
    """Règle de baie comptée une seule fois (menuiseries)."""
    if not _filtre_ok(o, regle.filtre_ouvertures):
        return []
    v = _variables_ouverture(o) | regle.constantes
    _verifier(regle.formule, v, f"{o.type} {o.nom}")
    q = evaluer(regle.formule, v)
    detail = f"{o.nom} : {_formule_lisible(regle.formule, v, q, unite_affichee(regle.unite))}"
    return [ResultatLigne(regle.code, piece_id, q, q, detail, ouverture_id=o.id, ouvrage=_libelle_ouvrage(regle, v))]


def calculer_mur(regle: RegleDef, mur: MurCalc) -> list[ResultatLigne]:
    """Règle de portée mur (cloisons) : longueur d'axe × hauteur − baies au-delà du seuil."""
    if not _filtre_ok(mur, regle.filtre_murs):
        return []
    unite = unite_affichee(regle.unite)
    prefixe = ""
    longueur = mur.longueur
    if longueur is not None and not mur.longueur_inclut_baies and mur.ouvertures:
        largeurs = sum(o.largeur or 0 for o in mur.ouvertures)
        prefixe = (f"longueur {nombre_fr(longueur)} + baies {nombre_fr(largeurs)} = "
                   f"{nombre_fr(longueur + largeurs)} m ; ")
        longueur += largeurs
    variables = {"longueur": longueur, "hauteur": mur.hauteur, "epaisseur": mur.epaisseur} | regle.constantes
    _verifier(regle.formule, variables, f"mur {mur.nom}")
    deductions = _deductions(mur.ouvertures, [], regle)
    return [_ligne_nette(regle, variables, deductions, unite, prefixe, piece_id=None, mur_id=mur.id)]
