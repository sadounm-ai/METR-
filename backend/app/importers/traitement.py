"""Traitement d'un fichier après import. Un échec ne bloque jamais le projet (CDC §7, robustesse)."""
from __future__ import annotations

import logging
from pathlib import Path

from sqlalchemy.orm import Session

from app.core.journal import journaliser
from app.importers.ifc.service import importer_ifc
from app.importers.pdf.lecteur import pages_pdf
from app.importers.pdf.service import analyser_page
from app.models import Fichier, PagePlan
from app.rules_engine.schemas import Catalogue

log = logging.getLogger(__name__)
A_TRAITER_MANUELLEMENT = "à traiter manuellement"
EN_ATTENTE: dict[str, str] = {}


def traiter_fichier(s: Session, fichier: Fichier, catalogue: Catalogue) -> None:
    try:
        if fichier.type in {"pdf", "cctp"}:
            pages = []
            for num, largeur, hauteur in pages_pdf(Path(fichier.chemin)):
                page = PagePlan(fichier_id=fichier.id, num_page=num, libelle=f"Page {num}", largeur=largeur,
                                hauteur=hauteur, statut_detection="non lancée", infos={})
                s.add(page)
                pages.append(page)
            s.flush()
            if fichier.type == "cctp":
                fichier.statut = "importé"
            else:
                for page in pages:
                    s.refresh(page)
                    analyser_page(s, page, catalogue.commun)
                etats: dict[str, int] = {}
                for page in pages:
                    etats[page.statut_detection] = etats.get(page.statut_detection, 0) + 1
                fichier.statut = "analysé"
                fichier.message = f"{len(pages)} page(s) : " + ", ".join(f"{n} {e}" for e, n in etats.items())
        elif fichier.type == "ifc":
            bilan = importer_ifc(s, fichier, catalogue.commun)
            fichier.statut = "analysé"
            fichier.message = (f"IFC {bilan['schema']} : {bilan['niveaux']} niveau(x), {bilan['pieces']} pièce(s), "
                               f"{bilan['murs']} mur(s), {bilan['ouvertures']} ouverture(s), "
                               f"{bilan['questions']} question(s)")
            if bilan["avertissements"]:
                fichier.message += " ; " + " ; ".join(bilan["avertissements"])
        elif fichier.type in ("image", "dxf", "dwg"):
            if fichier.type == "dwg":
                from app.core.config import settings
                from app.importers.dxf.conversion import convertir_dwg
                convertir_dwg(Path(fichier.chemin), settings.oda_converter_path)
            libelle = "Image" if fichier.type == "image" else "Espace objet"
            page = PagePlan(fichier_id=fichier.id, num_page=1, libelle=libelle, statut_detection="non lancée",
                            infos={})
            s.add(page)
            s.flush()
            s.refresh(page)
            bilan = analyser_page(s, page, catalogue.commun)
            fichier.statut = "analysé"
            fichier.message = f"{libelle} : {bilan['statut']}" + (f", {bilan['pieces']} pièce(s)" if "pieces" in bilan else "")
        elif fichier.type == "dpgf":
            from app.dpgf.service import importer_dpgf, proposer_rattachements
            bilan = importer_dpgf(s, fichier)
            fichier.statut = "analysé"
            fichier.message = (f"DPGF : {bilan['articles']} article(s), {bilan['chapitres']} chapitre(s)"
                               + (f" ; {len(bilan['avertissements'])} avertissement(s)" if bilan["avertissements"] else ""))
            s.flush()
            proposer_rattachements(s, fichier.projet_id, catalogue)
        elif fichier.type == "prix":
            from app.chiffrage.service import importer_bibliotheque
            bilan = importer_bibliotheque(s, fichier)
            fichier.statut = "analysé"
            fichier.message = f"Bibliothèque de prix : {bilan['prix']} prix" + (
                f" ; {bilan['sans_pu']} ligne(s) sans PU ignorée(s)" if bilan["sans_pu"] else "")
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
