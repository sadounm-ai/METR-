"""Enregistrement en base du résultat de lecture IFC + questions pour les données manquantes."""
from __future__ import annotations

from pathlib import Path

from sqlalchemy.orm import Session

from app.core.format_fr import nombre_fr
from app.importers.ifc.lecteur import lire_ifc
from app.models import ElementIfc, Fichier, Mur, Ouverture, PagePlan, Piece, PieceOuverture, QuestionAssistant
from app.rules_engine.schemas import CommunDef

NIVEAUX_CONFIANCE = ("vert", "orange", "rouge")


def confiance_depuis_alertes(alertes: dict[str, str]) -> str:
    pire = 0
    for texte in alertes.values():
        niveau = texte.split(":", 1)[0]
        if niveau in NIVEAUX_CONFIANCE:
            pire = max(pire, NIVEAUX_CONFIANCE.index(niveau))
    return NIVEAUX_CONFIANCE[pire]


def importer_ifc(s: Session, fichier: Fichier, commun: CommunDef) -> dict:
    resultat = lire_ifc(Path(fichier.chemin), commun)
    nb = {"niveaux": 0, "pieces": 0, "murs": 0, "ouvertures": 0, "elements": 0, "questions": 0}
    for i, niveau in enumerate(resultat.niveaux, start=1):
        page = PagePlan(fichier_id=fichier.id, num_page=i, libelle=niveau.nom, echelle=1.0,
                        matrice_transformation=[1, 0, 0, 1, 0, 0], statut_detection="terminée (IFC)")
        s.add(page)
        s.flush()
        nb["niveaux"] += 1
        murs_par_guid: dict[str, Mur] = {}
        for m in niveau.murs:
            mur = Mur(page_id=page.id, geometrie_axe=m.axe.wkt, emprise=m.emprise.wkt, epaisseur=m.epaisseur,
                      longueur=m.longueur, hauteur=m.hauteur, type=m.type, guid=m.guid,
                      attributs={"nom": m.nom, "qto": m.qto})
            s.add(mur)
            murs_par_guid[m.guid] = mur
        s.flush()
        ouv_par_guid: dict[str, Ouverture] = {}
        for o in niveau.ouvertures:
            confiance = "vert" if o.largeur and o.hauteur else "rouge"
            mur = murs_par_guid.get(o.mur_guid)
            ouv = Ouverture(page_id=page.id, mur_id=mur.id if mur else None, type=o.type, nom=o.nom,
                            largeur=o.largeur, hauteur=o.hauteur, allege=o.allege,
                            geometrie=o.emprise.wkt if o.emprise is not None else "", confiance=confiance,
                            guid=o.guid)
            s.add(ouv)
            ouv_par_guid[o.guid] = ouv
        s.flush()
        for o in niveau.ouvertures:
            ouv = ouv_par_guid[o.guid]
            for champ in ("largeur", "hauteur"):
                if getattr(o, champ) is None:
                    s.add(QuestionAssistant(
                        projet_id=fichier.projet_id, objet=f"ouverture:{ouv.id}:{champ}",
                        question=f"La {champ} de la {'porte' if o.type == 'porte' else 'fenêtre'} « {o.nom} » "
                                 f"({niveau.nom}) est absente de la maquette. Quelle valeur retenir (m) ?"))
                    nb["questions"] += 1
        pieces_par_guid: dict[str, Piece] = {}
        for p in niveau.pieces:
            alertes = dict(p.alertes)
            hsp, type_piece = p.hsp, p.type
            questions = []
            if hsp is None:
                hsp = commun.hsp_par_defaut
                alertes["hsp"] = "rouge:HSP absente de la maquette, valeur par défaut proposée à confirmer"
                questions.append(("hsp", f"Quelle est la hauteur sous plafond de la pièce « {p.nom_long} » "
                                         f"({niveau.nom}) ? Valeur proposée : {nombre_fr(hsp)} m.", str(hsp)))
            if type_piece is None:
                type_piece = commun.type_piece_par_defaut
                alertes["type"] = "rouge:type sec/humide non reconnu d'après le nom, valeur proposée à confirmer"
                questions.append(("type", f"La pièce « {p.nom_long} » ({niveau.nom}) est-elle une pièce sèche "
                                          f"ou humide ? Proposition : {type_piece}.", type_piece))
            piece = Piece(page_id=page.id, nom=p.nom_long, numero=p.nom, logement=p.logement, type=type_piece,
                          hsp=hsp, geometrie=p.polygone.wkt, confiance=confiance_depuis_alertes(alertes),
                          source="ifc", guid=p.guid,
                          attributs={"qto": p.qto, "hsp_source": p.hsp_source, "alertes": alertes})
            s.add(piece)
            s.flush()
            pieces_par_guid[p.guid] = piece
            for champ, texte, proposition in questions:
                s.add(QuestionAssistant(projet_id=fichier.projet_id, objet=f"piece:{piece.id}:{champ}",
                                        question=texte, valeur_proposee=proposition))
                nb["questions"] += 1
        for pg, og, contact in niveau.liens:
            s.add(PieceOuverture(piece_id=pieces_par_guid[pg].id, ouverture_id=ouv_par_guid[og].id,
                                 contact_m=round(contact, 4)))
        lies = {og for _, og, _ in niveau.liens}
        for og, ouv in ouv_par_guid.items():
            if og not in lies and ouv.confiance == "vert":
                ouv.confiance = "orange"  # baie rattachée à aucune pièce : à vérifier
        for e in niveau.elements:
            s.add(ElementIfc(page_id=page.id, classe=e.classe, nom=e.nom, type=e.type, guid=e.guid, qto=e.qto,
                             geometrie=e.emprise.wkt if e.emprise is not None else ""))
        nb["pieces"] += len(niveau.pieces)
        nb["murs"] += len(niveau.murs)
        nb["ouvertures"] += len(niveau.ouvertures)
        nb["elements"] += len(niveau.elements)
    nb["schema"] = resultat.schema
    nb["avertissements"] = resultat.avertissements
    return nb
