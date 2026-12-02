"""Non-régression : la détection ne doit pas dépendre d'une échelle « ronde » (jonctions en T, murs en biais)."""
import random
import sys
from pathlib import Path

import pytest
from shapely.geometry import LineString

from app.detection.echelle import PT_EN_M
from app.detection.plan_vectoriel import EntreePlan, detecter
from app.importers.pdf.extraction import extraire_page

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "samples" / "pdf"))


@pytest.mark.parametrize("plan,n0,attendu", [("plan_rehabilitation", 50, 6), ("plan_logement", 50, 8),
                                             ("plan_bureaux", 100, 12)])
def test_pieces_stables_quelle_que_soit_l_echelle(tmp_path, catalogue, plan, n0, attendu):
    import generer_plans_reference as g
    chemin = tmp_path / "p.pdf"
    getattr(g, plan)(chemin)
    commun = catalogue.commun
    prim = extraire_page(chemin, 1, commun.detection_plan)
    rnd = random.Random(7)
    for n in [n0 * rnd.uniform(0.95, 1.05) for _ in range(8)]:
        k, h = n * PT_EN_M, prim.hauteur
        r = prim.transformer(lambda x, y: (k * x, k * (h - y)), k)
        res = detecter(EntreePlan([LineString([(s.x1, s.y1), (s.x2, s.y2)]) for s in r.segments if s.mur],
                                  [LineString([(s.x1, s.y1), (s.x2, s.y2)]) for s in r.segments if not s.mur],
                                  [c.points for c in r.courbes], r.textes), commun)
        assert len(res.pieces) == attendu, (n, [p.nom for p in res.pieces])
