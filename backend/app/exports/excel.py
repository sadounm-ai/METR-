"""Export Excel du métré avec formules actives (EF-60).

Onglet « Détail » organisé par pièce : les dimensions de la pièce sont sur sa ligne d'en-tête, chaque quantité les
reprend par formule et applique la formule YAML de sa règle traduite en formule Excel ; chaque vide est une sous-ligne
dont la déduction dépend du seuil en formule. Onglet « Récapitulatif DPGF » : SOMME.SI.ENS sur le détail.
Modifier une dimension, une HSP ou une quantité forcée dans le détail recalcule tout le classeur.
"""
from __future__ import annotations

import ast
from pathlib import Path

from openpyxl import Workbook
from openpyxl.formatting.rule import FormulaRule
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from app.core.format_fr import unite_affichee
from app.exports.donnees import DonneesMetre, GroupePiece, LigneExport
from app.rules_engine.formule import _analyser

FEUILLE_DETAIL = "Détail"
FEUILLE_RECAP = "Récapitulatif DPGF"
COLONNES = [  # (lettre, titre, largeur)
    ("A", "N°", 7), ("B", "Niveau", 10), ("C", "Logement", 12), ("D", "Pièce", 22), ("E", "Article", 10),
    ("F", "Désignation", 46), ("G", "U", 5), ("H", "Surface", 10), ("I", "Périmètre", 10), ("J", "HSP", 8),
    ("K", "Largeur", 9), ("L", "Hauteur", 9), ("M", "Qté brute", 11), ("N", "Déductions", 11),
    ("O", "Qté calculée", 12), ("P", "Qté forcée", 11), ("Q", "Qté retenue", 12), ("R", "Commentaire", 28),
    ("S", "Confiance", 10), ("T", "Source", 32), ("U", "Règle", 26), ("V", "Détail du calcul (moteur)", 70),
    ("W", "Surface brute", 11),
]
LIGNE_TITRES = 6
NOMBRE = '#,##0.00'
GRAS = Font(bold=True)
FOND_PIECE = PatternFill("solid", fgColor="E2EEE9")
FOND_TITRE = PatternFill("solid", fgColor="2C5D4F")
FOND_SAISIE = PatternFill("solid", fgColor="FFF4D6")
FOND_LOT = PatternFill("solid", fgColor="D9E2DD")
BORD = Border(bottom=Side(style="thin", color="D9DDD6"))
CONFIANCE = {"vert": "fiable", "orange": "à vérifier", "rouge": "supposée"}
_OPS = {ast.Add: "+", ast.Sub: "-", ast.Mult: "*", ast.Div: "/", ast.Pow: "^"}
_FONCTIONS = {"min": "MIN", "max": "MAX", "abs": "ABS", "round": "ROUND"}


def formule_excel(formule: str, refs: dict[str, str]) -> str:
    """Traduit une formule de règle YAML en expression Excel (références de cellules)."""
    arbre = _analyser(formule)

    def tr(n) -> str:
        if isinstance(n, ast.Expression):
            return tr(n.body)
        if isinstance(n, ast.Constant):
            return repr(float(n.value)) if isinstance(n.value, float) else str(n.value)
        if isinstance(n, ast.Name):
            return refs[n.id]
        if isinstance(n, ast.BinOp):
            return f"({tr(n.left)}{_OPS[type(n.op)]}{tr(n.right)})"
        if isinstance(n, ast.UnaryOp):
            return f"(-{tr(n.operand)})" if isinstance(n.op, ast.USub) else tr(n.operand)
        if isinstance(n, ast.Call):
            return f"{_FONCTIONS[n.func.id]}({','.join(tr(a) for a in n.args)})"
        raise ValueError(type(n).__name__)

    return tr(arbre)


def _nb(x: float | None):
    """Dimensions écrites à pleine précision (l'affichage est à 2 décimales) : l'Excel recalcule exactement
    les quantités du moteur."""
    return None if x is None else float(x)


class _Ecrivain:
    def __init__(self, ws):
        self.ws, self.r = ws, LIGNE_TITRES + 1

    def ligne(self, valeurs: dict[str, object], style: dict | None = None) -> int:
        r = self.r
        for col, v in valeurs.items():
            c = self.ws[f"{col}{r}"]
            c.value = v
            if col in "HIJKLMNOPQW":
                c.number_format = NOMBRE
            c.border = BORD
            for k, val in (style or {}).items():
                setattr(c, k, val)
        self.r += 1
        return r


def _ecrire_groupe(w: _Ecrivain, g: GroupePiece, d: DonneesMetre) -> None:
    piece = f"{g.numero} {g.nom}".strip()
    if g.piece_id is not None:
        type_txt = {"seche": "pièce sèche", "humide": "pièce humide"}.get(g.type or "", "")
        r_tete = w.ligne({"B": g.niveau, "C": g.logement, "D": piece, "F": f"Pièce – {type_txt} – dimensions",
                          "G": "", "H": _nb(g.surface), "I": _nb(g.perimetre), "J": _nb(g.hsp), "T": g.source,
                          "W": _nb(g.surface_brute)},
                         {"font": GRAS, "fill": FOND_PIECE})
        for col in "BCDEFGRSTUV":
            w.ws[f"{col}{r_tete}"].fill = FOND_PIECE
    elif g.mur_id is not None:
        epaisseur = f", épaisseur {g.epaisseur:.2f} m".replace(".", ",") if g.epaisseur else ""
        r_tete = w.ligne({"B": g.niveau, "D": piece, "F": f"Mur – longueur d'axe × hauteur{epaisseur}",
                          "K": g.longueur, "L": _nb(g.hauteur_mur), "T": g.source},
                         {"font": GRAS, "fill": FOND_PIECE})
        for col in "BCDEFGHIJRSTUVW":
            w.ws[f"{col}{r_tete}"].fill = FOND_PIECE
    else:
        r_tete = w.ligne({"D": g.nom}, {"font": GRAS, "fill": FOND_PIECE})
    for l in g.lignes:
        _ecrire_ligne(w, g, l, r_tete)


def _ecrire_ligne(w: _Ecrivain, g: GroupePiece, l: LigneExport, r_tete: int) -> None:
    ws = w.ws
    r = w.r
    commun = {"A": l.id, "B": g.niveau, "C": g.logement, "D": f"{g.numero} {g.nom}".strip(), "E": l.article,
              "F": l.ouvrage, "G": unite_affichee(l.unite), "P": l.quantite if l.forcee else None,
              "R": l.commentaire, "S": CONFIANCE.get(l.confiance, l.confiance), "T": g.source, "U": l.regle_code,
              "V": l.formule_detail}
    if (g.piece_id is None and g.mur_id is None) or l.regle is None:
        # Quantité sans géométrie ou règle disparue : valeur seule, forcée
        w.ligne(commun | {"O": _nb(l.quantite_calculee), "Q": f"=IF(P{r}=\"\",O{r},P{r})"})
        ws[f"P{r}"].fill = FOND_SAISIE
        return
    constantes = {k: repr(float(v)) for k, v in l.regle.constantes.items()}
    if g.mur_id is not None:
        refs = {"longueur": f"K{r}", "hauteur": f"L{r}", "epaisseur": repr(float(g.epaisseur or 0))} | constantes
        valeurs = commun | {"K": f"=K{r_tete}", "L": f"=L{r_tete}", "M": "=" + formule_excel(l.regle.formule, refs)}
    else:
        refs = {"surface": f"H{r}", "perimetre": f"I{r}", "hsp": f"J{r}", "largeur": f"K{r}", "hauteur": f"L{r}",
                "allege": repr(float(l.ouverture.allege or 0)) if l.ouverture else "0",
                "surface_ouverture": f"(K{r}*L{r})", "surface_brute": f"W{r}"} | constantes
        valeurs = commun | {"H": f"=H{r_tete}", "I": f"=I{r_tete}", "J": f"=J{r_tete}", "W": f"=W{r_tete}",
                            "M": "=" + formule_excel(l.regle.formule, refs)}
    if l.ouverture:
        # la désignation reste celle de l'ouvrage (clé du récapitulatif) ; la baie est précisée avec la pièce
        valeurs |= {"D": f"{commun['D']} – {l.ouverture.nom}", "K": _nb(l.ouverture.largeur),
                    "L": _nb(l.ouverture.hauteur)}
    nb_sous = len(l.deductions)
    valeurs |= {"N": f"=SUM(N{r + 1}:N{r + nb_sous})" if nb_sous else 0,
                "O": f"=MAX(0,M{r}-N{r})", "Q": f"=IF(P{r}=\"\",O{r},P{r})"}
    w.ligne(valeurs)
    ws[f"P{r}"].fill = FOND_SAISIE
    ws[f"Q{r}"].font = GRAS
    for i, (ddef, o) in enumerate(l.deductions, start=1):
        _ecrire_deduction(w, ddef, o, l, i, r_tete, hsp_ref=f"J{r_tete}" if g.piece_id is not None else None)


def _fr(x: float) -> str:
    return f"{x:g}".replace(".", ",")


def _ecrire_deduction(w: _Ecrivain, ddef, o, l: LigneExport, i: int, r_tete: int, hsp_ref: str | None) -> None:
    """Sous-ligne de vide : la quantité déduite et le test du seuil sont des formules."""
    rs = w.r
    style = {"font": Font(italic=True, color="555555")}
    if ddef.objet == "emprise":  # o = surface de l'emprise
        seuil = repr(float(ddef.seuil_m2))
        w.ligne({"F": f"    à déduire si > {_fr(ddef.seuil_m2)} m² : emprise n° {i}", "M": _nb(o),
                 "N": f"=IF(M{rs}>{seuil},M{rs},0)"}, style)
        return
    libelle = {"porte": "porte", "fenetre": "fenêtre"}.get(o.type, o.type)
    if ddef.mesure == "largeur":
        seuil = repr(float(ddef.seuil_m))
        w.ligne({"F": f"    à déduire si > {_fr(ddef.seuil_m)} m : {libelle} « {o.nom} » (largeur de passage)",
                 "K": _nb(o.largeur), "M": f"=K{rs}", "N": f"=IF(M{rs}>{seuil},M{rs},0)"}, style)
        return
    seuil = repr(float(ddef.seuil_m2))
    if ddef.zone_hauteur:
        h = l.regle.constantes[ddef.zone_hauteur]
        plafond = f"MIN({h!r},{hsp_ref})" if hsp_ref else repr(float(h))
        a = repr(float(o.allege or 0))
        w.ligne({"F": f"    à déduire si > {_fr(ddef.seuil_m2)} m² : {libelle} « {o.nom} », partie sous "
                      f"{_fr(h)} m (allège {_fr(o.allege or 0)} m)",
                 "K": _nb(o.largeur), "L": _nb(o.hauteur), "M": f"=K{rs}*MAX(0,MIN({a}+L{rs},{plafond})-{a})",
                 "N": f"=IF(M{rs}>{seuil},M{rs},0)"}, style)
        return
    if ddef.ajouter_tableaux:
        prof = repr(float(ddef.profondeur_tableaux_m))
        n = f"=IF(M{rs}>{seuil},M{rs}-(2*L{rs}+K{rs})*{prof},0)"
        texte = f"tableaux ajoutés (profondeur {ddef.profondeur_tableaux_m} m)"
    else:
        n = f"=IF(M{rs}>{seuil},M{rs},0)"
        texte = "tableaux non ajoutés"
    w.ligne({"F": f"    à déduire si > {_fr(ddef.seuil_m2)} m² : {libelle} « {o.nom} » ({texte})",
             "K": _nb(o.largeur), "L": _nb(o.hauteur), "M": f"=K{rs}*L{rs}", "N": n}, style)


def _recapitulatif(wb: Workbook, d: DonneesMetre) -> None:
    ws = wb.create_sheet(FEUILLE_RECAP)
    ws["A1"] = f"Récapitulatif DPGF – {d.projet.nom}"
    ws["A1"].font = Font(bold=True, size=14)
    ws["A2"] = f"{d.projet.adresse} – phase {d.projet.phase} – établi le {d.date:%d/%m/%Y}"
    ws["A3"] = "Quantités reliées à l'onglet « Détail » (colonne « Qté retenue ») : toute correction du détail est reportée ici."
    entetes = ["Article", "Désignation", "U", "Quantité", "PU (€ HT)", "Montant (€ HT)", "Qté DPGF client",
               "Écart métré / DPGF"]
    for i, t in enumerate(entetes, start=1):
        c = ws.cell(row=5, column=i, value=t)
        c.font, c.fill = Font(bold=True, color="FFFFFF"), FOND_TITRE
    for col, largeur in zip("ABCDEFGH", (12, 60, 6, 14, 12, 16, 14, 14)):
        ws.column_dimensions[col].width = largeur
    articles: dict[str, dict[tuple[str, str, str], None]] = {}
    for l in d.lignes:
        articles.setdefault(l.lot, {})[(l.article, l.ouvrage, l.unite)] = None
    r = 6
    lignes_totaux = []
    plage = 100000
    for lot in sorted(articles):
        ws.cell(row=r, column=1, value=lot).font = GRAS
        for col in range(1, 9):
            ws.cell(row=r, column=col).fill = FOND_LOT
        r += 1
        debut = r
        for article, ouvrage, unite in sorted(articles[lot]):
            ws.cell(row=r, column=1, value=article)
            ws.cell(row=r, column=2, value=ouvrage)
            ws.cell(row=r, column=3, value=unite_affichee(unite))
            q = ws.cell(row=r, column=4, value=(
                f"=SUMIFS('{FEUILLE_DETAIL}'!$Q$1:$Q${plage},'{FEUILLE_DETAIL}'!$E$1:$E${plage},A{r},"
                f"'{FEUILLE_DETAIL}'!$F$1:$F${plage},B{r})"))
            q.number_format = NOMBRE
            pu = ws.cell(row=r, column=5, value=d.prix.get((article, ouvrage)))
            pu.number_format, pu.fill = NOMBRE, FOND_SAISIE
            m = ws.cell(row=r, column=6, value=f"=IF(E{r}=\"\",0,ROUND(D{r}*E{r},2))")
            m.number_format = NOMBRE
            client = d.quantites_client.get((article, ouvrage))
            if client is not None:
                ws.cell(row=r, column=7, value=client).number_format = NOMBRE
                ws.cell(row=r, column=8, value=f"=IF(G{r}=0,\"\",D{r}/G{r}-1)").number_format = "0.0%"
            r += 1
        ws.cell(row=r, column=2, value=f"Sous-total {lot}").font = GRAS
        st = ws.cell(row=r, column=6, value=f"=SUBTOTAL(9,F{debut}:F{r - 1})")
        st.font, st.number_format = GRAS, NOMBRE
        lignes_totaux.append(r)
        r += 2
    ws.cell(row=r, column=2, value="TOTAL GÉNÉRAL HT").font = Font(bold=True, size=12)
    tot = ws.cell(row=r, column=6, value=f"=SUBTOTAL(9,F6:F{r - 1})")
    tot.font, tot.number_format = Font(bold=True, size=12), NOMBRE
    # EF-54 : écart métré / DPGF au-delà du seuil de commun.yaml en rouge
    seuil = repr(d.catalogue.commun.comparaison.seuil_ecart_pct / 100)
    ws.conditional_formatting.add(f"H6:H{r}", FormulaRule(formula=[f'AND(ISNUMBER(H6),ABS(H6)>{seuil})'],
                                                         font=Font(bold=True, color="C0392B"),
                                                         fill=PatternFill("solid", fgColor="FDECEA")))
    ws.cell(row=r + 2, column=1, value=(f"Écarts métré / DPGF au-delà de "
                                         f"{_fr(d.catalogue.commun.comparaison.seuil_ecart_pct)} % en rouge ; "
                                         "PU : saisis, de la bibliothèque de prix ou du DPGF (cellules jaunes "
                                         "modifiables)."))
    ws.freeze_panes = "A6"


def _texte_deduction(x) -> str:
    if x.objet == "emprise":
        return f"emprises déduites si > {_fr(x.seuil_m2)} m²"
    if x.mesure == "largeur":
        return f"{'/'.join(x.types)} : largeur déduite si > {_fr(x.seuil_m)} m"
    t = f"{'/'.join(x.types)} déduits si > {_fr(x.seuil_m2)} m²"
    if x.zone_hauteur:
        t += f" (partie sous {x.zone_hauteur})"
    if x.ajouter_tableaux:
        t += f", tableaux {_fr(x.profondeur_tableaux_m)} m"
    return t


def _parametres(wb: Workbook, d: DonneesMetre) -> None:
    ws = wb.create_sheet("Paramètres")
    p = d.projet
    lignes = [("Projet", p.nom), ("Adresse", p.adresse), ("Phase", p.phase), ("Lots", ", ".join(p.lots)),
              ("Date d'export", f"{d.date:%d/%m/%Y %H:%M}"), ("Logiciel", "MétréLocal – métré calculé en local"),
              ("", ""), ("Règles appliquées (rules/*.yaml)", "")]
    for code_lot, lot in d.catalogue.lots.items():
        for r in lot.regles:
            dedu = " ; ".join(_texte_deduction(x) for x in r.deductions) or "aucune déduction"
            if r.constantes:
                dedu += " ; constantes : " + ", ".join(f"{k} = {_fr(v)}" for k, v in r.constantes.items())
            lignes.append((r.code, f"{lot.lot} – {r.ouvrage} ({unite_affichee(r.unite)}) = {r.formule} ; {dedu} ; "
                                   f"article {r.article_dpgf_defaut}"))
    lignes += [("", ""), ("HSP proposée par défaut", d.catalogue.commun.hsp_par_defaut),
               ("Légende", "Cellules jaunes : saisie possible (quantité forcée, PU). Toute autre valeur est calculée.")]
    for i, (a, b) in enumerate(lignes, start=1):
        ws.cell(row=i, column=1, value=a).font = GRAS
        ws.cell(row=i, column=2, value=b)
    ws.column_dimensions["A"].width = 32
    ws.column_dimensions["B"].width = 120


def exporter_excel(d: DonneesMetre, cible: Path) -> Path:
    wb = Workbook()
    ws = wb.active
    ws.title = FEUILLE_DETAIL
    ws["A1"] = f"Métré détaillé – {d.projet.nom}"
    ws["A1"].font = Font(bold=True, size=14)
    ws["A2"] = f"{d.projet.adresse} – phase {d.projet.phase} – lots : {', '.join(d.projet.lots) or 'tous'}"
    ws["A3"] = (f"Établi le {d.date:%d/%m/%Y %H:%M} avec MétréLocal. Chaque quantité est calculée par formule à partir "
                "des dimensions de sa pièce (ligne verte) ; les vides sont déduits selon le seuil de la règle.")
    ws["A4"] = "Modifier une dimension, une HSP ou saisir une quantité forcée (colonne P) recalcule le classeur."
    for col, titre, largeur in COLONNES:
        c = ws[f"{col}{LIGNE_TITRES}"]
        c.value, c.font, c.fill = titre, Font(bold=True, color="FFFFFF"), FOND_TITRE
        c.alignment = Alignment(wrap_text=True, vertical="center")
        ws.column_dimensions[col].width = largeur
    w = _Ecrivain(ws)
    for g in d.groupes:
        _ecrire_groupe(w, g, d)
    ws.freeze_panes = f"E{LIGNE_TITRES + 1}"
    ws.auto_filter.ref = f"A{LIGNE_TITRES}:{get_column_letter(len(COLONNES))}{max(w.r - 1, LIGNE_TITRES)}"
    _recapitulatif(wb, d)
    _parametres(wb, d)
    cible.parent.mkdir(parents=True, exist_ok=True)
    wb.save(cible)
    return cible
