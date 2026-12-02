"""Configuration lue dans le fichier .env (jamais de secret dans le code)."""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

RACINE = Path(__file__).resolve().parents[3]


def _bool(valeur: str | None, defaut: bool = False) -> bool:
    if valeur is None or valeur == "":
        return defaut
    return valeur.strip().lower() in {"1", "true", "vrai", "oui", "yes", "on"}


def _chemin(valeur: str | None, defaut: Path) -> Path:
    if not valeur:
        return defaut
    p = Path(valeur)
    return p if p.is_absolute() else (RACINE / p).resolve()


@dataclass
class Settings:
    data_dir: Path
    database_url: str
    rules_dir: Path
    llm_enabled: bool = False
    llm_provider: str = "anthropic"
    anthropic_api_key: str = field(default="", repr=False)
    llm_model: str = ""
    llm_effort: str = "medium"
    llm_max_tours: int = 8
    ollama_url: str = ""
    ollama_model: str = ""
    oda_converter_path: str = ""
    frontend_url: str = "http://localhost:5173"


def charger_settings() -> Settings:
    load_dotenv(RACINE / ".env", override=False)
    data_dir = _chemin(os.getenv("DATA_DIR"), RACINE / "data")
    data_dir.mkdir(parents=True, exist_ok=True)
    db_url = os.getenv("DATABASE_URL") or f"sqlite:///{(data_dir / 'metrelocal.db').as_posix()}"
    return Settings(
        data_dir=data_dir,
        database_url=db_url,
        rules_dir=_chemin(os.getenv("RULES_DIR"), RACINE / "rules"),
        llm_enabled=_bool(os.getenv("LLM_ENABLED"), False),
        llm_provider=os.getenv("LLM_PROVIDER", "anthropic"),
        anthropic_api_key=os.getenv("ANTHROPIC_API_KEY", ""),
        llm_model=os.getenv("LLM_MODEL", ""),
        llm_effort=os.getenv("LLM_EFFORT", "medium"),
        llm_max_tours=int(os.getenv("LLM_MAX_TOURS", "8") or 8),
        ollama_url=os.getenv("OLLAMA_URL", ""),
        ollama_model=os.getenv("OLLAMA_MODEL", ""),
        oda_converter_path=os.getenv("ODA_CONVERTER_PATH", ""),
        frontend_url=os.getenv("FRONTEND_URL", "http://localhost:5173"),
    )


settings = charger_settings()
