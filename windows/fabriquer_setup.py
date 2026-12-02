"""Fabrique le vrai installeur Windows : paquets/MetreLocal-Setup-<version>.exe (NSIS), entièrement hors ligne.

Contenu : l'application (code, règles, exemples, interface compilée), Python 3.12 « embarquable » officiel, les
bibliothèques aux versions testées (backend/contraintes-windows.txt) en binaires Windows, et le runtime Microsoft
Visual C++ (msvcp140*.dll) dont ifcopenshell, PyMuPDF et onnxruntime ont besoin sur un Windows neuf.
Fonctionne sous Linux (makensis) comme sous Windows (NSIS 3 installé).

    python windows/fabriquer_setup.py [--version 0.6.0] [--sans-compilation]
"""
from __future__ import annotations

import argparse
import hashlib
import shutil
import subprocess
import sys
import urllib.request
import zipfile
from pathlib import Path

RACINE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).parent))
from fabriquer_paquet import compiler_interface  # noqa: E402

PYTHON_EMBED = ("https://www.python.org/ftp/python/3.12.10/python-3.12.10-embed-amd64.zip",
                "4acbed6dd1c744b0376e3b1cf57ce906f9dc9e95e68824584c8099a63025a3c3")  # signature Sigstore python.org
MSVC_RUNTIME = "msvc-runtime==14.51.36231"   # DLL redistribuables Microsoft Visual C++ 2015-2022
DLL_RUNTIME = ("msvcp140.dll", "msvcp140_1.dll", "msvcp140_2.dll", "concrt140.dll", "vcomp140.dll",
               "vcruntime140.dll", "vcruntime140_1.dll")
SUPPLEMENTS_WINDOWS = ["colorama==0.4.6"]     # dépendance de click propre à Windows
# Parties de l'application installées (relatif à la racine du dépôt)
INCLUS = ["backend/app", "rules", "samples/ifc", "samples/pdf", "samples/dxf", "samples/dpgf", "frontend/dist",
          "windows/MetreLocal.bat", "windows/arreter.ps1", "windows/metrelocal.ico", "windows/LISEZMOI-setup.txt",
          ".env.example", "README.md", "docs/DECISIONS.md"]


def telecharger(url: str, cible: Path, sha256: str) -> Path:
    if not cible.exists():
        print(f"Téléchargement {url}")
        urllib.request.urlretrieve(url, cible)
    obtenu = hashlib.sha256(cible.read_bytes()).hexdigest()
    if obtenu != sha256:
        cible.unlink()
        raise SystemExit(f"Empreinte SHA-256 incorrecte pour {url}")
    return cible


def pip_windows(arguments: list[str]) -> None:
    subprocess.run([sys.executable, "-m", "pip", "--disable-pip-version-check", *arguments, "--only-binary=:all:",
                    "--platform", "win_amd64", "--python-version", "3.12", "--implementation", "cp",
                    "--abi", "cp312", "--abi", "abi3", "--abi", "none"], check=True)


def preparer(source: Path, cache: Path) -> None:
    if source.exists():
        shutil.rmtree(source)
    source.mkdir(parents=True)
    cache.mkdir(parents=True, exist_ok=True)
    # 1. Python embarqué
    python = source / "python"
    with zipfile.ZipFile(telecharger(*PYTHON_EMBED[:1], cache / "python-embed.zip", PYTHON_EMBED[1])) as z:
        z.extractall(python)
    # chemins de recherche : bibliothèque standard, site-packages, code de l'application ; « import site » actif
    (python / "python312._pth").write_text(
        "python312.zip\n.\nLib\\site-packages\n..\\backend\nimport site\n", encoding="ascii")
    # 2. Bibliothèques aux versions testées (binaires Windows), sans résolution : la liste figée est complète
    contraintes = [l for l in (RACINE / "backend" / "contraintes-windows.txt").read_text(encoding="utf-8").splitlines()
                   if l and not l.startswith("#")]
    liste = cache / "liste-windows.txt"
    liste.write_text("\n".join(contraintes + SUPPLEMENTS_WINDOWS) + "\n", encoding="utf-8")
    pip_windows(["install", "-q", "--no-deps", "--target", str(python / "Lib" / "site-packages"), "-r", str(liste)])
    # 3. Runtime Visual C++ à côté de python.exe (premier dossier où Windows cherche les DLL)
    roues = cache / "msvc"
    pip_windows(["download", "-q", "--no-deps", "-d", str(roues), MSVC_RUNTIME])
    with zipfile.ZipFile(next(roues.glob("msvc_runtime-*.whl"))) as z:
        for nom in z.namelist():
            if "/data/" in nom and "/Scripts/" not in nom and Path(nom).name in DLL_RUNTIME:
                (python / Path(nom).name).write_bytes(z.read(nom))
    manquantes = [d for d in DLL_RUNTIME if not (python / d).exists()]
    if manquantes:
        raise SystemExit(f"DLL du runtime absentes : {manquantes}")
    for p in python.rglob("__pycache__"):
        shutil.rmtree(p, ignore_errors=True)
    # 4. Application
    for rel in INCLUS:
        src, dst = RACINE / rel, source / rel
        if not src.exists():
            raise SystemExit(f"Absent : {rel}")
        dst.parent.mkdir(parents=True, exist_ok=True)
        if src.is_dir():
            shutil.copytree(src, dst, ignore=shutil.ignore_patterns("__pycache__", "*.pyc", ".cache"))
        else:
            shutil.copy2(src, dst)
    (source / "windows" / "LISEZMOI-setup.txt").rename(source / "windows" / "LISEZMOI.txt")
    interdits = [n for n in (".env", "data", ".venv") if (source / n).exists()]
    if interdits:
        raise SystemExit(f"Interdit dans l'installeur : {interdits}")


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--version", default="0.6.0")
    p.add_argument("--sans-compilation", action="store_true", help="utiliser frontend/dist tel quel")
    p.add_argument("--travail", type=Path, default=RACINE / "paquets" / "setup")
    a = p.parse_args()
    makensis = shutil.which("makensis")
    if makensis is None:
        raise SystemExit("makensis introuvable : installez NSIS 3 (apt install nsis, ou nsis.sourceforge.io)")
    if not a.sans_compilation:
        compiler_interface()
    source = a.travail / "MetreLocal"
    preparer(source, a.travail / "cache")
    sortie = RACINE / "paquets" / f"MetreLocal-Setup-{a.version}.exe"
    subprocess.run([makensis, "-V2", "-INPUTCHARSET", "UTF8", f"-DVERSION={a.version}", f"-DSOURCE={source}",
                    f"-DSORTIE={sortie}", str(Path(__file__).parent / "MetreLocal.nsi")], check=True)
    empreinte = hashlib.sha256(sortie.read_bytes()).hexdigest()
    (sortie.parent / (sortie.name + ".sha256")).write_text(f"{empreinte}  {sortie.name}\n", encoding="ascii")
    print(f"Installeur : {sortie} ({sortie.stat().st_size / 1e6:.0f} Mo)\nSHA-256 : {empreinte}")


if __name__ == "__main__":
    main()
