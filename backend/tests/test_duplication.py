"""Duplication d'un projet : les corrections, réponses et quantités forcées sont conservées (décision D14)."""


def test_duplication_complete(client, ifc_exemple):
    pid = client.post("/api/projets", json={"nom": "Source", "lots": ["peinture"]}).json()["id"]
    with open(ifc_exemple, "rb") as fh:
        page = client.post(f"/api/projets/{pid}/fichiers", data={"niveau": "RDC"},
                           files=[("fichiers", ("l.ifc", fh.read(), "application/octet-stream"))]
                           ).json()["importes"][0]["pages"][0]
    client.post(f"/api/projets/{pid}/metre/calculer")
    geo = client.get(f"/api/pages/{page['id']}/geometries").json()
    ch = next(p for p in geo["pieces"] if p["nom"] == "Chambre 1")
    client.patch(f"/api/pieces/{ch['id']}", json={"contour": [[x - 0.5 if abs(x) < 1e-6 else x, y]
                                                              for x, y in ch["contour"]], "nom": "Chambre parents"})
    q = next(q for q in client.get(f"/api/projets/{pid}/questions").json() if q["statut"] == "ouverte")
    client.post(f"/api/questions/{q['id']}/repondre", json={"valeur": "humide"})
    sejour = next(l for l in client.get(f"/api/projets/{pid}/metre").json()
                  if l["regle_code"] == "peinture.plafonds.seches" and l["piece_nom"] == "Séjour")
    client.patch(f"/api/lignes/{sejour['id']}", json={"quantite": 19.5, "commentaire": "Trémie"})
    client.post(f"/api/projets/{pid}/lignes", json={"regle_code": "peinture.murs.seches", "quantite": 2,
                                                    "commentaire": "Hors plan"})
    source = client.get(f"/api/projets/{pid}/metre").json()

    copie = client.post(f"/api/projets/{pid}/dupliquer").json()
    cid = copie["id"]
    lignes = client.get(f"/api/projets/{cid}/metre").json()
    cle = lambda l: (l["regle_code"], l["piece_nom"], round(l["quantite"], 6), l["forcee"], l["commentaire"])  # noqa: E731
    assert sorted(map(cle, lignes)) == sorted(map(cle, source))
    assert any(l["piece_nom"] == "Chambre parents" for l in lignes)
    questions = client.get(f"/api/projets/{cid}/questions").json()
    assert [x["statut"] for x in questions] == ["répondue"]
    # les deux projets sont indépendants
    fichier_copie = client.get(f"/api/projets/{cid}/fichiers").json()[0]
    geo_c = client.get(f"/api/pages/{fichier_copie['pages'][0]['id']}/geometries").json()
    piece_c = next(p for p in geo_c["pieces"] if p["nom"] == "Chambre parents")
    client.delete(f"/api/pieces/{piece_c['id']}")
    assert any(l["piece_nom"] == "Chambre parents" for l in client.get(f"/api/projets/{pid}/metre").json())
