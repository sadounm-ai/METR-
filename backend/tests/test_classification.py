import pytest

from app.detection.classification import classer_piece

CLASSES = {"humide": ["salle de bain", "sdb", "wc", "cuisine", "salle d'eau"],
           "seche": ["chambre", "sejour", "entree", "salle a manger"]}


@pytest.mark.parametrize("nom,attendu", [
    ("Chambre 1", "seche"), ("SÉJOUR", "seche"), ("Salle de bain", "humide"), ("SdB 2", "humide"),
    ("Salle d'eau", "humide"), ("WC", "humide"), ("Entrée", "seche"), ("Salle à manger", "seche"),
    ("Cellier", None), ("Cuisine / Séjour", None), ("", None), ("Chambrette", None),
])
def test_classer(nom, attendu):
    assert classer_piece(nom, CLASSES) == attendu
