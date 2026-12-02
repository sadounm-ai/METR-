import pymupdf
import pytest

from app.importers.pdf.extraction import extraire_page


@pytest.fixture()
def pdf(tmp_path):
    doc = pymupdf.open()
    page = doc.new_page(width=600, height=400)
    page.draw_line((50, 50), (250, 50), width=1.0)                  # mur (épais)
    page.draw_line((50, 80), (250, 80), width=0.2)                  # mobilier (fin)
    page.draw_rect(pymupdf.Rect(300, 50, 400, 150), width=0.8)       # rectangle épais → 4 segments murs
    page.draw_polyline([(50, 200), (150, 200), (150, 220), (50, 220)], color=None, fill=(0.3, 0.3, 0.3),
                       closePath=True)                               # poché gris foncé
    page.draw_polyline([(200, 200), (300, 200), (300, 220)], color=None, fill=(0.95, 0.95, 0.95),
                       closePath=True)                               # aplat clair : pas un mur
    page.draw_bezier((400, 300), (420, 280), (440, 280), (460, 300), width=0.2)  # arc
    xref = doc.add_ocg("A-MURS")
    page.draw_line((50, 350), (250, 350), width=0.1, oc=xref)        # fin mais calque murs
    page.insert_text((60, 120), "Séjour", fontsize=12)
    page.insert_text((60, 140), "Échelle 1/50", fontsize=8)
    chemin = tmp_path / "t.pdf"
    doc.save(chemin)
    return chemin


def test_extraction(pdf, catalogue):
    prim = extraire_page(pdf, 1, catalogue.commun.detection_plan)
    assert (prim.largeur, prim.hauteur) == (600, 400)
    murs = [s for s in prim.segments if s.mur]
    assert len(prim.segments) >= 9
    epais = [s for s in murs if s.epaisseur == pytest.approx(1.0)]
    assert len(epais) == 1 and epais[0].longueur == pytest.approx(200)
    assert not any(s.mur for s in prim.segments if s.epaisseur == pytest.approx(0.2))
    assert len([s for s in murs if s.epaisseur == pytest.approx(0.8)]) == 4
    assert any(s.calque == "A-MURS" and s.mur for s in prim.segments)
    poches = [r for r in prim.remplissages if r.poche]
    assert len(poches) == 1 and len(poches[0].contour) >= 4
    assert len([s for s in murs if s.epaisseur == 0.0]) >= 4  # contours du poché
    assert len(prim.courbes) == 1
    textes = {t.texte for t in prim.textes}
    assert {"Séjour", "Échelle 1/50"} <= textes
    sejour = next(t for t in prim.textes if t.texte == "Séjour")
    assert sejour.x0 == pytest.approx(60, abs=1) and sejour.taille == pytest.approx(12, abs=0.5)


def test_page_tournee(tmp_path, catalogue):
    doc = pymupdf.open()
    page = doc.new_page(width=600, height=400)
    page.draw_line((50, 50), (250, 50), width=1.0)
    page.insert_text((60, 120), "Séjour", fontsize=12)
    page.set_rotation(90)
    chemin = tmp_path / "r.pdf"
    doc.save(chemin)
    prim = extraire_page(chemin, 1, catalogue.commun.detection_plan)
    # Repère de la page affichée (tournée) : 400 × 600, le trait horizontal devient vertical
    assert (prim.largeur, prim.hauteur) == (400, 600)
    (s,) = [s for s in prim.segments if s.mur]
    assert s.x1 == pytest.approx(s.x2) and abs(s.y2 - s.y1) == pytest.approx(200)
    (t,) = prim.textes
    assert abs(t.angle) == pytest.approx(90)
    pix = pymupdf.open(chemin)[0].get_pixmap()
    assert (pix.width, pix.height) == (400, 600)
