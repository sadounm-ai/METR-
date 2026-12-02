import os
import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RACINE / "backend"))
os.environ.setdefault("LLM_ENABLED", "false")

import pytest


@pytest.fixture(scope="session")
def ifc_exemple(tmp_path_factory):
    sys.path.insert(0, str(RACINE / "samples" / "ifc"))
    from generer_ifc_exemple import generer
    return generer(tmp_path_factory.mktemp("ifc") / "logement_exemple.ifc")


@pytest.fixture(scope="session")
def catalogue():
    from app.rules_engine.chargeur import charger_dossier
    return charger_dossier(RACINE / "rules")


@pytest.fixture(scope="session")
def pdf_exemple(tmp_path_factory):
    sys.path.insert(0, str(RACINE / "samples" / "pdf"))
    from generer_pdf_exemple import generer
    return generer(tmp_path_factory.mktemp("pdf") / "plan_exemple.pdf")


@pytest.fixture()
def client(tmp_path):
    from fastapi.testclient import TestClient

    from app.core.config import Settings
    from app.main import creer_app
    cfg = Settings(data_dir=tmp_path, database_url=f"sqlite:///{(tmp_path / 'test.db').as_posix()}",
                   rules_dir=RACINE / "rules")
    with TestClient(creer_app(cfg)) as c:
        yield c


@pytest.fixture(scope="session")
def recalculer(tmp_path_factory):
    """Recalcule un classeur avec LibreOffice (vraies formules) et le relit en valeurs."""
    import shutil
    import subprocess
    if not shutil.which("soffice"):
        pytest.skip("LibreOffice absent : recalcul des formules impossible")
    import openpyxl
    profil = tmp_path_factory.mktemp("lo_profil")

    def _recalculer(chemin):
        sortie = chemin.parent / "recalcule"
        sortie.mkdir(exist_ok=True)
        subprocess.run(["soffice", "--headless", "--norestore", f"-env:UserInstallation=file://{profil}",
                        "--convert-to", "xlsx", "--outdir", str(sortie), str(chemin)],
                       check=True, capture_output=True, timeout=180)
        return openpyxl.load_workbook(sortie / chemin.name, data_only=True)
    return _recalculer


@pytest.fixture(scope="session")
def dpgf_exemples(tmp_path_factory):
    sys.path.insert(0, str(RACINE / "samples" / "dpgf"))
    from generer_dpgf_exemples import generer
    d = tmp_path_factory.mktemp("dpgf")
    reference = generer(d, d / "reference_dpgf.xlsx")
    return d, reference
