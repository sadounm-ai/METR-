"""Édition manuelle du plan : chaque correction recalcule le métré, est journalisée et annulable."""
import pytest


@pytest.fixture()
def projet_ifc(client, ifc_exemple):
    pid = client.post("/api/projets", json={"nom": "Édition", "lots": ["peinture"]}).json()["id"]
    with open(ifc_exemple, "rb") as fh:
        f = client.post(f"/api/projets/{pid}/fichiers", data={"niveau": "RDC"},
                        files=[("fichiers", ("l.ifc", fh.read(), "application/octet-stream"))]).json()["importes"][0]
    client.post(f"/api/projets/{pid}/metre/calculer")
    page_id = f["pages"][0]["id"]
    geo = client.get(f"/api/pages/{page_id}/geometries").json()
    return pid, page_id, geo


def ligne(client, pid, code, piece):
    return next(l for l in client.get(f"/api/projets/{pid}/metre").json()
                if l["regle_code"] == code and l["piece_nom"] == piece)


def test_deplacer_sommet_recalcule(client, projet_ifc):
    pid, page_id, geo = projet_ifc
    ch = next(p for p in geo["pieces"] if p["nom"] == "Chambre 1")
    assert ligne(client, pid, "peinture.plafonds.seches", "Chambre 1")["quantite"] == pytest.approx(12.0)
    # Chambre 4,00 × 3,00 → 4,50 × 3,00 : on déplace les deux sommets x = 0 à x = −0,50
    contour = [[x - 0.5 if abs(x) < 1e-6 else x, y] for x, y in ch["contour"]]
    r = client.patch(f"/api/pieces/{ch['id']}", json={"contour": contour})
    assert r.status_code == 200, r.text
    assert ligne(client, pid, "peinture.plafonds.seches", "Chambre 1")["quantite"] == pytest.approx(13.5)
    murs = ligne(client, pid, "peinture.murs.seches", "Chambre 1")
    assert murs["quantite"] == pytest.approx(15.0 * 2.5 - 6.146)  # périmètre 15,00, mêmes baies
    geo2 = client.get(f"/api/pages/{page_id}/geometries").json()
    assert next(p for p in geo2["pieces"] if p["id"] == ch["id"])["source"] == "manuel"
    # Annuler / rétablir
    assert client.post(f"/api/projets/{pid}/annuler").status_code == 200
    assert ligne(client, pid, "peinture.plafonds.seches", "Chambre 1")["quantite"] == pytest.approx(12.0)
    assert client.post(f"/api/projets/{pid}/retablir").status_code == 200
    assert ligne(client, pid, "peinture.plafonds.seches", "Chambre 1")["quantite"] == pytest.approx(13.5)
    assert client.post(f"/api/projets/{pid}/retablir").status_code == 409  # rien à rétablir
    actions = [j["action"] for j in client.get(f"/api/projets/{pid}/journal").json()]
    assert any(a.startswith("édition") for a in actions) and any(a.startswith("annulation") for a in actions)


def test_contour_invalide_refuse(client, projet_ifc):
    _, _, geo = projet_ifc
    ch = geo["pieces"][0]
    noeud = [[0, 0], [4, 3], [4, 0], [0, 3]]  # papillon : côtés croisés
    assert client.patch(f"/api/pieces/{ch['id']}", json={"contour": noeud}).status_code == 422


def test_supprimer_et_creer_piece(client, projet_ifc):
    pid, page_id, geo = projet_ifc
    cellier = next(p for p in geo["pieces"] if p["nom"] == "Cellier")
    assert client.delete(f"/api/pieces/{cellier['id']}").status_code == 200
    assert not [l for l in client.get(f"/api/projets/{pid}/metre").json() if l["piece_nom"] == "Cellier"]
    q = [q for q in client.get(f"/api/projets/{pid}/questions").json() if q["objet"] == f"piece:{cellier['id']}:type"]
    assert q[0]["statut"] == "sans objet"
    r = client.post(f"/api/pages/{page_id}/pieces", json={
        "contour": [[2.1, 3.1], [4.0, 3.1], [4.0, 4.0], [2.1, 4.0]], "nom": "Dressing", "hsp": 2.5})
    assert r.status_code == 201, r.text
    assert r.json()["type"] == "seche"
    l = ligne(client, pid, "peinture.murs.seches", "Dressing")
    assert l["quantite"] == pytest.approx(5.6 * 2.5 - 0.70 * 2.04)  # la porte P3 est rattachée à la nouvelle pièce
    client.post(f"/api/projets/{pid}/annuler")
    client.post(f"/api/projets/{pid}/annuler")
    assert ligne(client, pid, "peinture.murs.seches", "Cellier")["quantite"] == pytest.approx(12.572)


def test_baie_creer_modifier_supprimer(client, projet_ifc):
    pid, page_id, geo = projet_ifc
    # nouvelle porte entre séjour (x ≥ 4,10) et chambre (x ≤ 4,00), clic sur le bord de la chambre
    r = client.post(f"/api/pages/{page_id}/ouvertures",
                    json={"type": "porte", "position": [4.0, 2.6], "largeur": 0.80, "hauteur": 2.04})
    assert r.status_code == 201, r.text
    oid = r.json()["id"]
    geo2 = client.get(f"/api/pages/{page_id}/geometries").json()
    chambre = next(p for p in geo2["pieces"] if p["nom"] == "Chambre 1")
    sejour = next(p for p in geo2["pieces"] if p["nom"] == "Séjour")
    assert oid in chambre["ouvertures"] and oid in sejour["ouvertures"]
    assert ligne(client, pid, "peinture.murs.seches", "Chambre 1")["quantite"] == pytest.approx(28.854 - 1.632)
    client.patch(f"/api/ouvertures/{oid}", json={"hauteur": 2.20})
    assert ligne(client, pid, "peinture.murs.seches", "Chambre 1")["quantite"] == pytest.approx(28.854 - 0.8 * 2.2)
    client.delete(f"/api/ouvertures/{oid}")
    assert ligne(client, pid, "peinture.murs.seches", "Chambre 1")["quantite"] == pytest.approx(28.854)
    assert client.post(f"/api/pages/{page_id}/ouvertures",
                       json={"type": "porte", "position": [20, 20], "largeur": 0.8, "hauteur": 2}).status_code == 422


def test_proprietes_piece_et_mur(client, projet_ifc):
    pid, page_id, geo = projet_ifc
    cellier = next(p for p in geo["pieces"] if p["nom"] == "Cellier")
    client.patch(f"/api/pieces/{cellier['id']}", json={"type": "humide", "hsp": 2.40, "nom": "Buanderie"})
    l = ligne(client, pid, "peinture.murs.humides", "Buanderie")
    assert l["quantite"] == pytest.approx(5.6 * 2.4 - 1.428) and l["confiance"] == "vert"
    r = client.post(f"/api/pages/{page_id}/murs", json={"axe": [[0, 10], [3, 10]], "epaisseur": 0.2, "type": "Mur"})
    assert r.status_code == 201
    mur = r.json()
    assert mur["longueur"] == pytest.approx(3.0)
    assert client.delete(f"/api/murs/{mur['id']}").status_code == 200


def test_quantite_manuelle(client, projet_ifc):
    pid, _, _ = projet_ifc
    assert client.post(f"/api/projets/{pid}/lignes", json={"regle_code": "peinture.murs.seches", "quantite": 4.5,
                                                           "commentaire": ""}).status_code == 422
    r = client.post(f"/api/projets/{pid}/lignes", json={"regle_code": "peinture.murs.seches", "quantite": 4.5,
                                                        "commentaire": "Trémie escalier hors plan"})
    assert r.status_code == 201
    lid = r.json()["id"]
    client.post(f"/api/projets/{pid}/metre/calculer")
    lignes = client.get(f"/api/projets/{pid}/metre").json()
    manuelle = next(l for l in lignes if l["id"] == lid)
    assert manuelle["forcee"] and manuelle["quantite"] == 4.5 and manuelle["piece_id"] is None
    assert client.delete(f"/api/lignes/{lid}").status_code == 200
    calculee = next(l for l in lignes if l["piece_id"])
    assert client.delete(f"/api/lignes/{calculee['id']}").status_code == 409  # issue d'une géométrie


def test_nouvelle_detection_conserve_les_corrections(client, tmp_path):
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "samples" / "pdf"))
    import generer_plans_reference as g
    chemin = tmp_path / "logement.pdf"
    g.plan_logement(chemin)
    pid = client.post("/api/projets", json={"nom": "Redétection", "lots": ["peinture"]}).json()["id"]
    with open(chemin, "rb") as fh:
        page_id = client.post(f"/api/projets/{pid}/fichiers", files=[("fichiers", ("l.pdf", fh.read(), "application/pdf"))]
                              ).json()["importes"][0]["pages"][0]["id"]
    geo = client.get(f"/api/pages/{page_id}/geometries").json()
    wc = next(p for p in geo["pieces"] if p["nom"] == "WC")
    haut = max(y for _, y in wc["contour"])
    contour = [[x, y + 0.5 if y > haut - 0.01 else y] for x, y in wc["contour"]]  # WC agrandi de 0,50 vers le nord
    r = client.patch(f"/api/pieces/{wc['id']}", json={"contour": contour, "nom": "WC PMR"})
    assert r.status_code == 200
    xs = [x for x, _ in wc["contour"]]
    r = client.post(f"/api/pages/{page_id}/ouvertures", json={"type": "fenetre", "largeur": 0.6, "hauteur": 0.6,
                                                              "position": [(min(xs) + max(xs)) / 2, haut + 0.5]})
    assert r.status_code == 201, r.text
    client.post(f"/api/pages/{page_id}/detecter")
    geo2 = client.get(f"/api/pages/{page_id}/geometries").json()
    noms = sorted(p["nom"] for p in geo2["pieces"])
    assert noms.count("WC PMR") == 1 and "WC" not in noms and len(noms) == 8
    wc2 = next(p for p in geo2["pieces"] if p["nom"] == "WC PMR")
    assert wc2["surface"] == pytest.approx(1.20 * 3.50, abs=0.01)
    manuelles = [o for o in geo2["ouvertures"] if o["source"] == "manuel"]
    assert len(manuelles) == 1 and manuelles[0]["id"] in wc2["ouvertures"]
