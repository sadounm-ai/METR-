"""Lot 6 : un jeu de tests par lot ajouté (cloisons, sols, plinthes, faïence, menuiseries). Calculs à la main.

IFC d'exemple : Chambre 1 4,00 × 3,00 (P 14,00), Séjour 5,00 × 4,00 (P 18,00), Salle de bain 2,00 × 2,50 (P 9,00,
HSP 2,40), Cellier 1,90 × 0,90 (P 5,60) ; portes P1 0,90 × 2,04, P2 0,80 × 2,04, P3 0,70 × 2,04 ;
fenêtres F1 1,20 × 1,25 (allège 0,95), F2 0,60 × 0,60 (allège 1,50), F3 1,00 × 1,25 (allège 0,95) ;
cloisons IFC « Cloison 10 » de 2,70 m de haut : chambre/séjour 4,00 m (P1), chambre/nord 4,00 m (P2, P3),
salle de bain/cellier 0,90 m.
"""
import pytest

from app.metre.moteur import MurCalc, OuvertureCalc, PieceCalc, calculer, calculer_mur, calculer_ouverture

P1 = OuvertureCalc(1, "porte", "P1", 0.90, 2.04, 0.0)
P2 = OuvertureCalc(2, "porte", "P2", 0.80, 2.04, 0.0)
F2 = OuvertureCalc(5, "fenetre", "F2", 0.60, 0.60, 1.50)


def regle(catalogue, code):
    return catalogue.regle(code)


@pytest.fixture(scope="module")
def projet_ifc(tmp_path_factory, ifc_exemple):
    """Projet complet (tous les lots) sur l'IFC d'exemple, métré calculé."""
    from fastapi.testclient import TestClient

    from app.core.config import Settings
    from app.main import creer_app
    from conftest import RACINE
    d = tmp_path_factory.mktemp("lots")
    cfg = Settings(data_dir=d, database_url=f"sqlite:///{(d / 'l.db').as_posix()}", rules_dir=RACINE / "rules")
    with TestClient(creer_app(cfg)) as c:
        lots = ["peinture", "cloisons", "sols", "plinthes", "faience", "menuiseries_interieures",
                "menuiseries_exterieures"]
        pid = c.post("/api/projets", json={"nom": "Tous lots", "lots": lots}).json()["id"]
        with open(ifc_exemple, "rb") as fh:
            c.post(f"/api/projets/{pid}/fichiers", files=[("fichiers", ("l.ifc", fh.read(), "x"))])
        bilan = c.post(f"/api/projets/{pid}/metre/calculer").json()
        assert bilan["non_calculees"] == [], bilan
        yield c, pid, c.get(f"/api/projets/{pid}/metre").json()


def total(lignes, code, piece=None):
    return sum(l["quantite"] for l in lignes if l["regle_code"] == code and (piece is None or l["piece_nom"] == piece))


# --- Plinthes ---------------------------------------------------------------------------------------------------
def test_plinthes_unitaire(catalogue):
    piece = PieceCalc(1, "Chambre", 12.0, 14.0, 2.5, "seche", [P1, P2, F2])
    (l,) = calculer(regle(catalogue, "plinthes.pieces"), piece)
    assert l.quantite == pytest.approx(14.0 - 0.90 - 0.80)  # fenêtre non déduite
    assert "0,90" in l.formule_detail and l.quantite_brute == pytest.approx(14.0)


def test_plinthes_ifc(projet_ifc):
    _, _, lignes = projet_ifc
    assert total(lignes, "plinthes.pieces", "Chambre 1") == pytest.approx(14.0 - 0.9 - 0.8 - 0.7)
    assert total(lignes, "plinthes.pieces", "Séjour") == pytest.approx(18.0 - 0.9)
    assert total(lignes, "plinthes.pieces") == pytest.approx(11.6 + 17.1 + 8.2 + 4.9)


# --- Faïence ----------------------------------------------------------------------------------------------------
def test_faience_unitaire(catalogue):
    sdb = PieceCalc(3, "Salle de bain", 5.0, 9.0, 2.40, "humide", [P2, F2])
    (l,) = calculer(regle(catalogue, "faience.murs.salles_d_eau"), sdb)
    # 9,00 × 2,00 = 18,00 − porte 0,80 × 2,00 (partie sous 2,00) ; fenêtre : 0,60 × (2,00 − 1,50) = 0,30 ≤ 0,50
    assert l.quantite == pytest.approx(18.0 - 1.6)
    assert calculer(regle(catalogue, "faience.murs.salles_d_eau"),
                    PieceCalc(1, "Chambre", 12, 14, 2.5, "seche", [])) == []
    basse = PieceCalc(4, "Salle d'eau", 4.0, 8.0, 1.80, "humide", [])  # HSP sous la hauteur de pose
    assert calculer(regle(catalogue, "faience.murs.salles_d_eau"), basse)[0].quantite == pytest.approx(8.0 * 1.80)


def test_faience_ifc(projet_ifc):
    _, _, lignes = projet_ifc
    assert total(lignes, "faience.murs.salles_d_eau") == pytest.approx(16.4)
    assert total(lignes, "faience.murs.salles_d_eau", "Chambre 1") == 0


# --- Sols -------------------------------------------------------------------------------------------------------
def test_sols_emprises_unitaire(catalogue):
    # 20,00 m² bruts, gaine 0,30 m² (déduite, > 0,25) et poteau 0,04 m² (non déduit)
    piece = PieceCalc(1, "Séjour", 19.66, 18.0, 2.5, "seche", [], surface_brute=20.0, emprises=[0.30, 0.04],
                      revetement_sol="sol souple")
    (l,) = calculer(regle(catalogue, "sols.sol_souple"), piece)
    assert l.quantite == pytest.approx(20.0 - 0.30)
    assert calculer(regle(catalogue, "sols.carrelage"), piece) == []


def test_sols_ifc(projet_ifc):
    client, pid, lignes = projet_ifc
    assert total(lignes, "sols.carrelage") == pytest.approx(5.00)                   # salle de bain (humide)
    assert total(lignes, "sols.sol_souple") == pytest.approx(12.0 + 20.0 + 1.71)   # pièces sèches
    # revêtement changé dans l'inspecteur : le séjour passe en parquet
    sejour = next(l for l in lignes if l["piece_nom"] == "Séjour")
    assert client.patch(f"/api/pieces/{sejour['piece_id']}", json={"revetement_sol": "parquet"}).status_code == 200
    lignes2 = client.get(f"/api/projets/{pid}/metre").json()
    assert total(lignes2, "sols.parquet") == pytest.approx(20.0)
    assert total(lignes2, "sols.sol_souple") == pytest.approx(13.71)
    assert client.patch(f"/api/pieces/{sejour['piece_id']}", json={"revetement_sol": "marbre"}).status_code == 422
    client.post(f"/api/projets/{pid}/annuler")


# --- Cloisons ---------------------------------------------------------------------------------------------------
def test_cloisons_unitaire_ifc_et_detecte(catalogue):
    r = regle(catalogue, "cloisons.distribution")
    ifc = MurCalc(1, "M1", "Cloison 10", 0.10, 4.0, 2.70, [P1], longueur_inclut_baies=True)
    (l,) = calculer_mur(r, ifc)
    assert l.quantite == pytest.approx(4.0 * 2.70 - 1.836)
    # mur détecté sur un plan : la baie l'interrompt, sa longueur est rajoutée puis la baie déduite (imposte comptée)
    detecte = MurCalc(2, "M2", "Cloison", 0.10, 3.1, 2.50, [P1], longueur_inclut_baies=False)
    (l2,) = calculer_mur(r, detecte)
    assert l2.quantite_brute == pytest.approx((3.1 + 0.9) * 2.50) and l2.quantite == pytest.approx(10.0 - 1.836)
    voile = MurCalc(3, "M3", "Voile BA 20", 0.20, 5, 2.7, [])
    assert calculer_mur(r, voile) == []


def test_cloisons_ifc(projet_ifc):
    _, _, lignes = projet_ifc
    cloisons = [l for l in lignes if l["regle_code"] == "cloisons.distribution"]
    assert len(cloisons) == 3 and all(l["mur_id"] for l in cloisons)
    assert sum(l["quantite"] for l in cloisons) == pytest.approx(8.964 + 7.74 + 2.43)


# --- Menuiseries ------------------------------------------------------------------------------------------------
def test_menuiseries_unitaire(catalogue):
    (l,) = calculer_ouverture(regle(catalogue, "menuiseries_int.blocs_portes"), P1)
    assert l.quantite == 1 and l.ouvrage == "Bloc-porte 0,90 × 2,04 m"
    assert calculer_ouverture(regle(catalogue, "menuiseries_int.blocs_portes"), F2) == []
    (s,) = calculer_ouverture(regle(catalogue, "menuiseries_ext.fenetres_surface"), F2)
    assert s.quantite == pytest.approx(0.36)


def test_menuiseries_ifc(projet_ifc):
    _, _, lignes = projet_ifc
    portes = [l for l in lignes if l["regle_code"] == "menuiseries_int.blocs_portes"]
    assert len(portes) == 3 and sum(l["quantite"] for l in portes) == 3  # chaque porte comptée une fois
    assert {l["ouvrage"] for l in portes} == {"Bloc-porte 0,90 × 2,04 m", "Bloc-porte 0,80 × 2,04 m",
                                             "Bloc-porte 0,70 × 2,04 m"}
    assert total(lignes, "menuiseries_ext.fenetres_nombre") == 3
    assert total(lignes, "menuiseries_ext.fenetres_surface") == pytest.approx(1.5 + 0.36 + 1.25)


def test_peinture_inchangee(projet_ifc):
    _, _, lignes = projet_ifc
    assert total(lignes, "peinture.murs.seches", "Chambre 1") == pytest.approx(28.854)


@pytest.mark.parametrize("code,revetement", [("sols.carrelage", "carrelage"), ("sols.sol_souple", "sol souple"),
                                             ("sols.parquet", "parquet"), ("sols.resine", "resine"),
                                             ("sols.moquette", "moquette")])
def test_sols_un_revetement_une_regle(catalogue, code, revetement):
    piece = PieceCalc(1, "Bureau", 15.0, 16.0, 2.5, "seche", [], revetement_sol=revetement)
    for autre in ("sols.carrelage", "sols.sol_souple", "sols.parquet", "sols.resine", "sols.moquette"):
        lignes = calculer(regle(catalogue, autre), piece)
        assert (lignes[0].quantite == pytest.approx(15.0)) if autre == code else lignes == []
