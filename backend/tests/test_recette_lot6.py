"""Recette du lot 6 (CDC §7) : « un jeu de test par lot ajouté, tous verts ».

1. Chaque règle de chaque fichier de lot (rules/*.yaml) est exercée par au moins un test.
2. Sur l'IFC d'exemple, tous lots confondus, chaque total est égal au calcul fait à la main (aucune ligne non calculée).
"""
import re
from pathlib import Path

import pytest
import yaml

from conftest import RACINE

TOUS = ["peinture", "cloisons", "sols", "plinthes", "faience", "menuiseries_interieures", "menuiseries_exterieures"]

# Calculs à la main (IFC d'exemple, voir l'en-tête de test_lots_extensions.py)
TOTAUX_MAIN = {
    "plinthes.pieces": (14.0 - 0.9 - 0.8 - 0.7) + (18.0 - 0.9) + (9.0 - 0.8) + (5.6 - 0.7),       # 41,80 ml
    "faience.murs.salles_d_eau": 9.0 * 2.0 - 0.8 * 2.0,                                          # 16,40 m²
    "sols.carrelage": 2.0 * 2.5,                                                                 # 5,00 m²
    "sols.sol_souple": 4.0 * 3.0 + 5.0 * 4.0 + 1.9 * 0.9,                                        # 33,71 m²
    "cloisons.distribution": (4.0 * 2.7 - 0.9 * 2.04) + (4.0 * 2.7 - 0.8 * 2.04 - 0.7 * 2.04) + 0.9 * 2.7,  # 19,134
    "menuiseries_int.blocs_portes": 3,
    "menuiseries_ext.fenetres_nombre": 3,
    "menuiseries_ext.fenetres_surface": 1.2 * 1.25 + 0.6 * 0.6 + 1.0 * 1.25,                     # 3,11 m²
}


def test_chaque_regle_a_son_test():
    textes = "\n".join(p.read_text(encoding="utf-8") for p in Path(__file__).parent.glob("test_*.py")
                       if p.name != Path(__file__).name)
    manquantes = []
    for fichier in sorted((RACINE / "rules").glob("*.yaml")):
        donnees = yaml.safe_load(fichier.read_text(encoding="utf-8"))
        for r in (donnees or {}).get("regles", []):
            if not re.search(re.escape(r["code"]), textes):
                manquantes.append(f"{fichier.name}:{r['code']}")
    assert manquantes == []


def test_totaux_ifc_tous_lots(client, ifc_exemple):
    pid = client.post("/api/projets", json={"nom": "Recette lot 6", "lots": TOUS}).json()["id"]
    with open(ifc_exemple, "rb") as fh:
        client.post(f"/api/projets/{pid}/fichiers", files=[("fichiers", ("l.ifc", fh.read(), "x"))])
    bilan = client.post(f"/api/projets/{pid}/metre/calculer").json()
    assert bilan["non_calculees"] == []
    lignes = client.get(f"/api/projets/{pid}/metre").json()
    for code, attendu in TOTAUX_MAIN.items():
        obtenu = sum(l["quantite"] for l in lignes if l["regle_code"] == code)
        assert obtenu == pytest.approx(attendu, abs=1e-9), code
    # chaque ligne est traçable : formule détaillée et source (fichier – niveau)
    assert all(l["formule_detail"] and l["source"] for l in lignes)
