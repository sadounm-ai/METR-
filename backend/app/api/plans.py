"""Plans PDF vectoriels : calques extraits, calage d'échelle, relance de la détection."""
from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.api.deps import catalogue, reglages
from app.api.schemas import Calage
from app.core.db import get_session
from app.detection.echelle import PT_EN_M
from app.importers.sources import extraire_source
from app.importers.pdf.service import analyser_page, caler_echelle
from app.models import PagePlan

router = APIRouter(prefix="/api/pages", tags=["plans PDF"])


def _page_pdf(s: Session, page_id: int) -> PagePlan:
    page = s.get(PagePlan, page_id)
    if page is None:
        raise HTTPException(404, "Page introuvable")
    if page.fichier.type not in ("pdf", "image", "dxf", "dwg"):
        raise HTTPException(400, "Fonction réservée aux plans (PDF, image, DXF, DWG)")
    return page


@router.get("/{page_id}/calques")
def calques(page_id: int, s: Session = Depends(get_session), cat=Depends(catalogue), cfg=Depends(reglages)):
    """Primitives extraites, en points PDF (repère du rendu image), regroupées par calque d'affichage."""
    page = _page_pdf(s, page_id)
    calques_murs = ",".join((page.infos or {}).get("calques_murs") or [])
    cache = cfg.data_dir / "cache" / page.fichier.hash[:12] / f"p{page.num_page}_calques_{hashlib.md5(calques_murs.encode()).hexdigest()[:8]}.json"
    if cache.exists():
        return json.loads(cache.read_text(encoding="utf-8"))
    prim = extraire_source(page, cat.commun.detection_plan).prim
    plat = lambda segs: [round(v, 2) for x in segs for v in (x.x1, x.y1, x.x2, x.y2)]  # noqa: E731
    donnees = {
        "largeur": prim.largeur, "hauteur": prim.hauteur,
        "traits_murs": plat([x for x in prim.segments if x.mur]),
        "traits_autres": plat([x for x in prim.segments if not x.mur]),
        "courbes": [[round(v, 2) for p in c.points for v in p] for c in prim.courbes],
        "poches": [[round(v, 2) for p in r.contour for v in p] for r in prim.remplissages if r.poche],
        "textes": [{"texte": t.texte, "x0": t.x0, "y0": t.y0, "x1": t.x1, "y1": t.y1} for t in prim.textes],
    }
    cache.parent.mkdir(parents=True, exist_ok=True)
    cache.write_text(json.dumps(donnees), encoding="utf-8")
    return donnees


@router.post("/{page_id}/echelle")
def caler(page_id: int, c: Calage, s: Session = Depends(get_session), cat=Depends(catalogue)):
    page = _page_pdf(s, page_id)
    if c.echelle:
        n = c.echelle
    elif c.p1 and c.p2 and c.distance_m:
        longueur_pt = math.dist(c.p1, c.p2)
        if longueur_pt <= 0:
            raise HTTPException(422, "Les deux points sont confondus")
        n = c.distance_m / (longueur_pt * PT_EN_M)
    else:
        raise HTTPException(422, "Indiquez soit « echelle », soit p1, p2 et distance_m")
    bilan = caler_echelle(s, page, round(n, 3), cat.commun)
    s.commit()
    return {**bilan, "echelle_texte": bilan.get("echelle"), "echelle": n}


@router.post("/{page_id}/detecter")
def detecter(page_id: int, s: Session = Depends(get_session), cat=Depends(catalogue)):
    page = _page_pdf(s, page_id)
    bilan = analyser_page(s, page, cat.commun, acteur="utilisateur")
    s.commit()
    return bilan


@router.post("/{page_id}/vision")
def vision(page_id: int, s: Session = Depends(get_session), cat=Depends(catalogue), cfg=Depends(reglages)):
    """Lecture des étiquettes d'un plan scanné par l'IA (envoie l'image réduite du plan : action explicite)."""
    from app.assistant.llm import ErreurLLM
    from app.assistant.vision import lire_plan, preparer_image, textes_depuis_vision
    from app.core.journal import journaliser
    from app.importers.rendu import rendre
    from app.models import AppelLlm
    page = _page_pdf(s, page_id)
    if not cfg.llm_enabled:
        raise HTTPException(409, "Assistant IA désactivé (LLM_ENABLED=false) : aucune image n'est envoyée")
    if (page.infos or {}).get("nature") != "scan":
        raise HTTPException(409, "Réservé aux plans scannés (un plan vectoriel ou DXF porte déjà ses textes)")
    png = rendre(page, 1.0, cfg.data_dir / "cache" / page.fichier.hash[:12], cat.commun.detection_plan)
    image, cadre, taille = preparer_image(png)
    try:
        resultat, conso = lire_plan(cfg, image)
    except ErreurLLM as exc:
        raise HTTPException(502, str(exc)) from exc
    infos = page.infos or {}
    textes = textes_depuis_vision(resultat, cadre, taille, infos.get("largeur_pt", taille[0]),
                                  infos.get("hauteur_pt", taille[1]))
    page.infos = dict(infos) | {"textes_ia": textes}
    s.add(AppelLlm(projet_id=page.fichier.projet_id, fournisseur=conso["fournisseur"], modele=conso["modele"],
                   empreinte=conso["empreinte"], depuis_cache=conso["depuis_cache"],
                   jetons_entree=conso.get("jetons_entree", 0), jetons_sortie=conso.get("jetons_sortie", 0),
                   duree_s=conso.get("duree_s", 0.0), arret="vision"))
    journaliser(s, acteur="assistant", action=f"lecture du plan par l'IA (page {page.num_page})",
                projet_id=page.fichier.projet_id,
                apres={"pieces_lues": len(resultat.get("pieces", [])), "echelle": resultat.get("echelle"),
                       "image_envoyee_px": f"{len(image)} octets"})
    s.flush()
    bilan = analyser_page(s, page, cat.commun, acteur="assistant")
    s.commit()
    return {"pieces_lues": len(resultat.get("pieces", [])), "echelle_lue": resultat.get("echelle"), **bilan}


class CalquesMurs(BaseModel):
    calques: list[str]


@router.post("/{page_id}/calques-murs")
def calques_murs(page_id: int, d: CalquesMurs, s: Session = Depends(get_session), cat=Depends(catalogue)):
    """DXF/DWG : choix des calques qui contiennent les murs, puis nouvelle détection."""
    from app.core.journal import journaliser
    from app.metre.questions import ReponseInvalide, _repondre_page
    page = _page_pdf(s, page_id)
    if page.fichier.type not in ("dxf", "dwg"):
        raise HTTPException(400, "Réservé aux dessins DXF/DWG")
    try:
        avant, apres = _repondre_page(s, page, "calques", ", ".join(d.calques), cat.commun, "utilisateur")
    except ReponseInvalide as exc:
        raise HTTPException(422, str(exc)) from exc
    journaliser(s, acteur="utilisateur", action=f"calques de murs (page {page.num_page})",
                projet_id=page.fichier.projet_id, apres=apres)
    s.commit()
    return {"calques_murs": d.calques, "statut": page.statut_detection}
