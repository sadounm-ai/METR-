"""Chiffrage (EF-53) et comparaison avec le DPGF du client (EF-54).

PU d'un article, dans l'ordre : saisi par l'utilisateur > bibliothèque de prix (même code et unité compatible,
sinon libellé jugé comparable par le score de rattachement) > PU du DPGF validé. Sans PU : « manquant », jamais
inventé. Les articles sont les mêmes que ceux du récapitulatif Excel (code et libellé du DPGF quand le rattachement
est validé).
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.journal import journaliser
from app.dpgf.rattachement import ArticleCandidat, _mots, _unites_compatibles, scorer
from app.dpgf.service import REJETE, articles_du_projet, articles_valides
from app.exports.donnees import rassembler
from app.importers.dpgf.lecteur import lire_dpgf
from app.models import Fichier, Prix, PrixSaisi, RattachementRegle
from app.rules_engine.schemas import Catalogue, RegleDef


# --- bibliothèque -----------------------------------------------------------------------------------------------
def importer_bibliotheque(s: Session, fichier: Fichier) -> dict:
    """Lit une bibliothèque de prix (Excel/CSV, même lecteur que les DPGF). Réimporter un fichier du même nom
    remplace ses prix. La bibliothèque est commune à tous les projets de l'utilisateur."""
    res = lire_dpgf(Path(fichier.chemin))
    s.execute(delete(Prix).where(Prix.source == fichier.nom))
    nb, sans_pu = 0, 0
    for a in res.articles:
        if a.pu is None:
            sans_pu += 1
            continue
        s.add(Prix(code=a.code, libelle=a.libelle, unite=a.unite, pu=a.pu, source=fichier.nom))
        nb += 1
    s.flush()
    return {"prix": nb, "sans_pu": sans_pu}


def arrondi_montant(x: float) -> float:
    """Arrondi au centime comme Excel (ROUND : demi au-dessus, sur 15 chiffres significatifs)."""
    return float(Decimal(f"{x:.15g}").quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


# --- chiffrage --------------------------------------------------------------------------------------------------
@dataclass
class LigneChiffrage:
    lot: str
    chapitre: str
    article: str
    ouvrage: str
    unite: str
    quantite: float
    pu: float | None = None
    source_pu: str = "manquant"
    detail_pu: str = "aucun prix trouvé : à saisir"
    montant: float | None = None
    regles: list[str] = field(default_factory=list)


def _agreger(s: Session, projet_id: int, catalogue: Catalogue) -> tuple[list[LigneChiffrage], dict[str, RegleDef]]:
    d = rassembler(s, projet_id, catalogue)
    valides = articles_valides(s, projet_id)
    lignes: dict[tuple, LigneChiffrage] = {}
    regles: dict[str, RegleDef] = {}
    for l in d.lignes:
        cle = (l.lot, l.article, l.ouvrage, l.unite)
        a = valides.get(l.regle_code)
        chapitre = (a.chapitre or a.lot or l.lot) if a is not None else l.lot
        lc = lignes.setdefault(cle, LigneChiffrage(l.lot, chapitre, l.article, l.ouvrage, l.unite, 0.0))
        lc.quantite += l.quantite
        if l.regle_code not in lc.regles:
            lc.regles.append(l.regle_code)
        if l.regle is not None:
            regles[l.regle_code] = l.regle
    return sorted(lignes.values(), key=lambda x: (x.lot, x.chapitre, x.article, x.ouvrage)), regles


def _prix_bibliotheque(lc: LigneChiffrage, regle: RegleDef | None, biblio: list[Prix], catalogue: Catalogue):
    meme_code = [p for p in biblio if lc.article and p.code == lc.article and _unites_compatibles(p.unite, lc.unite)]
    if meme_code:
        p = meme_code[0]
        return p.pu, f"bibliothèque « {p.source} », code {p.code} : {p.libelle}"
    if regle is None:
        return None
    voc = catalogue.commun.rattachement
    # Un prix n'est repris que si son libellé partage au moins un mot significatif avec l'ouvrage : le score seul
    # (unité + support non déclaré) suffirait à apparier « Fenêtres » et « Cloison plâtre », tous deux en m².
    mots = _mots(regle.ouvrage + " " + lc.ouvrage + " " + " ".join(regle.rattachement.mots_cles), set(voc.mots_vides))
    notes = [(scorer(regle, ArticleCandidat(p.id, p.code, p.libelle, p.unite), voc), p) for p in biblio
             if mots & _mots(p.libelle, set(voc.mots_vides))]
    notes = [(e, p) for e, p in notes if e.score >= voc.seuil_proposition]
    if not notes:
        return None
    e, p = max(notes, key=lambda x: (x[0].score, -x[1].id))
    return p.pu, f"bibliothèque « {p.source} », {p.code} : {p.libelle} (libellé comparable, score {e.score:.2f})"


def chiffrer(s: Session, projet_id: int, catalogue: Catalogue) -> dict:
    lignes, regles = _agreger(s, projet_id, catalogue)
    saisis = {(p.article, p.ouvrage): p.pu for p in s.scalars(select(PrixSaisi).where(PrixSaisi.projet_id == projet_id))}
    biblio = list(s.scalars(select(Prix).order_by(Prix.id)))
    valides = articles_valides(s, projet_id)
    for lc in lignes:
        if (lc.article, lc.ouvrage) in saisis:
            lc.pu, lc.source_pu, lc.detail_pu = saisis[(lc.article, lc.ouvrage)], "saisi", "PU saisi par l'utilisateur"
        elif (trouve := _prix_bibliotheque(lc, regles.get(lc.regles[0]), biblio, catalogue)) is not None:
            lc.pu, lc.detail_pu = trouve
            lc.source_pu = "bibliothèque"
        else:
            a = next((valides[c] for c in lc.regles if c in valides and valides[c].pu is not None), None)
            if a is not None:
                lc.pu, lc.source_pu, lc.detail_pu = a.pu, "DPGF", f"PU du DPGF, article {a.code}"
        if lc.pu is not None:
            lc.montant = arrondi_montant(lc.quantite * lc.pu)
    chapitres: dict[tuple[str, str], float] = {}
    lots: dict[str, float] = {}
    for lc in lignes:
        chapitres[(lc.lot, lc.chapitre)] = chapitres.get((lc.lot, lc.chapitre), 0.0) + (lc.montant or 0.0)
        lots[lc.lot] = lots.get(lc.lot, 0.0) + (lc.montant or 0.0)
    return {
        "lignes": [asdict(lc) for lc in lignes],
        "chapitres": [{"lot": l, "chapitre": c, "montant": round(m, 2)} for (l, c), m in chapitres.items()],
        "lots": [{"lot": l, "montant": round(m, 2)} for l, m in lots.items()],
        "total_ht": round(sum(lc.montant or 0.0 for lc in lignes), 2),
        "pu_manquants": [lc.ouvrage for lc in lignes if lc.pu is None],
    }


def saisir_pu(s: Session, projet_id: int, article: str, ouvrage: str, pu: float | None,
              acteur: str = "utilisateur") -> None:
    if pu is not None and pu < 0:
        raise ValueError("Le PU doit être positif ou nul")
    existant = s.scalars(select(PrixSaisi).where(PrixSaisi.projet_id == projet_id, PrixSaisi.article == article,
                                                 PrixSaisi.ouvrage == ouvrage)).first()
    avant = {"pu": existant.pu if existant else None}
    if pu is None:
        if existant is not None:
            s.delete(existant)
    elif existant is not None:
        existant.pu = pu
    else:
        s.add(PrixSaisi(projet_id=projet_id, article=article, ouvrage=ouvrage, pu=pu))
    journaliser(s, acteur=acteur, action=f"saisie du prix « {article} {ouvrage} »", projet_id=projet_id,
                avant=avant, apres={"pu": pu})
    s.commit()


def pu_par_article(s: Session, projet_id: int, catalogue: Catalogue) -> dict[tuple[str, str], float]:
    """PU retenus, pour le récapitulatif Excel (clé : article, désignation)."""
    return {(l["article"], l["ouvrage"]): l["pu"] for l in chiffrer(s, projet_id, catalogue)["lignes"]
            if l["pu"] is not None}


# --- comparaison DPGF -------------------------------------------------------------------------------------------
def comparer(s: Session, projet_id: int, catalogue: Catalogue) -> dict:
    """Quantité du DPGF client / quantité métrée par article ; écart signalé au-delà du seuil de commun.yaml.
    Seuls les rattachements validés comptent (une proposition n'engage pas la comparaison)."""
    seuil = catalogue.commun.comparaison.seuil_ecart_pct
    lignes, _ = _agreger(s, projet_id, catalogue)
    valides = articles_valides(s, projet_id)
    proposes = {r.regle_code for r in s.scalars(select(RattachementRegle).where(
        RattachementRegle.projet_id == projet_id, RattachementRegle.article_id.is_not(None),
        RattachementRegle.statut != REJETE)) if r.regle_code not in valides}
    metre_par_article: dict[int, float] = {}
    sans_article = []
    for lc in lignes:
        ids = {valides[c].id for c in lc.regles if c in valides}
        if ids:
            for i in ids:
                metre_par_article[i] = metre_par_article.get(i, 0.0) + lc.quantite
        else:
            sans_article.append(lc)
    out = []
    for a in articles_du_projet(s, projet_id):
        q = metre_par_article.get(a.id)
        ligne = {"article": a.code, "ouvrage": a.libelle, "unite": a.unite, "chapitre": a.chapitre or "",
                 "quantite_dpgf": a.quantite_client, "quantite_metre": q, "ecart": None, "ecart_pct": None,
                 "hors_seuil": False}
        if q is None:
            ligne["statut"] = "non métré"
        elif not a.quantite_client:
            ligne["statut"] = "quantité DPGF non renseignée"
        else:
            ecart = q - a.quantite_client
            pct = 100 * ecart / a.quantite_client
            ligne |= {"ecart": round(ecart, 4), "ecart_pct": round(pct, 2), "hors_seuil": abs(pct) > seuil,
                      "statut": "écart hors seuil" if abs(pct) > seuil else "conforme"}
        out.append(ligne)
    for lc in sans_article:
        out.append({"article": "", "ouvrage": lc.ouvrage, "unite": lc.unite, "chapitre": lc.lot,
                    "quantite_dpgf": None, "quantite_metre": lc.quantite, "ecart": None, "ecart_pct": None,
                    "hors_seuil": False,
                    "statut": "rattachement proposé, à valider" if set(lc.regles) & proposes else "absent du DPGF"})
    return {"seuil_pct": seuil, "lignes": out, "hors_seuil": sum(1 for l in out if l["hors_seuil"])}
