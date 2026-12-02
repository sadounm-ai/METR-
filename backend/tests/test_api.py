import json

import pytest


def creer_projet(client, **kw):
    r = client.post("/api/projets", json={"nom": "Résidence Les Tilleuls", "adresse": "12 rue des Lilas",
                                         "phase": "DCE", "lots": ["peinture"], **kw})
    assert r.status_code == 201, r.text
    return r.json()


def importer(client, pid, chemin, niveau="RDC"):
    with open(chemin, "rb") as fh:
        return client.post(f"/api/projets/{pid}/fichiers", data={"niveau": niveau},
                           files=[("fichiers", (chemin.name, fh.read(), "application/octet-stream"))])


def test_sante_et_config(client):
    assert client.get("/api/sante").json()["statut"] == "ok"
    cfg = client.get("/api/config").json()
    assert cfg["llm_enabled"] is False
    assert "anthropic_api_key" not in json.dumps(cfg)


def test_projet_crud_dupliquer_archiver(client, pdf_exemple):
    p = creer_projet(client)
    assert client.get(f"/api/projets/{p['id']}").json()["nom"] == "Résidence Les Tilleuls"
    assert client.patch(f"/api/projets/{p['id']}", json={"phase": "EXE"}).json()["phase"] == "EXE"
    assert client.post("/api/projets", json={"nom": "X", "lots": ["inconnu"]}).status_code == 422
    importer(client, p["id"], pdf_exemple)
    copie = client.post(f"/api/projets/{p['id']}/dupliquer").json()
    assert copie["nom"].endswith("(copie)")
    assert len(client.get(f"/api/projets/{copie['id']}/fichiers").json()) == 1
    client.post(f"/api/projets/{p['id']}/archiver")
    actifs = {x["id"] for x in client.get("/api/projets").json()}
    assert p["id"] not in actifs and copie["id"] in actifs
    assert p["id"] in {x["id"] for x in client.get("/api/projets?archives=true").json()}


def test_import_pdf_et_rendu(client, pdf_exemple):
    p = creer_projet(client)
    r = importer(client, p["id"], pdf_exemple, niveau="R+1")
    assert r.status_code == 200, r.text
    f = r.json()["importes"][0]
    assert f["type"] == "pdf" and f["niveau"] == "R+1" and len(f["pages"]) == 1
    assert f["pages"][0]["largeur"] == pytest.approx(420, abs=0.5)
    img = client.get(f"/api/pages/{f['pages'][0]['id']}/image?zoom=0.5")
    assert img.status_code == 200 and img.content[:4] == b"\x89PNG"
    assert client.patch(f"/api/fichiers/{f['id']}", json={"niveau": "RDC"}).json()["niveau"] == "RDC"


def test_format_non_pris_en_charge(client, tmp_path):
    p = creer_projet(client)
    rvt = tmp_path / "maquette.rvt"
    rvt.write_bytes(b"x")
    r = importer(client, p["id"], rvt)
    assert r.status_code == 415
    assert "IFC" in r.json()["detail"]["refuses"][0]["message"]


def test_ifc_corrompu_ne_bloque_pas(client, tmp_path):
    p = creer_projet(client)
    faux = tmp_path / "faux.ifc"
    faux.write_text("ceci n'est pas un IFC")
    r = importer(client, p["id"], faux)
    assert r.status_code == 200
    assert r.json()["importes"][0]["statut"] == "à traiter manuellement"


def test_parcours_ifc_peinture(client, ifc_exemple):
    p = creer_projet(client)
    f = importer(client, p["id"], ifc_exemple).json()["importes"][0]
    assert f["statut"] == "analysé", f["message"]
    page_id = f["pages"][0]["id"]
    geo = client.get(f"/api/pages/{page_id}/geometries").json()
    assert len(geo["pieces"]) == 4 and len(geo["ouvertures"]) == 6 and len(geo["murs"]) == 10

    questions = client.get(f"/api/projets/{p['id']}/questions").json()
    assert len(questions) == 1 and questions[0]["objet"].endswith(":type")  # Cellier

    bilan = client.post(f"/api/projets/{p['id']}/metre/calculer").json()
    assert bilan["non_calculees"] == []
    lignes = client.get(f"/api/projets/{p['id']}/metre").json()

    def q(code, piece):
        return next(l for l in lignes if l["regle_code"] == code and l["piece_nom"] == piece)

    assert q("peinture.murs.seches", "Chambre 1")["quantite"] == pytest.approx(28.854)
    assert q("peinture.murs.humides", "Salle de bain")["quantite"] == pytest.approx(19.968)
    assert q("peinture.plafonds.seches", "Séjour")["quantite"] == pytest.approx(20.0)
    cellier = q("peinture.murs.seches", "Cellier")
    assert cellier["confiance"] == "rouge"
    assert "RDC" in cellier["source"] and cellier["formule_detail"]

    # Forçage : commentaire obligatoire, conservé après recalcul
    lid = q("peinture.plafonds.seches", "Séjour")["id"]
    assert client.patch(f"/api/lignes/{lid}", json={"quantite": 19.5}).status_code == 422
    r = client.patch(f"/api/lignes/{lid}", json={"quantite": 19.5, "commentaire": "Trémie escalier"})
    assert r.json()["forcee"] is True
    client.post(f"/api/projets/{p['id']}/metre/calculer")
    lignes = client.get(f"/api/projets/{p['id']}/metre").json()
    sejour = q("peinture.plafonds.seches", "Séjour")
    assert sejour["quantite"] == 19.5 and sejour["quantite_calculee"] == pytest.approx(20.0)

    # Réponse à la question : le cellier devient humide, recalcul automatique
    r = client.post(f"/api/questions/{questions[0]['id']}/repondre", json={"valeur": "humide"})
    assert r.status_code == 200 and r.json()["statut"] == "répondue"
    lignes = client.get(f"/api/projets/{p['id']}/metre").json()
    cellier = q("peinture.murs.humides", "Cellier")
    assert cellier["confiance"] == "vert" and cellier["quantite"] == pytest.approx(12.572)
    assert not [l for l in lignes if l["regle_code"] == "peinture.murs.seches" and l["piece_nom"] == "Cellier"]

    actions = [j["action"] for j in client.get(f"/api/projets/{p['id']}/journal").json()]
    assert "calcul du métré" in actions and any(a.startswith("forçage") for a in actions)
    assert any(a.startswith("réponse à la question") for a in actions)
