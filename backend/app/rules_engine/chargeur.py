"""Chargement des règles YAML (un fichier par lot + commun.yaml)."""
from __future__ import annotations

from pathlib import Path

import yaml
from pydantic import ValidationError

from app.rules_engine.formule import ErreurFormule
from app.rules_engine.schemas import Catalogue, CommunDef, FichierLot

FICHIER_COMMUN = "commun.yaml"


class ErreurRegles(ValueError):
    pass


def _lire(chemin: Path) -> dict:
    try:
        donnees = yaml.safe_load(chemin.read_text(encoding="utf-8"))
    except yaml.YAMLError as exc:
        raise ErreurRegles(f"{chemin.name} : YAML invalide ({exc})") from exc
    if not isinstance(donnees, dict):
        raise ErreurRegles(f"{chemin.name} : le fichier doit contenir un dictionnaire")
    return donnees


def charger_fichier_lot(chemin: Path) -> FichierLot:
    donnees = _lire(chemin)
    try:
        lot = FichierLot.model_validate(donnees)
    except (ValidationError, ErreurFormule) as exc:
        raise ErreurRegles(f"{chemin.name} : {exc}") from exc
    for r in lot.regles:
        r.lot = lot.lot
    return lot


def charger_dossier(dossier: Path) -> Catalogue:
    if not dossier.is_dir():
        raise ErreurRegles(f"Dossier de règles introuvable : {dossier}")
    commun_path = dossier / FICHIER_COMMUN
    if not commun_path.exists():
        raise ErreurRegles(f"{FICHIER_COMMUN} manquant dans {dossier}")
    try:
        commun = CommunDef.model_validate(_lire(commun_path))
    except ValidationError as exc:
        raise ErreurRegles(f"{FICHIER_COMMUN} : {exc}") from exc
    lots = {p.stem: charger_fichier_lot(p) for p in sorted(dossier.glob("*.yaml")) if p.name != FICHIER_COMMUN}
    codes = [r.code for lot in lots.values() for r in lot.regles]
    doublons = {c for c in codes if codes.count(c) > 1}
    if doublons:
        raise ErreurRegles(f"Codes de règle en double : {', '.join(sorted(doublons))}")
    return Catalogue(commun=commun, lots=lots)
