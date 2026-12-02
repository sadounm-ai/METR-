"""Rattachement ouvrage ↔ article de DPGF : cas écrits à la main."""
import pytest

from app.dpgf.rattachement import ArticleCandidat, proposer, scorer


def art(code, libelle, unite="m2", chapitre=""):
    return ArticleCandidat(id=hash(code) % 10000, code=code, libelle=libelle, unite=unite, chapitre=chapitre)


@pytest.fixture()
def regles(catalogue):
    return {r.code: r for r in catalogue.lots["peinture"].regles}


def test_finition_preferee_a_la_preparation(catalogue, regles):
    voc = catalogue.commun.rattachement
    prepa = art("1", "Lessivage, rebouchage et ponçage des murs et plafonds")
    fini = art("2", "Peinture acrylique mate deux couches sur murs et cloisons des pièces sèches")
    assert scorer(regles["peinture.murs.seches"], fini, voc).score > scorer(regles["peinture.murs.seches"], prepa, voc).score


@pytest.mark.parametrize("libelle,unite,regle,exclu", [
    ("Peinture pliolite sur façades enduites", "m2", "peinture.murs.seches", True),           # autre support
    ("Peinture satinée sur murs des pièces humides", "m2", "peinture.murs.seches", True),     # type contraire
    ("Peinture sur plinthes bois", "ml", "peinture.boiseries.portes", True),                 # unité et support
    ("Peinture des radiateurs", "U", "peinture.murs.seches", True),                          # unité
    ("Plafonds : peinture mate", "m2", "peinture.plafonds.humides", False),                  # générique : possible
])
def test_exclusions(catalogue, regles, libelle, unite, regle, exclu):
    r = scorer(regles[regle], art("x", libelle, unite), catalogue.commun.rattachement)
    assert (r.score == 0) is exclu, r.justification


@pytest.mark.parametrize("libelle,regle", [
    ("Murs pièces d'eau : peinture glycéro satinée", "peinture.murs.humides"),
    ("Idem plafonds locaux humides", "peinture.plafonds.humides"),
    ("Peinture en sous-face de plafonds, locaux secs", "peinture.plafonds.seches"),
    ("Peinture acrylique satinée lessivable sur murs des pièces humides (salles de bains, WC, cuisines)",
     "peinture.murs.humides"),
])
def test_vocabulaire(catalogue, regles, libelle, regle):
    r = scorer(regles[regle], art("x", libelle), catalogue.commun.rattachement)
    assert r.score >= catalogue.commun.rattachement.seuil_proposition, r.justification
    assert "✓" in r.justification


def test_proposer_meilleur_et_alternatives(catalogue, regles):
    articles = [art("A", "Lessivage des murs"), art("B", "Peinture mate sur murs des pièces sèches"),
                art("C", "Peinture sur murs des locaux humides"), art("D", "Nettoyage", "ens")]
    p = proposer([regles["peinture.murs.seches"]], articles, catalogue.commun.rattachement)
    meilleur, *alternatives = p["peinture.murs.seches"]
    assert meilleur.article.code == "B"
    assert [a.article.code for a in alternatives] == ["A"]  # C exclu (humide), D exclu (unité)


def test_aucune_proposition_sous_le_seuil(catalogue, regles):
    p = proposer([regles["peinture.boiseries.portes"]], [art("Z", "Échafaudage", "ens")], catalogue.commun.rattachement)
    assert p["peinture.boiseries.portes"] == []
