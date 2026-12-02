"""Point d'entrée FastAPI : `uvicorn app.main:app` depuis le dossier backend."""
from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from app.api import assistant, divers, dpgf, edition, exports, fichiers, metre, plans, projets, questions, chiffrage, maquette
from app.core.config import RACINE, Settings, charger_settings
from app.core.db import SessionLocal, init_engine
from app.metre.service import synchroniser_regles
from app.rules_engine.chargeur import charger_dossier

log = logging.getLogger("metrelocal")


def creer_app(cfg: Settings | None = None) -> FastAPI:
    cfg = cfg or charger_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        init_engine(cfg.database_url)
        app.state.catalogue = charger_dossier(cfg.rules_dir)
        with SessionLocal() as s:
            synchroniser_regles(s, app.state.catalogue)
            s.commit()
        log.info("Règles chargées : %s ; LLM activé : %s", ", ".join(app.state.catalogue.lots), cfg.llm_enabled)
        yield

    app = FastAPI(title="MétréLocal", version="0.1.0", lifespan=lifespan,
                  description="API locale de métré bâtiment assisté")
    app.state.settings = cfg
    app.add_middleware(CORSMiddleware, allow_origins=[cfg.frontend_url, "http://127.0.0.1:5173"],
                       allow_methods=["*"], allow_headers=["*"])
    for r in (divers.router, projets.router, fichiers.router, metre.router, plans.router, questions.router,
              edition.router, exports.router, dpgf.router, assistant.router, chiffrage.router,
              maquette.router):
        app.include_router(r)
    dist = RACINE / "frontend" / "dist"
    if dist.is_dir():  # interface compilée servie sur le même port (docker / démo)
        app.mount("/", StaticFiles(directory=Path(dist), html=True), name="interface")
    return app


app = creer_app()
