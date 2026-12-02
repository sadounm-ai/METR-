"""Classement pièce sèche / humide par mots-clés (liste dans rules/commun.yaml)."""
from __future__ import annotations

import re
import unicodedata


def normaliser(texte: str) -> str:
    sans_accents = unicodedata.normalize("NFKD", texte).encode("ascii", "ignore").decode()
    return " ".join(re.sub(r"[^a-z0-9]+", " ", sans_accents.lower()).split())


def classer_piece(nom: str, classification: dict[str, list[str]]) -> str | None:
    """Renvoie 'seche', 'humide' ou None si aucun ou plusieurs types correspondent (→ question)."""
    cible = f" {normaliser(nom)} "
    trouves = {t for t, mots in classification.items()
               if any(f" {normaliser(m)} " in cible for m in mots if normaliser(m))}
    return trouves.pop() if len(trouves) == 1 else None
