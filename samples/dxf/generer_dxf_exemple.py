"""Génère samples/dxf/logement_T3.dxf : le logement de référence comme un export de CAO (unités mm).

Calques : A-MURS (murs et cloisons, polylignes fermées), A-MENUISERIES (blocs de portes : battant + arc ;
vitrages), MOBILIER, COTES (entités DIMENSION), TEXTES (noms et surfaces des pièces), CARTOUCHE.
Les portes sont des INSERT d'un bloc « PORTE » (orientation et largeur par insertion) pour éprouver l'éclatement.
"""
from __future__ import annotations

import sys
from pathlib import Path

import ezdxf
from shapely.geometry import box
from shapely.ops import unary_union

ICI = Path(__file__).parent
sys.path.insert(0, str(ICI.parent / "pdf"))
import generer_plans_reference as g  # noqa: E402

MM = 1000.0


def generer(chemin: Path = ICI / "logement_T3.dxf") -> Path:
    doc = ezdxf.new("R2018", setup=True)
    doc.header["$INSUNITS"] = 4  # millimètres
    for nom, couleur in [("A-MURS", 7), ("A-MENUISERIES", 3), ("MOBILIER", 8), ("COTES", 1), ("TEXTES", 5),
                         ("CARTOUCHE", 7)]:
        doc.layers.add(nom, color=couleur)
    msp = doc.modelspace()
    # bloc de porte unitaire (largeur 1 000 mm, ouverture vers +y), mis à l'échelle à l'insertion
    bloc = doc.blocks.new("PORTE")
    bloc.add_line((0, 0), (0, 1000), dxfattribs={"layer": "A-MENUISERIES"})
    bloc.add_arc((0, 0), 1000, 0, 90, dxfattribs={"layer": "A-MENUISERIES"})

    pieces = {"Chambre 1": box(0, 0, 3.60, 4.00), "Séjour": box(3.67, 0, 9.67, 4.00).union(box(7.67, 4.00, 9.67, 7.07)),
              "Cuisine": box(9.74, 0, 12.24, 4.00), "Chambre 2": box(0, 4.07, 3.20, 7.07),
              "Salle de bain": box(3.27, 4.07, 5.47, 7.07), "Entrée": box(5.54, 4.07, 7.60, 7.07),
              "WC": box(9.74, 4.07, 10.94, 7.07), "Cellier": box(11.01, 4.07, 12.24, 7.07)}
    murs = [(-0.2, -0.2, 12.44, 0), (-0.2, 7.07, 12.44, 7.27), (-0.2, 0, 0, 7.07), (12.24, 0, 12.44, 7.07),
            (3.60, 0, 3.67, 4.00), (0, 4.00, 7.60, 4.07), (7.60, 4.00, 7.67, 7.07), (3.20, 4.07, 3.27, 7.07),
            (5.47, 4.07, 5.54, 7.07), (9.67, 0, 9.74, 7.07), (9.74, 4.00, 12.24, 4.07), (10.94, 4.07, 11.01, 7.07)]
    portes = [((3.60, 2.50, 3.67, 3.33), -1), ((1.00, 4.00, 1.83, 4.07), -1), ((5.47, 5.00, 5.54, 5.73), +1),
              ((6.00, 4.00, 6.93, 4.07), +1), ((9.67, 5.00, 9.74, 5.73), +1), ((11.20, 4.00, 11.93, 4.07), +1),
              ((6.00, 7.07, 6.93, 7.27), -1)]
    passage = (9.67, 1.00, 9.74, 2.40)
    fenetres = [(1.20, -0.2, 2.40, 0), (5.00, -0.2, 7.40, 0), (12.24, 1.50, 12.44, 2.50), (1.00, 7.07, 2.20, 7.27),
                (4.00, 7.07, 4.60, 7.27), (8.20, 7.07, 9.20, 7.27)]
    forme = unary_union([box(*m) for m in murs]).difference(
        unary_union([box(*b) for b, _ in portes] + [box(*passage)] + [box(*f) for f in fenetres]))
    for poly in getattr(forme, "geoms", [forme]):
        for anneau in [poly.exterior, *poly.interiors]:
            msp.add_lwpolyline([(x * MM, y * MM) for x, y in anneau.coords], close=True,
                               dxfattribs={"layer": "A-MURS"})
    for (x0, y0, x1, y1), sens in portes:
        horizontal = (x1 - x0) > (y1 - y0)
        largeur = (x1 - x0) if horizontal else (y1 - y0)
        # bloc : charnière à l'origine, battant vers +y, second jambage en +x ; on oriente selon le mur et la pièce
        if horizontal:
            pos, rot = ((x0, y1), 0) if sens > 0 else ((x1, y0), 180)
        else:
            pos, rot = ((x1, y1), -90) if sens > 0 else ((x0, y0), 90)
        msp.add_blockref("PORTE", (pos[0] * MM, pos[1] * MM),
                         dxfattribs={"layer": "A-MENUISERIES", "xscale": largeur, "yscale": largeur,
                                     "rotation": rot})
    for x0, y0, x1, y1 in fenetres:
        for t in (1 / 3, 2 / 3):
            if (x1 - x0) > (y1 - y0):
                y = y0 + (y1 - y0) * t
                msp.add_line((x0 * MM, y * MM), (x1 * MM, y * MM), dxfattribs={"layer": "A-MENUISERIES"})
            else:
                x = x0 + (x1 - x0) * t
                msp.add_line((x * MM, y0 * MM), (x * MM, y1 * MM), dxfattribs={"layer": "A-MENUISERIES"})
    for x0, y0, x1, y1 in [(0.4, 0.5, 2.0, 2.5), (5.5, 1.5, 7.5, 2.5), (9.9, 3.3, 12.1, 3.9)]:
        msp.add_lwpolyline([(x0 * MM, y0 * MM), (x1 * MM, y0 * MM), (x1 * MM, y1 * MM), (x0 * MM, y1 * MM)],
                           close=True, dxfattribs={"layer": "MOBILIER"})
    for a, b in [((0, 0), (3600, 0)), ((3670, 0), (9670, 0)), ((9740, 0), (12240, 0))]:
        msp.add_linear_dim(base=(0, -1200), p1=a, p2=b, dimstyle="EZDXF", dxfattribs={"layer": "COTES"}).render()
    for nom, poly in pieces.items():
        c = poly.representative_point() if nom != "Séjour" else box(3.67, 0, 9.67, 4.0).centroid
        msp.add_text(nom, height=180, dxfattribs={"layer": "TEXTES"}).set_placement(
            (c.x * MM, c.y * MM + 150), align=ezdxf.enums.TextEntityAlignment.MIDDLE_CENTER)
        msp.add_text(f"{poly.area:.2f} m²".replace(".", ","), height=120, dxfattribs={"layer": "TEXTES"}).set_placement(
            (c.x * MM, c.y * MM - 150), align=ezdxf.enums.TextEntityAlignment.MIDDLE_CENTER)
    msp.add_text("Logement T3 - RDC", height=250, dxfattribs={"layer": "CARTOUCHE"}).set_placement((14000, -2000))
    chemin.parent.mkdir(parents=True, exist_ok=True)
    doc.saveas(chemin)
    return chemin


def ajouter_reference(reference: Path, nom: str = "logement_T3.dxf", source: str = "logement_T3_1-50.pdf") -> None:
    """Ajoute le DXF au banc (mêmes pièces et surfaces que le plan PDF d'origine)."""
    import openpyxl
    cl = openpyxl.load_workbook(reference)
    plans, pieces = cl["plans"], cl["pieces"]
    lignes_plans = [r for r in plans.iter_rows(min_row=2, values_only=True) if r[0] and r[0] != nom]
    lignes_pieces = [r for r in pieces.iter_rows(min_row=2, values_only=True) if r[0] and r[0] != nom]
    lignes_plans.append((nom, 1, None, "export DXF de synthèse (mm, calques, blocs) : samples/dxf/generer_dxf_exemple.py"))
    lignes_pieces += [(nom, 1, p, surf) for f, _, p, surf in list(lignes_pieces) if f == source]
    for feuille, lignes in ((plans, lignes_plans), (pieces, lignes_pieces)):
        feuille.delete_rows(2, feuille.max_row)
        for r in lignes:
            feuille.append(list(r))
    cl.save(reference)


if __name__ == "__main__":
    print(generer())
    ajouter_reference(Path(__file__).resolve().parents[2] / "benchmark" / "reference.xlsx")
