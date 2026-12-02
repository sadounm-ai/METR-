import sqlite3

from sqlalchemy import inspect

from app.core.db import get_engine, init_engine


def test_ajout_colonnes_base_lot1(tmp_path):
    chemin = tmp_path / "ancienne.db"
    with sqlite3.connect(chemin) as c:  # table page_plan telle qu'au lot 1 (sans « infos »)
        c.execute("CREATE TABLE page_plan (id INTEGER PRIMARY KEY, fichier_id INTEGER, num_page INTEGER, "
                  "libelle VARCHAR(200), echelle FLOAT, matrice_transformation JSON, largeur FLOAT, hauteur FLOAT, "
                  "statut_detection VARCHAR(40))")
        c.execute("INSERT INTO page_plan (fichier_id, num_page, libelle) VALUES (1, 1, 'Page 1')")
    init_engine(f"sqlite:///{chemin.as_posix()}")
    colonnes = {c["name"] for c in inspect(get_engine()).get_columns("page_plan")}
    assert "infos" in colonnes
    with sqlite3.connect(chemin) as c:
        assert c.execute("SELECT libelle FROM page_plan").fetchone()[0] == "Page 1"
