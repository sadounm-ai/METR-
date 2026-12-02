"""Génère 3 DPGF « peinture » de synthèse aux mises en forme et rédactions différentes, et la référence des
rattachements attendus (benchmark/reference_dpgf.xlsx). Les rattachements attendus sont écrits à la main ci-dessous.

Usage : python samples/dpgf/generer_dpgf_exemples.py
"""
from __future__ import annotations

import csv
from pathlib import Path

import openpyxl
from openpyxl.styles import Font

DOSSIER = Path(__file__).parent
RACINE = Path(__file__).resolve().parents[2]
GRAS = Font(bold=True)


def dpgf_moe(chemin: Path) -> dict[str, str]:
    """DPGF de maîtrise d'œuvre : codes hiérarchiques, lignes de description, sous-totaux."""
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "DPGF Lot 09"
    ws.append(["Résidence Les Tilleuls – 9 logements"])
    ws.append(["DCE – Décomposition du prix global et forfaitaire"])
    ws.append([])
    ws.append(["Lot n° 09 : PEINTURE – REVÊTEMENTS MURAUX"])
    ws.append([])
    ws.append(["N°", "Désignation des ouvrages", "U", "Qté", "P.U. HT", "Montant HT"])
    lignes = [
        ("09", "LOT 09 - PEINTURE", None, None, None, None, True),
        ("09.1", "PRÉPARATION DES SUPPORTS", None, None, None, None, True),
        ("09.1.1", "Lessivage, rebouchage et ponçage des murs et plafonds", "m²", 640, None, None, False),
        ("09.1.2", "Impression des fonds neufs plâtre", "m²", 640, None, None, False),
        (None, "Sous-total 09.1", None, None, None, None, False),
        ("09.2", "PEINTURES INTÉRIEURES", None, None, None, None, True),
        ("09.2.1", "Peinture acrylique mate deux couches sur murs et cloisons", "m²", 420.5, None, None, False),
        (None, "des pièces sèches (séjours, chambres, dégagements)", None, None, None, None, False),
        ("09.2.2", "Peinture acrylique satinée lessivable sur murs des pièces humides", "m²", 180, None, None, False),
        (None, "(salles de bains, WC, cuisines)", None, None, None, None, False),
        ("09.2.3", "Peinture acrylique mate sur plafonds des pièces sèches", "m²", 210, None, None, False),
        ("09.2.4", "Peinture satinée anti-humidité en plafonds des pièces humides", "m²", 55, None, None, False),
        (None, "Sous-total 09.2", None, None, None, None, False),
        ("09.3", "BOISERIES ET MENUISERIES", None, None, None, None, True),
        ("09.3.1", "Peinture laque satinée sur portes intérieures et huisseries", "m²", 96, None, None, False),
        ("09.3.2", "Peinture sur plinthes bois", "ml", 320, None, None, False),
        ("09.4", "FAÇADES", None, None, None, None, True),
        ("09.4.1", "Peinture pliolite sur façades enduites", "m²", 540, None, None, False),
        ("09.5", "DIVERS", None, None, None, None, True),
        ("09.5.1", "Nettoyage de fin de chantier", "ens", 1, None, None, False),
        (None, "TOTAL LOT 09 HT", None, None, None, None, True),
    ]
    for code, lib, u, q, pu, mt, gras in lignes:
        ws.append([code, lib, u, q, pu, mt])
        if gras:
            for c in ws[ws.max_row]:
                c.font = GRAS
    wb.save(chemin)
    return {"peinture.murs.seches": "09.2.1", "peinture.murs.humides": "09.2.2", "peinture.plafonds.seches": "09.2.3",
            "peinture.plafonds.humides": "09.2.4", "peinture.boiseries.portes": "09.3.1"}


def dpgf_entreprise(chemin: Path) -> dict[str, str]:
    """DPGF d'entreprise : CSV « ; » en Windows-1252, codes courts, « pièces d'eau », plafonds non distingués."""
    lignes = [
        ["Repère", "Libellé", "Unité", "Quantité", "Prix unitaire", "Total"],
        ["P1", "Murs pièces sèches : peinture vinylique 2 couches", "M2", "412,30", "", ""],
        ["P2", "Murs pièces d'eau : peinture glycéro satinée", "M2", "176,00", "", ""],
        ["P3", "Plafonds : peinture mate 2 couches", "M2", "265,00", "", ""],
        ["P4", "Portes de distribution : laque 2 faces", "M2", "90,00", "", ""],
        ["P5", "Toile de verre à peindre sur murs", "M2", "PM", "", ""],
        ["P6", "Échafaudage et protections", "Ens", "1", "", ""],
    ]
    with open(chemin, "w", encoding="cp1252", newline="") as f:
        csv.writer(f, delimiter=";").writerows(lignes)
    return {"peinture.murs.seches": "P1", "peinture.murs.humides": "P2", "peinture.plafonds.seches": "P3",
            "peinture.plafonds.humides": "P3", "peinture.boiseries.portes": "P4"}


def dpgf_bailleur(chemin: Path) -> dict[str, str]:
    """DPGF de bailleur : en-tête sur deux lignes, code en dernière colonne, chapitres sans code en gras, « Idem »."""
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Peinture"
    ws.append(["OPH – Réhabilitation de 40 logements"])
    ws.append([])
    ws.append(["Désignation", "Unité", "Quantité", "Prix", "Prix", "N°"])
    ws.append(["", "", "", "unitaire", "total", "article"])
    lignes = [
        ("TRAVAUX PRÉPARATOIRES", None, None, None, True),
        ("Dépose des revêtements muraux existants (papiers peints)", "m2", "PM", "PB-01", False),
        ("Enduit de rebouchage et ratissage", "m2", 800, "PB-02", False),
        ("REVÊTEMENTS MURAUX ET PLAFONDS", None, None, None, True),
        ("Peinture finition B sur murs des locaux secs", "m2", 600, "PB-10", False),
        ("Peinture finition B sur murs des locaux humides (SdB, WC, cuisine)", "m2", 260, "PB-11", False),
        ("Peinture en sous-face de plafonds, locaux secs", "m2", 300, "PB-12", False),
        ("Idem plafonds locaux humides", "m2", 90, "PB-13", False),
        ("MENUISERIES INTÉRIEURES", None, None, None, True),
        ("Peinture sur menuiseries bois intérieures (portes)", "m2", 140, "PB-20", False),
        ("Peinture des plinthes", "ml", 900, "PB-21", False),
        ("Peinture des radiateurs", "U", 120, "PB-22", False),
    ]
    for lib, u, q, code, gras in lignes:
        ws.append([lib, u, q, None, None, code])
        if gras:
            ws.cell(row=ws.max_row, column=1).font = GRAS
    wb.save(chemin)
    return {"peinture.murs.seches": "PB-10", "peinture.murs.humides": "PB-11", "peinture.plafonds.seches": "PB-12",
            "peinture.plafonds.humides": "PB-13", "peinture.boiseries.portes": "PB-20"}


def generer(dossier: Path = DOSSIER, reference: Path = RACINE / "benchmark" / "reference_dpgf.xlsx") -> Path:
    attendus = {"dpgf_peinture_moe.xlsx": dpgf_moe(dossier / "dpgf_peinture_moe.xlsx"),
                "dpgf_peinture_entreprise.csv": dpgf_entreprise(dossier / "dpgf_peinture_entreprise.csv"),
                "dpgf_peinture_bailleur.xlsx": dpgf_bailleur(dossier / "dpgf_peinture_bailleur.xlsx")}
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "attendus"
    ws.append(["fichier", "regle_code", "article_attendu"])
    for fichier, table in attendus.items():
        for regle, article in table.items():
            ws.append([fichier, regle, article])
    reference.parent.mkdir(parents=True, exist_ok=True)
    wb.save(reference)
    return reference


if __name__ == "__main__":
    print(generer())
