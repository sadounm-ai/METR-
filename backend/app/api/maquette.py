"""Visionneuse 3D (EF-63) : murs et dalles extrudés depuis les géométries du métré (affichage seulement)."""
from __future__ import annotations

from fastapi import APIRouter, Depends
from shapely import wkt
from shapely.geometry import Polygon
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import catalogue, projet_ou_404
from app.core.db import get_session
from app.metre.service import _hauteur_mur, murs_du_projet, ouvertures_du_projet, pieces_du_projet
from app.models import Fichier, LigneMetre, PagePlan

router = APIRouter(prefix="/api/projets", tags=["3D"])


def _anneau(coords) -> list[list[float]]:
    pts = [[round(x, 4), round(y, 4)] for x, y in list(coords)[:-1]]
    return pts


@router.get("/{projet_id}/maquette3d")
def maquette(projet_id: int, s: Session = Depends(get_session), cat=Depends(catalogue)):
    """Pièces (dalle à leur contour, hauteur = HSP), murs (emprise extrudée à la hauteur retenue par le métré),
    baies ; niveaux empilés dans l'ordre de commun.yaml. Chaque volume porte ses lignes de métré."""
    projet_ou_404(s, projet_id)
    commun = cat.commun
    v3d = commun.visionneuse_3d
    pieces, murs, ouvertures = pieces_du_projet(s, projet_id), murs_du_projet(s, projet_id), ouvertures_du_projet(s, projet_id)
    geometries = {p.id: wkt.loads(p.geometrie) for p in pieces}
    pages = list(s.execute(select(PagePlan, Fichier).join(Fichier).where(Fichier.projet_id == projet_id)).all())
    utiles = {p.page_id for p in pieces} | {m.page_id for m in murs}
    ordre = {n: i for i, n in enumerate(v3d.ordre_niveaux)}
    pages = sorted([(pg, f) for pg, f in pages if pg.id in utiles],
                   key=lambda x: (ordre.get(x[1].niveau or "", len(ordre)), x[1].id, x[0].num_page))
    lignes: dict[tuple[str, int], list[int]] = {}
    for lid, pid, mid in s.execute(select(LigneMetre.id, LigneMetre.piece_id, LigneMetre.mur_id)
                                   .where(LigneMetre.projet_id == projet_id)):
        if mid:
            lignes.setdefault(("mur", mid), []).append(lid)
        elif pid:
            lignes.setdefault(("piece", pid), []).append(lid)
    hauteurs_murs = {m.id: _hauteur_mur(m, pieces, geometries, commun.hsp_par_defaut)[0] for m in murs}
    niveaux, z = [], 0.0
    for pg, f in pages:
        h = max([p.hsp or commun.hsp_par_defaut for p in pieces if p.page_id == pg.id]
                + [hauteurs_murs[m.id] for m in murs if m.page_id == pg.id], default=commun.hsp_par_defaut)
        niveaux.append({"page_id": pg.id, "libelle": f"{f.niveau or f.nom} – {pg.libelle}", "altitude": round(z, 3)})
        z += h + v3d.epaisseur_dalle_m
    sortie_pieces = []
    for p in pieces:
        g = geometries[p.id]
        if not isinstance(g, Polygon):
            continue
        sortie_pieces.append({"id": p.id, "nom": p.nom, "numero": p.numero, "page_id": p.page_id, "type": p.type,
                              "hsp": p.hsp or commun.hsp_par_defaut, "contour": _anneau(g.exterior.coords),
                              "trous": [_anneau(i.coords) for i in g.interiors], "confiance": p.confiance,
                              "lignes": lignes.get(("piece", p.id), [])})
    sortie_murs = []
    for m in murs:
        emprise = wkt.loads(m.emprise) if m.emprise else wkt.loads(m.geometrie_axe).buffer((m.epaisseur or 0.1) / 2,
                                                                                          cap_style="flat")
        if not isinstance(emprise, Polygon) or emprise.is_empty:
            continue
        sortie_murs.append({"id": m.id, "nom": (m.attributs or {}).get("nom") or f"Mur {m.id}", "type": m.type,
                            "page_id": m.page_id, "hauteur": hauteurs_murs[m.id], "contour": _anneau(emprise.exterior.coords),
                            "lignes": lignes.get(("mur", m.id), [])})
    sortie_ouv = [{"id": o.id, "nom": o.nom, "type": o.type, "page_id": o.page_id, "allege": o.allege or 0.0,
                   "hauteur": o.hauteur, "contour": _anneau(wkt.loads(o.geometrie).exterior.coords)}
                  for o in ouvertures if o.geometrie and isinstance(wkt.loads(o.geometrie), Polygon)]
    return {"niveaux": niveaux, "pieces": sortie_pieces, "murs": sortie_murs, "ouvertures": sortie_ouv}
