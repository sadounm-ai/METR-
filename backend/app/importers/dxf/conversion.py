"""Conversion DWG → DXF par ODA File Converter (gratuit) appelé en ligne de commande.

Syntaxe de l'outil : ODAFileConverter <dossier source> <dossier cible> <version> <type> <récursif> <audit> [filtre]
"""
from __future__ import annotations

import shutil
import subprocess
import tempfile
from pathlib import Path

VERSION_SORTIE = "ACAD2018"
DELAI_S = 300


class ErreurConversion(RuntimeError):
    pass


def convertir_dwg(dwg: Path, convertisseur: str, cible: Path | None = None) -> Path:
    if not convertisseur or not Path(convertisseur).exists():
        raise ErreurConversion(
            "ODA File Converter introuvable : installez-le (gratuit, opendesign.com) et indiquez son chemin dans .env "
            "(ODA_CONVERTER_PATH), ou exportez le plan en DXF depuis votre logiciel de CAO.")
    cible = cible or dwg.with_suffix(".dxf")
    with tempfile.TemporaryDirectory() as tmp:
        entree, sortie = Path(tmp, "entree"), Path(tmp, "sortie")
        entree.mkdir()
        sortie.mkdir()
        shutil.copy2(dwg, entree / dwg.name)
        try:
            r = subprocess.run([convertisseur, str(entree), str(sortie), VERSION_SORTIE, "DXF", "0", "1", "*.DWG"],
                               capture_output=True, text=True, timeout=DELAI_S)
        except subprocess.TimeoutExpired as exc:
            raise ErreurConversion(f"Conversion DWG trop longue (plus de {DELAI_S} s)") from exc
        except OSError as exc:
            raise ErreurConversion(f"ODA File Converter n'a pas pu être lancé : {exc}") from exc
        produits = list(sortie.glob("*.dxf")) + list(sortie.glob("*.DXF"))
        if not produits:
            raise ErreurConversion("La conversion DWG n'a produit aucun DXF"
                                   + (f" : {r.stderr.strip()[:300]}" if r.stderr.strip() else ""))
        shutil.move(str(produits[0]), cible)
    return cible
