"""Lecture d'un DPGF (Excel ou CSV) et reconnaissance de sa structure : lot, chapitre, article, unité, quantité, PU.

Les DPGF varient beaucoup : la ligne d'en-tête est cherchée par mots-clés (éventuellement sur deux lignes), les
colonnes peuvent être dans n'importe quel ordre, les descriptions longues continuent sur les lignes suivantes, les
chapitres peuvent être codés (09.2) ou seulement en gras/majuscules, les sous-totaux sont ignorés.
"""
from __future__ import annotations

import csv
import io
import re
from dataclasses import dataclass, field
from pathlib import Path

import openpyxl

from app.detection.classification import normaliser

ROLES = {
    "code": ["n", "no", "num", "numero", "code", "repere", "article", "n article", "ref", "reference", "poste", "art"],
    "designation": ["designation", "libelle", "description", "designation des ouvrages", "nature des ouvrages",
                    "ouvrage", "ouvrages", "intitule"],
    "unite": ["u", "unite", "unites", "un", "unit"],
    "quantite": ["qte", "quantite", "quantites", "qt", "q", "qte dpgf", "quantite dpgf"],
    "pu": ["pu", "p u", "pu ht", "p u ht", "prix unitaire", "prix unitaire ht", "prix u"],
    "montant": ["montant", "montant ht", "total", "total ht", "prix total", "prix total ht"],
}
UNITES = {
    "m2": "m2", "m 2": "m2", "m²": "m2", "mc": "m2", "m3": "m3", "m 3": "m3", "m³": "m3",
    "ml": "ml", "m l": "ml", "mlin": "ml", "m": "m",
    "u": "U", "un": "U", "unite": "U", "pce": "U", "pc": "U", "nb": "U", "no": "U",
    "ens": "ens", "ensemble": "ens", "ft": "ens", "f": "ens", "forfait": "ens",
    "kg": "kg", "h": "h", "j": "j", "t": "t",
}
_RE_TOTAL = re.compile(r"^(sous[ -]?total|total|report|montant total|a reporter)\b")
_RE_LOT = re.compile(r"^lot\b")


class ErreurDpgf(ValueError):
    pass


@dataclass
class ArticleLu:
    code: str
    libelle: str
    unite: str
    quantite: float | None
    pu: float | None
    lot: str
    chapitre: str
    ordre: int
    ligne: int


@dataclass
class ResultatDpgf:
    articles: list[ArticleLu]
    colonnes: dict[str, int]
    ligne_entete: int
    avertissements: list[str] = field(default_factory=list)


def normaliser_unite(brut: str) -> str:
    if brut is None:
        return ""
    t = str(brut).strip().lower().replace("²", "2").replace("³", "3")
    t = re.sub(r"[.\s]+", " ", t).strip()
    if t in UNITES:
        return UNITES[t]
    compact = t.replace(" ", "")
    return UNITES.get(compact, str(brut).strip())


def _nombre(v) -> float | None:
    if v is None or v == "":
        return None
    if isinstance(v, (int, float)):
        return float(v)
    t = str(v).strip().replace(" ", "").replace("\xa0", "").replace(" ", "")
    if normaliser(t) in {"pm", "p m", "pour memoire"}:
        return None
    t = t.replace(",", ".")
    try:
        return float(t)
    except ValueError:
        return None


def _lire_lignes(chemin: Path) -> list[list[tuple[object, bool]]]:
    """Lignes de cellules (valeur, gras)."""
    if chemin.suffix.lower() == ".csv":
        brut = chemin.read_bytes()
        for encodage in ("utf-8-sig", "cp1252"):
            try:
                texte = brut.decode(encodage)
                break
            except UnicodeDecodeError:
                continue
        echantillon = texte[:4000]
        separateur = max([";", ",", "\t"], key=echantillon.count)
        return [[(c, False) for c in row] for row in csv.reader(io.StringIO(texte), delimiter=separateur)]
    try:
        wb = openpyxl.load_workbook(chemin, data_only=True)
    except Exception as exc:
        raise ErreurDpgf(f"Classeur illisible : {exc}") from exc
    # feuille la plus remplie (un DPGF a souvent une page de garde)
    ws = max(wb.worksheets, key=lambda w: w.max_row * w.max_column)
    return [[(c.value, bool(c.font and c.font.bold)) for c in row] for row in ws.iter_rows()]


def _role(texte: str) -> str | None:
    n = normaliser(texte)
    for role, mots in ROLES.items():
        if n in mots:
            return role
    for role in ("designation", "quantite", "pu", "montant"):
        if any(n.startswith(m) for m in ROLES[role] if len(m) > 3):
            return role
    return None


def _entete(lignes) -> tuple[int, dict[str, int]]:
    for i in range(min(len(lignes), 60)):
        if all(v in (None, "") for v, _ in lignes[i]):
            continue  # une ligne vide ne commence pas un en-tête
        retenu = None
        for hauteur in (1, 2):
            if i + hauteur > len(lignes):
                continue
            largeur = max(len(lignes[j]) for j in range(i, i + hauteur))
            colonnes: dict[str, int] = {}
            for c in range(largeur):
                texte = " ".join(str(lignes[j][c][0]) for j in range(i, i + hauteur)
                                 if c < len(lignes[j]) and lignes[j][c][0] not in (None, ""))
                role = _role(texte) if texte else None
                if role and role not in colonnes:
                    colonnes[role] = c
            if {"designation", "unite"} <= colonnes.keys() and ({"quantite", "pu", "montant"} & colonnes.keys()):
                if retenu is None or len(colonnes) > len(retenu[1]):  # en-tête sur deux lignes plus complet
                    retenu = (i + hauteur - 1, colonnes)
        if retenu:
            return retenu
    raise ErreurDpgf("Ligne d'en-tête introuvable : il faut au moins les colonnes « Désignation » et « Unité » "
                     "(et « Quantité » ou « PU »)")


def _cellule(ligne, col: int | None):
    if col is None or col >= len(ligne):
        return None, False
    return ligne[col]


def lire_dpgf(chemin: Path) -> ResultatDpgf:
    lignes = _lire_lignes(Path(chemin))
    entete, col = _entete(lignes)
    articles: list[ArticleLu] = []
    lot, chapitre = "", ""
    dernier_article: ArticleLu | None = None
    avertissements = []
    for i in range(entete + 1, len(lignes)):
        ligne = lignes[i]
        lib, gras = _cellule(ligne, col["designation"])
        lib = "" if lib is None else str(lib).strip()
        code_v, _ = _cellule(ligne, col.get("code"))
        code = "" if code_v is None else str(code_v).strip()
        if isinstance(code_v, float) and code_v.is_integer():
            code = str(int(code_v))
        unite_v, _ = _cellule(ligne, col["unite"])
        unite = normaliser_unite(unite_v) if unite_v not in (None, "") else ""
        if not lib and not code:
            dernier_article = None if not any(v not in (None, "") for v, _ in ligne) else dernier_article
            continue
        n = normaliser(lib)
        if _RE_TOTAL.match(n):
            dernier_article = None
            continue
        if unite:
            q, _ = _cellule(ligne, col.get("quantite"))
            pu, _ = _cellule(ligne, col.get("pu"))
            a = ArticleLu(code or f"L{i + 1}", lib, unite, _nombre(q), _nombre(pu), lot, chapitre, len(articles) + 1,
                          i + 1)
            if not code:
                avertissements.append(f"Ligne {i + 1} : article sans numéro, repère L{i + 1} attribué")
            articles.append(a)
            dernier_article = a
            continue
        # Sans unité : lot, chapitre ou suite de la description de l'article précédent
        majuscules = lib.upper() == lib and any(ch.isalpha() for ch in lib)
        if _RE_LOT.match(n) or (code and "." not in code and not code.isalpha() and len(code) <= 3 and majuscules):
            lot = f"{code} {lib}".strip() if code and not lib.startswith(code) else lib
            chapitre, dernier_article = "", None
        elif code or gras or majuscules:
            chapitre = f"{code} {lib}".strip()
            dernier_article = None
        elif dernier_article is not None:
            dernier_article.libelle = f"{dernier_article.libelle} {lib}".strip()
        else:
            chapitre = lib
    if not articles:
        raise ErreurDpgf("Aucun article reconnu (aucune ligne avec une unité sous l'en-tête)")
    return ResultatDpgf(articles, col, entete + 1, avertissements)
