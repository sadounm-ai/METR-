"""Fabrique l'archive d'installation Windows : MetreLocal-windows-AAAAMMJJ.zip (dossier paquets/).

Contenu : fichiers suivis par Git + interface compilée (frontend/dist), pour que le poste n'ait besoin ni de Git ni
de Node.js. Jamais inclus : .env (clé API), data/ (projets), .venv, node_modules, caches.

    python windows/fabriquer_paquet.py               # compile l'interface puis fabrique l'archive
    python windows/fabriquer_paquet.py --contraintes # régénère backend/contraintes-windows.txt (pip freeze)
"""
from __future__ import annotations

import argparse
import datetime
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

RACINE = Path(__file__).resolve().parents[1]
EXCLUS_FREEZE = ("uvloop", "pytest", "pluggy", "iniconfig", "playwright", "greenlet", "-e ")
INTERDITS = (".env", "data/", ".venv/", "node_modules/", ".outils/")


def regenerer_contraintes() -> None:
    sortie = subprocess.run([sys.executable, "-m", "pip", "freeze"], capture_output=True, text=True, check=True).stdout
    lignes = [l for l in sortie.splitlines() if l and not l.lower().startswith(EXCLUS_FREEZE)]
    entete = ["# Versions testées : contraintes de l'installeur Windows (pip install -r requirements.txt -c ce fichier).",
              "# Régénérer après une mise à jour des dépendances : python windows/fabriquer_paquet.py --contraintes"]
    (RACINE / "backend" / "contraintes-windows.txt").write_text("\n".join(entete + lignes) + "\n", encoding="utf-8")
    print(f"{len(lignes)} contraintes écrites")


def compiler_interface() -> None:
    npm = shutil.which("npm")
    if npm is None:
        raise SystemExit("npm introuvable : installez Node.js pour compiler l'interface")
    front = RACINE / "frontend"
    if not (front / "node_modules").is_dir():
        subprocess.run([npm, "ci", "--no-audit", "--no-fund"], cwd=front, check=True)
    subprocess.run([npm, "run", "build"], cwd=front, check=True)


def fabriquer(dossier: Path) -> Path:
    suivis = subprocess.run(["git", "ls-files", "-z"], cwd=RACINE, capture_output=True, check=True).stdout
    fichiers = [f for f in suivis.decode("utf-8").split("\0") if f]
    fichiers += [p.relative_to(RACINE).as_posix() for p in (RACINE / "frontend" / "dist").rglob("*") if p.is_file()]
    for f in fichiers:
        if f == ".env" or any(f.startswith(x) for x in INTERDITS if x.endswith("/")):
            raise SystemExit(f"Fichier interdit dans l'archive : {f}")
    if "frontend/dist/index.html" not in fichiers:
        raise SystemExit("Interface non compilée (frontend/dist/index.html absent)")
    dossier.mkdir(parents=True, exist_ok=True)
    cible = dossier / f"MetreLocal-windows-{datetime.date.today():%Y%m%d}.zip"
    with zipfile.ZipFile(cible, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for f in sorted(set(fichiers)):
            source = RACINE / f
            if source.is_file():
                z.write(source, f"MetreLocal/{f}")
    return cible


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--contraintes", action="store_true", help="régénérer backend/contraintes-windows.txt")
    p.add_argument("--sans-compilation", action="store_true", help="utiliser frontend/dist tel quel")
    p.add_argument("--dossier", type=Path, default=RACINE / "paquets")
    a = p.parse_args()
    if a.contraintes:
        regenerer_contraintes()
        return
    if not a.sans_compilation:
        compiler_interface()
    cible = fabriquer(a.dossier)
    print(f"Archive : {cible} ({cible.stat().st_size / 1e6:.1f} Mo)")


if __name__ == "__main__":
    main()
