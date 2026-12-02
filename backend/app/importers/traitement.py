"""Traitement d'un fichier après import. Un échec ne bloque jamais le projet (CDC §7, robustesse)."""
from __future__ import annotations

import logging
from pathlib import Path

from sqlalchemy.orm import Session

from app.core.journal import journaliser
from app.importers.ifc.service import importer_ifc
from app.importers.pdf.lecteur import pages_pdf
from app.models import Fichier, PagePlan
from app.rules_engine.schemas import Catalogue

log = logging.getLogger(__name__)
A_TRAITER_MANUELLEMENT = "à traiter manuellement"
EN_ATTENTE = {"dwg": "en attente (lot 5)", "dxf": "en attente (lot 5)", "image": "en attente (lot 5)",
              "dpgf": "en attente (lot 4)", "prix": "en attente (lot 6)"}


def traiter_fichier(s: Session, fichier: Fichier, catalogue: Catalogue) -> None:
    try:
        if fichier.type in {"pdf", "cctp"}:
            for num, largeur, hauteur in pages_pdf(Path(fichier.chemin)):
                s.add(PagePlan(fichier_id=fichier.id, num_page=num, libelle=f"Page {num}", largeur=largeur,
                               hauteur=hauteur, statut_detection="non lancée (lot 2)"))
            fichier.statut = "importé"
        elif fichier.type == "ifc":
            bilan = importer_ifc(s, fichier, catalogue.commun)
            fichier.statut = "analysé"
            fichier.message = (f"IFC {bilan['schema']} : {bilan['niveaux']} niveau(x), {bilan['pieces']} pièce(s), "
                               f"{bilan['murs']} mur(s), {bilan['ouvertures']} ouverture(s), "
                               f"{bilan['questions']} question(s)")
            if bilan["avertissements"]:
                fichier.message += " ; " + " ; ".join(bilan["avertissements"])
        else:
            fichier.statut = EN_ATTENTE.get(fichier.type, "importé")
        s.flush()
    except Exception as exc:  # robustesse : le projet continue
        log.exception("Échec du traitement de %s", fichier.nom)
        s.rollback()
        fichier = s.merge(fichier)
        fichier.statut = A_TRAITER_MANUELLEMENT
        fichier.message = f"Échec de l'analyse automatique : {exc}"
    journaliser(s, acteur="systeme", action=f"import du fichier « {fichier.nom} »", projet_id=fichier.projet_id,
                apres={"type": fichier.type, "statut": fichier.statut, "message": fichier.message})
    s.commit()
