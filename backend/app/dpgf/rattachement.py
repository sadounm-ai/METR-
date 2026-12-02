"""Proposition de rattachement d'un ouvrage métré (règle YAML) aux articles d'un DPGF.

Score explicable sur 4 critères pondérés (rules/commun.yaml, rubrique `rattachement`) :
- support (murs, plafonds, portes…) : l'article doit viser le même support que la règle ;
- type de pièce (sèche / humide) : un article réservé à l'autre type est exclu ;
- unité compatible ;
- part des mots du libellé de la règle présents dans celui de l'article.
Un critère éliminatoire met le score à 0. La proposition n'est jamais validée automatiquement.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

from app.detection.classification import normaliser
from app.rules_engine.schemas import RattachementCommunDef, RegleDef

EQUIVALENCES_UNITES = [{"m2"}, {"m", "ml"}, {"m3"}, {"U"}, {"ens"}]


@dataclass
class ArticleCandidat:
    id: int
    code: str
    libelle: str
    unite: str
    chapitre: str = ""


@dataclass
class Evaluation:
    article: ArticleCandidat
    score: float
    justification: str


def _motif(expression: str) -> re.Pattern:
    mots = normaliser(expression).split()
    return re.compile(r"\b" + r"\s+".join(re.escape(m) + r"[sx]?" for m in mots) + r"\b")


_cache_motifs: dict[str, re.Pattern] = {}


def _trouve(texte: str, expressions: list[str]) -> bool:
    for e in expressions:
        if e not in _cache_motifs:
            _cache_motifs[e] = _motif(e)
        if _cache_motifs[e].search(texte):
            return True
    return False


def _categories(texte: str, vocabulaire: dict[str, list[str]]) -> set[str]:
    return {cle for cle, mots in vocabulaire.items() if _trouve(texte, mots)}


def _mots(texte: str, vides: set[str]) -> set[str]:
    return {m.rstrip("sx") if len(m) > 3 else m for m in normaliser(texte).split() if m not in vides}


def _unites_compatibles(a: str, b: str) -> bool:
    return a == b or any(a in g and b in g for g in EQUIVALENCES_UNITES)


def scorer(regle: RegleDef, article: ArticleCandidat, voc: RattachementCommunDef) -> Evaluation:
    libelle = normaliser(article.libelle)
    p = voc.poids
    supports = _categories(libelle, voc.supports) or _categories(normaliser(article.chapitre), voc.supports)
    types = _categories(libelle, voc.types_piece)
    cible = regle.rattachement
    motifs = []

    if not article.unite:
        c_unite, motifs = 0.5, ["unité absente"]
    elif _unites_compatibles(regle.unite, article.unite):
        c_unite, motifs = 1.0, [f"unité {article.unite} ✓"]
    else:
        return Evaluation(article, 0.0, f"unité {article.unite} ≠ {regle.unite} ✗")

    if cible.support is None:
        c_support = 0.5
    elif cible.support in supports:
        c_support = 1.0
        motifs.append(f"{cible.support} ✓")
    elif supports:
        return Evaluation(article, 0.0, f"vise {', '.join(sorted(supports))}, pas {cible.support} ✗")
    else:
        c_support = 0.0
        motifs.append("support non précisé")

    autre = {"seche": "humide", "humide": "seche"}
    if cible.type_piece is None:
        c_type = 1.0 if not types else 0.5
    elif types == {cible.type_piece}:
        c_type = 1.0
        motifs.append(f"pièces {'sèches' if cible.type_piece == 'seche' else 'humides'} ✓")
    elif types == {autre[cible.type_piece]}:
        return Evaluation(article, 0.0, f"réservé aux pièces {'sèches' if types == {'seche'} else 'humides'} ✗")
    else:
        c_type = 0.5
        motifs.append("type de pièce non distingué" if not types else "pièces sèches et humides")

    vides = set(voc.mots_vides)
    mots_regle = _mots(regle.ouvrage + " " + " ".join(cible.mots_cles), vides)
    communs = mots_regle & _mots(article.libelle, vides)
    c_texte = len(communs) / len(mots_regle) if mots_regle else 0.0
    motifs.append(f"libellé {round(100 * c_texte)} % commun")
    if cible.support is None and not communs:
        # sans support déclaré, l'unité seule ne suffit pas : il faut au moins un mot en commun
        return Evaluation(article, 0.0, "aucun mot commun et support non déclaré ✗")

    score = p["support"] * c_support + p["type_piece"] * c_type + p["unite"] * c_unite + p["texte"] * c_texte
    return Evaluation(article, round(score, 4), " · ".join(motifs))


def proposer(regles: list[RegleDef], articles: list[ArticleCandidat], voc: RattachementCommunDef,
             nb_alternatives: int = 3) -> dict[str, list[Evaluation]]:
    """Pour chaque règle : évaluations au-dessus du seuil, la meilleure d'abord (liste vide = rien à proposer)."""
    resultat = {}
    for r in regles:
        notes = [e for e in (scorer(r, a, voc) for a in articles) if e.score >= voc.seuil_proposition]
        notes.sort(key=lambda e: (-e.score, e.article.code))
        resultat[r.code] = notes[: nb_alternatives + 1]
    return resultat
