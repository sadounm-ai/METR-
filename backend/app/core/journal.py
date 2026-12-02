"""Journal de traçabilité : toute action (utilisateur, assistant, système) y est écrite."""
from __future__ import annotations

import json
from typing import Any

from sqlalchemy.orm import Session

from app.models import Journal


def journaliser(s: Session, *, acteur: str, action: str, projet_id: int | None = None,
                avant: Any = None, apres: Any = None) -> Journal:
    entree = Journal(
        projet_id=projet_id,
        acteur=acteur,
        action=action,
        avant=None if avant is None else json.dumps(avant, ensure_ascii=False, default=str),
        apres=None if apres is None else json.dumps(apres, ensure_ascii=False, default=str),
    )
    s.add(entree)
    return entree
