"""Analyse d'une page de plan PDF vectoriel : échelle, détection, enregistrement, questions."""
from __future__ import annotations

from pathlib import Path

from shapely import wkt
from shapely.geometry import LineString
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.format_fr import nombre_fr
from app.core.journal import journaliser
from app.detection.classification import classer_piece
from app.detection.echelle import PT_EN_M, ResultatEchelle, determiner_echelle
from app.detection.plan_vectoriel import EntreePlan, detecter
from app.importers.ifc.service import confiance_depuis_alertes
from app.importers.raster.lecteur import ANGLE_SCAN_DEG
from app.importers.sources import extraire_source
from app.models import Mur, Ouverture, PagePlan, Piece, PieceOuverture, QuestionAssistant
from app.rules_engine.schemas import CommunDef

CALAGE_UTILISATEUR = "calage utilisateur"
PROPOSEE = "valeur proposée"
A_TRAITER_MANUELLEMENT = "à traiter manuellement"
ECHELLE_A_CALER = "échelle à caler"


def _ouvrir_question(s: Session, projet_id: int, objet: str, question: str, proposee: str | None) -> None:
    existe = s.scalar(select(QuestionAssistant).where(QuestionAssistant.projet_id == projet_id,
                                                       QuestionAssistant.objet == objet,
                                                       QuestionAssistant.statut == "ouverte"))
    if existe:
        existe.question, existe.valeur_proposee = question, proposee
    else:
        s.add(QuestionAssistant(projet_id=projet_id, objet=objet, question=question, valeur_proposee=proposee))


def _manuel(attributs: dict | None) -> bool:
    return (attributs or {}).get("source") == "manuel"


def supprimer_detection(s: Session, page: PagePlan) -> None:
    """Efface la détection automatique de la page (pièces, murs, baies « auto ») et ses questions ouvertes.
    Les éléments créés ou corrigés à la main sont conservés."""
    ids_pieces = list(s.scalars(select(Piece.id).where(Piece.page_id == page.id, Piece.source == "auto")))
    ids_ouv = [o.id for o in s.scalars(select(Ouverture).where(Ouverture.page_id == page.id))
               if not _manuel(o.attributs)]
    ids_murs = [m.id for m in s.scalars(select(Mur).where(Mur.page_id == page.id)) if not _manuel(m.attributs)]
    objets = [f"piece:{i}:{c}" for i in ids_pieces for c in ("hsp", "type")] + \
             [f"ouverture:{i}:{c}" for i in ids_ouv for c in ("largeur", "hauteur")] + \
             [f"page:{page.id}:{c}" for c in ("echelle", "hsp", "hauteur_porte", "hauteur_fenetre", "calques")]
    s.execute(delete(QuestionAssistant).where(QuestionAssistant.objet.in_(objets),
                                              QuestionAssistant.statut == "ouverte"))
    s.execute(delete(PieceOuverture).where(PieceOuverture.piece_id.in_(ids_pieces)))
    s.execute(delete(PieceOuverture).where(PieceOuverture.ouverture_id.in_(ids_ouv)))
    s.execute(delete(Piece).where(Piece.id.in_(ids_pieces)))
    s.execute(delete(Ouverture).where(Ouverture.id.in_(ids_ouv)))
    s.execute(delete(Mur).where(Mur.id.in_(ids_murs)))
    s.flush()


def analyser_page(s: Session, page: PagePlan, commun: CommunDef, acteur: str = "systeme") -> dict:
    fichier = page.fichier
    projet_id = fichier.projet_id
    p = commun.detection_plan
    infos = dict(page.infos or {})
    reponses = dict(infos.get("reponses", {}))
    supprimer_detection(s, page)
    try:
        src = extraire_source(page, p)
    except Exception as exc:
        page.statut_detection = A_TRAITER_MANUELLEMENT
        page.infos = infos | {"message": f"Extraction impossible : {exc}"}
        return {"statut": page.statut_detection}
    prim = src.prim
    infos |= {"largeur_pt": prim.largeur, "hauteur_pt": prim.hauteur, "nature": src.nature,
              "traits": len(prim.segments), "traits_murs": sum(1 for x in prim.segments if x.mur),
              "textes": len(prim.textes), "source": src.infos}
    if src.nature == "dxf":
        infos |= {"calques": src.calques, "calques_murs": src.calques_murs}
    if infos.get("echelle_source") == CALAGE_UTILISATEUR and page.echelle:
        ech = ResultatEchelle(page.echelle, CALAGE_UTILISATEUR, "vert", f"1/{nombre_fr(page.echelle, 1)} calé par "
                                                                         "l'utilisateur")
    elif src.echelle_imposee is not None:
        ech = src.echelle_imposee
    else:
        ech = determiner_echelle(prim, p, scan=src.nature == "scan")
    infos |= {"echelle_source": ech.source, "echelle_confiance": ech.confiance, "echelle_message": ech.message}
    if src.nature == "dxf" and not src.calques_murs:
        page.statut_detection = "calques à choisir"
        page.infos = infos | {"message": "Aucun calque de murs reconnu : indiquez lesquels contiennent les murs"}
        _ouvrir_question(s, projet_id, f"page:{page.id}:calques",
                         f"Quels calques de « {fichier.nom} » contiennent les murs et cloisons ? Calques : "
                         f"{', '.join(src.calques)}. Répondez par leurs noms séparés par des virgules.", None)
        return {"statut": page.statut_detection}
    if not infos["traits_murs"]:
        page.statut_detection = "aucun mur détecté"
        page.infos = infos | {"message": "Aucun trait de mur reconnu (épaisseur, calque, poché) : page de texte "
                                         "ou plan à traiter manuellement"}
        return {"statut": page.statut_detection}
    if ech.n is None:
        page.statut_detection = ECHELLE_A_CALER
        page.infos = infos
        _ouvrir_question(s, projet_id, f"page:{page.id}:echelle",
                         f"Échelle introuvable sur « {fichier.nom} » page {page.num_page}. Indiquez-la (ex. 1/50) "
                         "ou calez-la sur une cote connue avec l'outil « Caler l'échelle ».", None)
        return {"statut": page.statut_detection}

    k = ech.n * PT_EN_M
    hauteur = prim.hauteur
    page.echelle = ech.n
    page.matrice_transformation = [k, 0.0, 0.0, -k, 0.0, k * hauteur]
    reel = prim.transformer(lambda x, y: (k * x, k * (hauteur - y)), k)
    entree = EntreePlan(
        murs=[LineString([(x.x1, x.y1), (x.x2, x.y2)]) for x in reel.segments if x.mur],
        autres=[LineString([(x.x1, x.y1), (x.x2, x.y2)]) for x in reel.segments if not x.mur],
        courbes=[c.points for c in reel.courbes], textes=reel.textes,
        # scan : tolérances élargies au bruit du papier et de la numérisation
        tolerance_m=src.tolerance_pt * k if src.tolerance_pt else None,
        angle_max_deg=ANGLE_SCAN_DEG if src.nature == "scan" else 2.5)
    try:
        res = detecter(entree, commun)
    except Exception as exc:  # robustesse : la page passe en traitement manuel
        page.statut_detection = A_TRAITER_MANUELLEMENT
        page.infos = infos | {"message": f"Échec de la détection : {exc}"}
        return {"statut": page.statut_detection}

    # Les surfaces affichées concordantes confirment une échelle lue seulement dans le cartouche
    concordantes = [x for x in res.pieces if x.surface_affichee and "surface" not in x.alertes]
    if ech.confiance == "orange" and len(concordantes) >= 2 and \
            not any("surface" in x.alertes for x in res.pieces):
        ech.confiance = "vert"
        infos["echelle_confiance"] = "vert"
        infos["echelle_message"] = f"{ech.message} ; confirmée par {len(concordantes)} surfaces affichées"
    if ech.confiance == "rouge":
        _ouvrir_question(s, projet_id, f"page:{page.id}:echelle",
                         f"{ech.message} (« {fichier.nom} » page {page.num_page}). Échelle retenue ?",
                         f"1/{ech.n:.0f}")

    # Les éléments manuels conservés priment : on écarte les détections qui les recouvrent.
    manuels_p = [wkt.loads(x.geometrie) for x in s.scalars(select(Piece).where(Piece.page_id == page.id))]
    manuels_o = [wkt.loads(x.geometrie) for x in s.scalars(select(Ouverture).where(Ouverture.page_id == page.id))
                 if x.geometrie]
    manuels_m = [wkt.loads(x.emprise) for x in s.scalars(select(Mur).where(Mur.page_id == page.id)) if x.emprise]

    def recouvre(g, liste) -> bool:
        return any(g.intersection(m).area >= 0.5 * min(g.area, m.area) for m in liste if m.area > 0)

    gardees = [i for i, x in enumerate(res.pieces) if not recouvre(x.polygone, manuels_p)]
    res.pieces = [res.pieces[i] for i in gardees]
    res.ouvertures = [o for o in res.ouvertures if not recouvre(o.emprise, manuels_o)]
    res.murs = [m for m in res.murs if not recouvre(m.emprise, manuels_m)]

    vp = commun.valeurs_proposees
    hsp_page = reponses.get("hsp")
    pieces_db: list[Piece] = []
    manque_hsp = False
    for x in res.pieces:
        alertes = dict(x.alertes)
        if ech.confiance != "vert":
            alertes["echelle"] = f"{ech.confiance}:{ech.message}"
        hsp, source_hsp = x.hsp, "étiquette du plan"
        if hsp is None and hsp_page:
            hsp, source_hsp = float(hsp_page), "réponse utilisateur (niveau)"
        if hsp is None:
            hsp, source_hsp = commun.hsp_par_defaut, PROPOSEE
            alertes["hsp"] = "rouge:HSP non indiquée sur le plan, valeur par défaut proposée à confirmer"
            manque_hsp = True
        type_piece = classer_piece(x.nom, commun.classification)
        if type_piece is None:
            alertes["type"] = "rouge:type sec/humide non reconnu d'après le nom, valeur proposée à confirmer"
        piece = Piece(page_id=page.id, nom=x.nom, numero=x.numero, logement="",
                      type=type_piece or commun.type_piece_par_defaut, hsp=hsp, geometrie=x.polygone.wkt,
                      confiance=confiance_depuis_alertes(alertes), source="auto",
                      attributs={"alertes": alertes, "hsp_source": source_hsp,
                                 "surface_affichee": x.surface_affichee})
        s.add(piece)
        pieces_db.append(piece)
    s.flush()
    for piece in pieces_db:
        if "type" in piece.attributs["alertes"]:
            _ouvrir_question(s, projet_id, f"piece:{piece.id}:type",
                             f"La pièce « {piece.nom} » (page {page.num_page}) est-elle sèche ou humide ? "
                             f"Proposition : {piece.type}.", piece.type)
    if manque_hsp:
        _ouvrir_question(s, projet_id, f"page:{page.id}:hsp",
                         f"Quelle est la hauteur sous plafond des pièces de « {fichier.nom} » page {page.num_page} "
                         f"(niveau {fichier.niveau or '?'}) ? Valeur proposée : {nombre_fr(commun.hsp_par_defaut)} m.",
                         str(commun.hsp_par_defaut))

    for m in res.murs:
        s.add(Mur(page_id=page.id, geometrie_axe=m.axe.wkt, emprise=m.emprise.wkt, epaisseur=m.epaisseur,
                  longueur=m.longueur, hauteur=None, type=m.type,
                  confiance="vert" if ech.confiance == "vert" else ech.confiance))
    ouv_db: list[Ouverture] = []
    types_presents = set()
    for o in res.ouvertures:
        cle = "hauteur_porte" if o.type == "porte" else "hauteur_fenetre"
        if reponses.get(cle):
            hauteur_o, source, conf = float(reponses[cle]), "réponse utilisateur (niveau)", o.confiance
        else:
            hauteur_o = vp.hauteur_porte_m if o.type == "porte" else vp.hauteur_fenetre_m
            source, conf = PROPOSEE, "rouge"
            types_presents.add(o.type)
        allege = None if o.type == "porte" else vp.allege_fenetre_m
        ouv = Ouverture(page_id=page.id, type=o.type, nom="", largeur=round(o.largeur, 3), hauteur=hauteur_o,
                        allege=allege, geometrie=o.emprise.wkt, confiance=conf,
                        attributs={"hauteur_source": source, "indice": o.indice, "confiance_type": o.confiance})
        s.add(ouv)
        ouv_db.append(ouv)
    s.flush()
    compteurs = {"porte": 0, "fenetre": 0}
    for ouv in ouv_db:
        compteurs[ouv.type] += 1
        ouv.nom = f"{'P' if ouv.type == 'porte' else 'F'}{compteurs[ouv.type]}"
    from app.edition.service import relier_page  # import local : évite un cycle
    relier_page(s, page.id, commun)
    for t, cle, libelle, prop in (("porte", "hauteur_porte", "des portes", vp.hauteur_porte_m),
                                  ("fenetre", "hauteur_fenetre", "des fenêtres", vp.hauteur_fenetre_m)):
        if t in types_presents:
            _ouvrir_question(s, projet_id, f"page:{page.id}:{cle}",
                             f"Hauteur {libelle} sur « {fichier.nom} » page {page.num_page} (non lisible sur un plan) ? "
                             f"Valeur proposée : {nombre_fr(prop)} m.", str(prop))
    page.statut_detection = "terminée"
    infos["statistiques"] = res.statistiques
    page.infos = infos
    bilan = {"statut": page.statut_detection, "echelle": f"1/{ech.n:.0f}", "echelle_source": ech.source,
             "pieces": len(res.pieces), "murs": len(res.murs), "ouvertures": len(res.ouvertures)}
    journaliser(s, acteur=acteur, action=f"détection page {page.num_page} de « {fichier.nom} »", projet_id=projet_id,
                apres=bilan)
    return bilan


def caler_echelle(s: Session, page: PagePlan, n: float, commun: CommunDef, acteur: str = "utilisateur") -> dict:
    avant = {"echelle": page.echelle, "source": (page.infos or {}).get("echelle_source")}
    page.echelle = n
    page.infos = dict(page.infos or {}) | {"echelle_source": CALAGE_UTILISATEUR}
    journaliser(s, acteur=acteur, action=f"calage de l'échelle page {page.num_page}", projet_id=page.fichier.projet_id,
                avant=avant, apres={"echelle": n})
    for q in s.scalars(select(QuestionAssistant).where(QuestionAssistant.objet == f"page:{page.id}:echelle",
                                                       QuestionAssistant.statut == "ouverte")):
        q.statut, q.valeur_retenue = "répondue", f"1/{nombre_fr(n, 1)}"
    return analyser_page(s, page, commun, acteur)
