"""Modèle de données (§6 du CDC). Géométries en WKT, coordonnées réelles en mètres."""
from __future__ import annotations

from datetime import datetime

from sqlalchemy import JSON, Boolean, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.db import Base


def _maintenant() -> datetime:
    return datetime.now()


class Projet(Base):
    __tablename__ = "projet"
    id: Mapped[int] = mapped_column(primary_key=True)
    nom: Mapped[str] = mapped_column(String(200))
    adresse: Mapped[str] = mapped_column(String(300), default="")
    phase: Mapped[str] = mapped_column(String(50), default="")
    lots: Mapped[list] = mapped_column(JSON, default=list)
    archive: Mapped[bool] = mapped_column(Boolean, default=False)
    parametres: Mapped[dict] = mapped_column(JSON, default=dict)
    date_creation: Mapped[datetime] = mapped_column(DateTime, default=_maintenant)
    fichiers: Mapped[list[Fichier]] = relationship(back_populates="projet", cascade="all, delete-orphan")


class Fichier(Base):
    __tablename__ = "fichier"
    id: Mapped[int] = mapped_column(primary_key=True)
    projet_id: Mapped[int] = mapped_column(ForeignKey("projet.id", ondelete="CASCADE"), index=True)
    type: Mapped[str] = mapped_column(String(20))  # pdf, dwg, dxf, ifc, image, dpgf, cctp, prix
    nom: Mapped[str] = mapped_column(String(300))
    chemin: Mapped[str] = mapped_column(String(600))
    niveau: Mapped[str] = mapped_column(String(50), default="")
    hash: Mapped[str] = mapped_column(String(64))
    taille: Mapped[int] = mapped_column(Integer, default=0)
    statut: Mapped[str] = mapped_column(String(40), default="importé")
    message: Mapped[str] = mapped_column(Text, default="")
    date_import: Mapped[datetime] = mapped_column(DateTime, default=_maintenant)
    projet: Mapped[Projet] = relationship(back_populates="fichiers")
    pages: Mapped[list[PagePlan]] = relationship(back_populates="fichier", cascade="all, delete-orphan")


class PagePlan(Base):
    """Page d'un PDF, ou niveau (IfcBuildingStorey) d'une maquette IFC."""
    __tablename__ = "page_plan"
    id: Mapped[int] = mapped_column(primary_key=True)
    fichier_id: Mapped[int] = mapped_column(ForeignKey("fichier.id", ondelete="CASCADE"), index=True)
    num_page: Mapped[int] = mapped_column(Integer)
    libelle: Mapped[str] = mapped_column(String(200), default="")
    echelle: Mapped[float | None] = mapped_column(Float, nullable=True)
    matrice_transformation: Mapped[list | None] = mapped_column(JSON, nullable=True)
    largeur: Mapped[float | None] = mapped_column(Float, nullable=True)
    hauteur: Mapped[float | None] = mapped_column(Float, nullable=True)
    statut_detection: Mapped[str] = mapped_column(String(40), default="non lancée")
    infos: Mapped[dict | None] = mapped_column(JSON, nullable=True, default=dict)
    fichier: Mapped[Fichier] = relationship(back_populates="pages")


class Piece(Base):
    __tablename__ = "piece"
    id: Mapped[int] = mapped_column(primary_key=True)
    page_id: Mapped[int] = mapped_column(ForeignKey("page_plan.id", ondelete="CASCADE"), index=True)
    nom: Mapped[str] = mapped_column(String(200), default="")
    numero: Mapped[str] = mapped_column(String(50), default="")
    logement: Mapped[str] = mapped_column(String(100), default="")
    type: Mapped[str | None] = mapped_column(String(20), nullable=True)  # seche, humide
    hsp: Mapped[float | None] = mapped_column(Float, nullable=True)
    geometrie: Mapped[str] = mapped_column(Text)  # WKT polygone, mètres
    confiance: Mapped[str] = mapped_column(String(10), default="vert")  # vert, orange, rouge
    source: Mapped[str] = mapped_column(String(20), default="auto")  # auto, manuel, ifc
    guid: Mapped[str] = mapped_column(String(64), default="")
    attributs: Mapped[dict] = mapped_column(JSON, default=dict)


class Mur(Base):
    __tablename__ = "mur"
    id: Mapped[int] = mapped_column(primary_key=True)
    page_id: Mapped[int] = mapped_column(ForeignKey("page_plan.id", ondelete="CASCADE"), index=True)
    geometrie_axe: Mapped[str] = mapped_column(Text)  # WKT ligne
    emprise: Mapped[str] = mapped_column(Text, default="")  # WKT polygone
    epaisseur: Mapped[float | None] = mapped_column(Float, nullable=True)
    longueur: Mapped[float | None] = mapped_column(Float, nullable=True)
    hauteur: Mapped[float | None] = mapped_column(Float, nullable=True)
    type: Mapped[str] = mapped_column(String(200), default="")
    confiance: Mapped[str] = mapped_column(String(10), default="vert")
    guid: Mapped[str] = mapped_column(String(64), default="")
    attributs: Mapped[dict] = mapped_column(JSON, default=dict)


class Ouverture(Base):
    __tablename__ = "ouverture"
    id: Mapped[int] = mapped_column(primary_key=True)
    page_id: Mapped[int] = mapped_column(ForeignKey("page_plan.id", ondelete="CASCADE"), index=True)
    mur_id: Mapped[int | None] = mapped_column(ForeignKey("mur.id", ondelete="SET NULL"), nullable=True)
    type: Mapped[str] = mapped_column(String(20))  # porte, fenetre
    nom: Mapped[str] = mapped_column(String(200), default="")
    largeur: Mapped[float | None] = mapped_column(Float, nullable=True)
    hauteur: Mapped[float | None] = mapped_column(Float, nullable=True)
    allege: Mapped[float | None] = mapped_column(Float, nullable=True)
    geometrie: Mapped[str] = mapped_column(Text, default="")  # WKT emprise au sol
    confiance: Mapped[str] = mapped_column(String(10), default="vert")
    guid: Mapped[str] = mapped_column(String(64), default="")
    attributs: Mapped[dict | None] = mapped_column(JSON, nullable=True, default=dict)


class PieceOuverture(Base):
    """Lien pièce ↔ ouverture (une porte intérieure borde deux pièces)."""
    __tablename__ = "piece_ouverture"
    piece_id: Mapped[int] = mapped_column(ForeignKey("piece.id", ondelete="CASCADE"), primary_key=True)
    ouverture_id: Mapped[int] = mapped_column(ForeignKey("ouverture.id", ondelete="CASCADE"), primary_key=True)
    contact_m: Mapped[float] = mapped_column(Float, default=0.0)


class ElementIfc(Base):
    """Autres entités IFC lues avec leurs Qto (IfcSlab, IfcCovering…)."""
    __tablename__ = "element_ifc"
    id: Mapped[int] = mapped_column(primary_key=True)
    page_id: Mapped[int] = mapped_column(ForeignKey("page_plan.id", ondelete="CASCADE"), index=True)
    classe: Mapped[str] = mapped_column(String(60))
    nom: Mapped[str] = mapped_column(String(200), default="")
    type: Mapped[str] = mapped_column(String(200), default="")
    guid: Mapped[str] = mapped_column(String(64), default="")
    qto: Mapped[dict] = mapped_column(JSON, default=dict)
    geometrie: Mapped[str] = mapped_column(Text, default="")


class Regle(Base):
    __tablename__ = "regle"
    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(80), unique=True)
    lot: Mapped[str] = mapped_column(String(100))
    ouvrage: Mapped[str] = mapped_column(String(200))
    unite: Mapped[str] = mapped_column(String(10))
    formule: Mapped[str] = mapped_column(String(300))
    deductions_json: Mapped[list] = mapped_column(JSON, default=list)
    definition: Mapped[dict] = mapped_column(JSON, default=dict)


class LigneMetre(Base):
    __tablename__ = "ligne_metre"
    id: Mapped[int] = mapped_column(primary_key=True)
    projet_id: Mapped[int] = mapped_column(ForeignKey("projet.id", ondelete="CASCADE"), index=True)
    regle_id: Mapped[int] = mapped_column(ForeignKey("regle.id"))
    piece_id: Mapped[int | None] = mapped_column(ForeignKey("piece.id", ondelete="SET NULL"), nullable=True)
    ouverture_id: Mapped[int | None] = mapped_column(ForeignKey("ouverture.id", ondelete="SET NULL"), nullable=True)
    mur_id: Mapped[int | None] = mapped_column(ForeignKey("mur.id", ondelete="SET NULL"), nullable=True)
    page_id: Mapped[int | None] = mapped_column(ForeignKey("page_plan.id", ondelete="SET NULL"), nullable=True)
    lot: Mapped[str] = mapped_column(String(100), default="")
    ouvrage: Mapped[str] = mapped_column(String(200), default="")
    unite: Mapped[str] = mapped_column(String(10), default="")
    quantite: Mapped[float] = mapped_column(Float)
    quantite_calculee: Mapped[float | None] = mapped_column(Float, nullable=True)
    formule_detail: Mapped[str] = mapped_column(Text, default="")
    forcee: Mapped[bool] = mapped_column(Boolean, default=False)
    commentaire: Mapped[str] = mapped_column(Text, default="")
    confiance: Mapped[str] = mapped_column(String(10), default="vert")
    article_dpgf_defaut: Mapped[str] = mapped_column(String(50), default="")
    date_calcul: Mapped[datetime] = mapped_column(DateTime, default=_maintenant)


class ArticleDpgf(Base):
    __tablename__ = "article_dpgf"
    id: Mapped[int] = mapped_column(primary_key=True)
    fichier_id: Mapped[int] = mapped_column(ForeignKey("fichier.id", ondelete="CASCADE"))
    code: Mapped[str] = mapped_column(String(50))
    libelle: Mapped[str] = mapped_column(Text)
    unite: Mapped[str] = mapped_column(String(10), default="")
    quantite_client: Mapped[float | None] = mapped_column(Float, nullable=True)
    pu: Mapped[float | None] = mapped_column(Float, nullable=True)
    lot: Mapped[str | None] = mapped_column(String(200), nullable=True, default="")
    chapitre: Mapped[str | None] = mapped_column(String(300), nullable=True, default="")
    ordre: Mapped[int | None] = mapped_column(Integer, nullable=True, default=0)
    ligne_source: Mapped[int | None] = mapped_column(Integer, nullable=True)


class Rattachement(Base):
    __tablename__ = "rattachement"
    ligne_metre_id: Mapped[int] = mapped_column(ForeignKey("ligne_metre.id", ondelete="CASCADE"), primary_key=True)
    article_id: Mapped[int] = mapped_column(ForeignKey("article_dpgf.id", ondelete="CASCADE"), primary_key=True)
    statut: Mapped[str] = mapped_column(String(20), default="proposé")
    score: Mapped[float] = mapped_column(Float, default=0.0)


class RattachementRegle(Base):
    """Décision de rattachement d'un ouvrage (règle) à un article du DPGF ; la table `rattachement` (par ligne de
    métré) en est dérivée à chaque calcul."""
    __tablename__ = "rattachement_regle"
    id: Mapped[int] = mapped_column(primary_key=True)
    projet_id: Mapped[int] = mapped_column(ForeignKey("projet.id", ondelete="CASCADE"), index=True)
    regle_code: Mapped[str] = mapped_column(String(80))
    article_id: Mapped[int | None] = mapped_column(ForeignKey("article_dpgf.id", ondelete="CASCADE"), nullable=True)
    statut: Mapped[str] = mapped_column(String(20), default="proposé")  # proposé, validé, rejeté
    score: Mapped[float] = mapped_column(Float, default=0.0)
    justification: Mapped[str] = mapped_column(Text, default="")
    acteur: Mapped[str] = mapped_column(String(20), default="systeme")
    alternatives: Mapped[list | None] = mapped_column(JSON, nullable=True, default=list)


class AppelLlm(Base):
    """Journal des appels au modèle de langage (coût, cache)."""
    __tablename__ = "appel_llm"
    id: Mapped[int] = mapped_column(primary_key=True)
    projet_id: Mapped[int | None] = mapped_column(ForeignKey("projet.id", ondelete="CASCADE"), nullable=True)
    date: Mapped[datetime] = mapped_column(DateTime, default=_maintenant)
    fournisseur: Mapped[str] = mapped_column(String(30))
    modele: Mapped[str] = mapped_column(String(80), default="")
    empreinte: Mapped[str] = mapped_column(String(64), default="")
    depuis_cache: Mapped[bool] = mapped_column(Boolean, default=False)
    jetons_entree: Mapped[int] = mapped_column(Integer, default=0)
    jetons_sortie: Mapped[int] = mapped_column(Integer, default=0)
    jetons_cache_lus: Mapped[int] = mapped_column(Integer, default=0)
    duree_s: Mapped[float] = mapped_column(Float, default=0.0)
    arret: Mapped[str] = mapped_column(String(30), default="")


class MessageAssistant(Base):
    """Conversation avec l'assistant (affichage et reprise du dialogue)."""
    __tablename__ = "message_assistant"
    id: Mapped[int] = mapped_column(primary_key=True)
    projet_id: Mapped[int] = mapped_column(ForeignKey("projet.id", ondelete="CASCADE"), index=True)
    date: Mapped[datetime] = mapped_column(DateTime, default=_maintenant)
    role: Mapped[str] = mapped_column(String(20))  # utilisateur, assistant, outil
    contenu: Mapped[str] = mapped_column(Text)
    details: Mapped[dict | None] = mapped_column(JSON, nullable=True, default=dict)


class Prix(Base):
    __tablename__ = "prix"
    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(50))
    libelle: Mapped[str] = mapped_column(Text)
    unite: Mapped[str] = mapped_column(String(10))
    pu: Mapped[float] = mapped_column(Float)
    source: Mapped[str] = mapped_column(String(200), default="")


class PrixSaisi(Base):
    """PU saisi par l'utilisateur pour un article du projet : prioritaire sur la bibliothèque et le DPGF."""
    __tablename__ = "prix_saisi"
    id: Mapped[int] = mapped_column(primary_key=True)
    projet_id: Mapped[int] = mapped_column(ForeignKey("projet.id", ondelete="CASCADE"), index=True)
    article: Mapped[str] = mapped_column(String(50), default="")
    ouvrage: Mapped[str] = mapped_column(Text, default="")
    pu: Mapped[float] = mapped_column(Float)
    date: Mapped[datetime] = mapped_column(DateTime, default=_maintenant)


class QuestionAssistant(Base):
    __tablename__ = "question_assistant"
    id: Mapped[int] = mapped_column(primary_key=True)
    projet_id: Mapped[int] = mapped_column(ForeignKey("projet.id", ondelete="CASCADE"), index=True)
    objet: Mapped[str] = mapped_column(String(100))  # ex. "piece:12:hsp"
    question: Mapped[str] = mapped_column(Text)
    valeur_proposee: Mapped[str | None] = mapped_column(String(200), nullable=True)
    valeur_retenue: Mapped[str | None] = mapped_column(String(200), nullable=True)
    statut: Mapped[str] = mapped_column(String(20), default="ouverte")  # ouverte, répondue
    date_creation: Mapped[datetime] = mapped_column(DateTime, default=_maintenant)


class Journal(Base):
    __tablename__ = "journal"
    id: Mapped[int] = mapped_column(primary_key=True)
    projet_id: Mapped[int | None] = mapped_column(ForeignKey("projet.id", ondelete="CASCADE"), nullable=True, index=True)
    date: Mapped[datetime] = mapped_column(DateTime, default=_maintenant)
    acteur: Mapped[str] = mapped_column(String(20))  # utilisateur, assistant, systeme
    action: Mapped[str] = mapped_column(String(200))
    avant: Mapped[str | None] = mapped_column(Text, nullable=True)
    apres: Mapped[str | None] = mapped_column(Text, nullable=True)


class Edition(Base):
    """Modification manuelle du plan, annulable : état avant/après de chaque objet touché."""
    __tablename__ = "edition"
    id: Mapped[int] = mapped_column(primary_key=True)
    projet_id: Mapped[int] = mapped_column(ForeignKey("projet.id", ondelete="CASCADE"), index=True)
    date: Mapped[datetime] = mapped_column(DateTime, default=_maintenant)
    libelle: Mapped[str] = mapped_column(String(300))
    pages: Mapped[list] = mapped_column(JSON, default=list)
    operations: Mapped[list] = mapped_column(JSON, default=list)  # [{type, id, avant, apres}]
    annulee: Mapped[bool] = mapped_column(Boolean, default=False)
