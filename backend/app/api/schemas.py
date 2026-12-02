from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class ProjetIn(BaseModel):
    nom: str = Field(min_length=1, max_length=200)
    adresse: str = ""
    phase: str = ""
    lots: list[str] = Field(default_factory=list)


class ProjetMaj(BaseModel):
    nom: str | None = None
    adresse: str | None = None
    phase: str | None = None
    lots: list[str] | None = None


class ProjetOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    nom: str
    adresse: str
    phase: str
    lots: list[str]
    archive: bool
    date_creation: datetime


class PageOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    num_page: int
    libelle: str
    largeur: float | None
    hauteur: float | None
    statut_detection: str
    echelle: float | None = None
    infos: dict | None = None


class FichierOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    projet_id: int
    type: str
    nom: str
    niveau: str
    hash: str
    taille: int
    statut: str
    message: str
    date_import: datetime
    pages: list[PageOut] = []


class FichierMaj(BaseModel):
    niveau: str | None = None


class RefusImport(BaseModel):
    nom: str
    message: str


class ResultatImport(BaseModel):
    importes: list[FichierOut]
    refuses: list[RefusImport]


class LigneOut(BaseModel):
    id: int
    lot: str
    ouvrage: str
    unite: str
    quantite: float
    quantite_calculee: float | None
    formule_detail: str
    forcee: bool
    commentaire: str
    confiance: str
    article_dpgf_defaut: str
    article_dpgf: str = ""
    regle_code: str
    piece_id: int | None
    piece_nom: str
    piece_numero: str
    logement: str
    niveau: str
    ouverture_id: int | None
    page_id: int | None
    source: str
    mur_id: int | None = None


class LigneForcage(BaseModel):
    quantite: float | None = Field(default=None, description="None = revenir à la quantité calculée")
    commentaire: str = ""


class QuestionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    objet: str
    question: str
    valeur_proposee: str | None
    valeur_retenue: str | None
    statut: str


class Reponse(BaseModel):
    valeur: str = Field(min_length=1)
    relancer_calcul: bool = True


class JournalOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    date: datetime
    acteur: str
    action: str
    avant: str | None
    apres: str | None


class Calage(BaseModel):
    echelle: float | None = Field(default=None, gt=0, description="Dénominateur : 50 pour 1/50")
    p1: tuple[float, float] | None = Field(default=None, description="Point 1 en points PDF")
    p2: tuple[float, float] | None = None
    distance_m: float | None = Field(default=None, gt=0, description="Distance réelle entre p1 et p2")
