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
