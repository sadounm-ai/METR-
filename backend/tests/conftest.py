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
