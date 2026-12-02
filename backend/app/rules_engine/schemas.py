"""Schéma des fichiers de règles YAML (§4 du CDC)."""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, model_validator

from app.rules_engine.formule import variables_utilisees

VARIABLES_PIECE = {"surface", "surface_brute", "perimetre", "hsp"}
VARIABLES_OUVERTURE = VARIABLES_PIECE | {"largeur", "hauteur", "allege", "surface_ouverture"}
VARIABLES_OUVERTURE_UNIQUE = {"largeur", "hauteur", "allege", "surface_ouverture"}
VARIABLES_MUR = {"longueur", "hauteur", "epaisseur"}


class DeductionDef(BaseModel):
    """Vides déduits : baies (surface ou largeur) ou emprises fixes de la pièce (gaines, poteaux = trous)."""
    objet: Literal["ouverture", "emprise"] = "ouverture"
    types: list[Literal["porte", "fenetre"]] = Field(default_factory=lambda: ["porte", "fenetre"])
    mesure: Literal["surface", "largeur"] = "surface"
    seuil_m2: float = Field(ge=0, default=0.0)
    seuil_m: float = Field(ge=0, default=0.0)
    ajouter_tableaux: bool = False
    profondeur_tableaux_m: float | None = Field(default=None, gt=0)
    # Faïence : seule la partie de la baie sous cette hauteur (nom d'une constante de la règle) est déduite
    zone_hauteur: str | None = None

    @model_validator(mode="after")
    def _profondeur(self):
        if self.ajouter_tableaux and self.profondeur_tableaux_m is None:
            raise ValueError("ajouter_tableaux exige profondeur_tableaux_m")
        if self.objet == "emprise" and self.mesure != "surface":
            raise ValueError("une emprise se déduit en surface")
        return self


class RattachementRegleDef(BaseModel):
    """Ce que désigne la règle, pour la rapprocher d'un article de DPGF."""
    support: str | None = None
    type_piece: Literal["seche", "humide"] | None = None
    mots_cles: list[str] = Field(default_factory=list)


class RegleDef(BaseModel):
    code: str
    ouvrage: str
    unite: Literal["m", "m2", "m3", "ml", "U"]
    portee: Literal["piece", "ouverture", "mur"] = "piece"
    # portée ouverture : false = chaque baie comptée une seule fois (menuiseries), true = une fois par pièce bordée
    par_piece: bool = True
    filtre_pieces: dict[str, str | list[str]] = Field(default_factory=dict)
    filtre_ouvertures: dict[str, str | list[str] | float] = Field(default_factory=dict)
    filtre_murs: dict[str, str | list[str] | float] = Field(default_factory=dict)
    constantes: dict[str, float] = Field(default_factory=dict)
    formule: str
    deductions: list[DeductionDef] = Field(default_factory=list)
    article_dpgf_defaut: str = ""
    rattachement: RattachementRegleDef = Field(default_factory=RattachementRegleDef)
    lot: str = ""

    @model_validator(mode="after")
    def _formule(self):
        if self.portee == "piece":
            autorisees = VARIABLES_PIECE
        elif self.portee == "mur":
            autorisees = VARIABLES_MUR
        else:
            autorisees = VARIABLES_OUVERTURE if self.par_piece else VARIABLES_OUVERTURE_UNIQUE
        autorisees = autorisees | set(self.constantes)
        for d in self.deductions:
            if d.zone_hauteur and d.zone_hauteur not in self.constantes:
                raise ValueError(f"zone_hauteur « {d.zone_hauteur} » doit être une constante de la règle")
        inconnues = variables_utilisees(self.formule) - autorisees
        if inconnues:
            raise ValueError(f"variables non autorisées dans la formule : {', '.join(sorted(inconnues))} "
                             f"(autorisées : {', '.join(sorted(autorisees))})")
        return self


class FichierLot(BaseModel):
    lot: str
    description: str = ""
    regles: list[RegleDef]


class DetectionDef(BaseModel):
    tolerance_contact_m: float = Field(gt=0)
    ratio_contact_min: float = Field(gt=0, le=1)
    ecart_qto_tolerance_pct: float = Field(ge=0)


class TypeMurDef(BaseModel):
    nom: str
    epaisseur_max_m: float = Field(gt=0)


class DetectionPlanDef(BaseModel):
    epaisseur_trait_mur_min_pt: float = Field(gt=0)
    calques_murs: list[str] = Field(default_factory=list)
    luminosite_poche_max: float = Field(ge=0, le=1)
    tolerance_accrochage_m: float = Field(gt=0)
    largeur_baie_min_m: float = Field(gt=0)
    largeur_baie_max_m: float = Field(gt=0)
    epaisseur_mur_max_m: float = Field(gt=0)
    epaisseur_mur_min_m: float = Field(ge=0, default=0.04)
    surface_piece_min_m2: float = Field(ge=0)
    ecart_etiquette_surface_pct: float = Field(ge=0)
    echelles_courantes: list[int]
    cotes_votes_min: int = Field(ge=1)
    cotes_ecart_max_pct: float = Field(gt=0)
    echelle_desaccord_max_pct: float = Field(gt=0)
    echelle_desaccord_scan_max_pct: float = Field(gt=0, default=5.0)
    types_murs: list[TypeMurDef] = Field(default_factory=list)

    @model_validator(mode="after")
    def _baies(self):
        if self.largeur_baie_min_m >= self.largeur_baie_max_m:
            raise ValueError("largeur_baie_min_m doit être inférieure à largeur_baie_max_m")
        return self


class ValeursProposeesDef(BaseModel):
    hauteur_porte_m: float = Field(gt=0)
    hauteur_fenetre_m: float = Field(gt=0)
    allege_fenetre_m: float = Field(ge=0)
    profondeur_baie_m: float = Field(gt=0, default=0.20)


class RattachementCommunDef(BaseModel):
    seuil_proposition: float = Field(ge=0, le=1)
    poids: dict[Literal["support", "type_piece", "unite", "texte"], float]
    supports: dict[str, list[str]]
    types_piece: dict[Literal["seche", "humide"], list[str]]
    mots_vides: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def _poids(self):
        if abs(sum(self.poids.values()) - 1) > 1e-6 or set(self.poids) != {"support", "type_piece", "unite", "texte"}:
            raise ValueError("rattachement.poids : support, type_piece, unite et texte, de somme 1")
        return self


class SolsDef(BaseModel):
    revetements: list[str]
    par_defaut: dict[Literal["seche", "humide"], str]


class Visionneuse3dDef(BaseModel):
    epaisseur_dalle_m: float = 0.20
    ordre_niveaux: list[str] = []


class ComparaisonDef(BaseModel):
    seuil_ecart_pct: float = Field(gt=0)


class CommunDef(BaseModel):
    hsp_par_defaut: float = Field(gt=0)
    type_piece_par_defaut: Literal["seche", "humide"]
    classification: dict[Literal["seche", "humide"], list[str]]
    detection: DetectionDef
    detection_plan: DetectionPlanDef
    valeurs_proposees: ValeursProposeesDef
    rattachement: RattachementCommunDef
    revetements_sol: SolsDef
    comparaison: ComparaisonDef
    visionneuse_3d: Visionneuse3dDef = Visionneuse3dDef()


class Catalogue(BaseModel):
    commun: CommunDef
    lots: dict[str, FichierLot]

    def regle(self, code: str) -> RegleDef:
        for lot in self.lots.values():
            for r in lot.regles:
                if r.code == code:
                    return r
        raise KeyError(code)
