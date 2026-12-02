"""Mise à niveau légère du schéma SQLite : ajoute les colonnes nouvelles (nullable) aux tables existantes.

Suffisant tant que les évolutions sont des ajouts de colonnes ; Alembic prendra le relais avant la version 1.
"""
from __future__ import annotations

import logging

from sqlalchemy import Engine, inspect, text

from app.core.db import Base

log = logging.getLogger(__name__)


def mettre_a_niveau(engine: Engine) -> list[str]:
    ajoutees = []
    inspecteur = inspect(engine)
    with engine.begin() as cnx:
        for table in Base.metadata.sorted_tables:
            if not inspecteur.has_table(table.name):
                continue
            existantes = {c["name"] for c in inspecteur.get_columns(table.name)}
            for col in table.columns:
                if col.name in existantes:
                    continue
                type_sql = col.type.compile(dialect=engine.dialect)
                cnx.execute(text(f'ALTER TABLE "{table.name}" ADD COLUMN "{col.name}" {type_sql}'))
                ajoutees.append(f"{table.name}.{col.name}")
    if ajoutees:
        log.info("Colonnes ajoutées : %s", ", ".join(ajoutees))
    return ajoutees
