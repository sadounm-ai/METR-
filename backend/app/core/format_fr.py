"""Formatage français : virgule décimale, unités du métré."""
from __future__ import annotations

UNITES = {"m": "m", "m2": "m²", "m3": "m³", "ml": "ml", "u": "U", "U": "U", "m²": "m²", "m³": "m³"}


def unite_affichee(unite: str) -> str:
    return UNITES.get(unite, unite)


def nombre_fr(valeur: float, decimales: int = 2) -> str:
    texte = f"{valeur:,.{decimales}f}"
    return texte.replace(",", "\u202f").replace(".", ",")


def quantite_fr(valeur: float, unite: str, decimales: int = 2) -> str:
    return f"{nombre_fr(valeur, decimales)} {unite_affichee(unite)}"
