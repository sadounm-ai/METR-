# Architecture de MétréLocal

Tout tourne sur le poste : un serveur Python (FastAPI) sur `127.0.0.1:8000`, une interface React servie par Vite
sur `127.0.0.1:5173` (qui relaie `/api` vers le serveur). Base SQLite et fichiers dans `DATA_DIR` (par défaut `./data`).

```
Navigateur (React + Konva)
  ProjetsPage ─ ProjetPage ─┬─ PlanViewer   : rendu PDF (PNG) ou plan IFC vectoriel, zoom, panoramique, plein écran
                            ├─ Visionneuse3D : three.js (chargé à la demande), clic sur un volume = ses lignes
                            ├─ MetreTable   : lignes par ouvrage, sous-totaux, détail du calcul, forçage
                            ├─ Rattachement, Chiffrage : DPGF, PU, comparaison
                            └─ AssistantPanel : questions sur données manquantes, journal
        │ REST /api
FastAPI (backend/app)
  api/            routes projets, fichiers, métré, questions, divers
  importers/      registry (types, refus EF-16), pdf/ (pages, rendu, extraction, analyse), ifc/ (lecteur + enregistrement)
  detection/      primitives, échelle, plan_vectoriel (pièces/murs/baies), classification, rattachement (Shapely)
  rules_engine/   chargement + validation des YAML, évaluateur de formules sûr
  metre/          moteur (fonctions pures ; portées pièce, baie, mur), service (calcul projet, forçages), questions
  chiffrage/      bibliothèque de prix, PU (saisi > bibliothèque > DPGF), comparaison DPGF / métré
  edition/        corrections manuelles (Transaction : avant/après), annuler/rétablir, rattachement des baies
  exports/        donnees (métré organisé par pièce), excel (formules), reperage (PDF), CSV/JSON dans api/exports
  importers/dpgf  lecteur DPGF (structure lot/chapitre/article)
  dpgf/           rattachement (score explicable), service (propositions, décisions, effet sur les lignes)
  assistant/      outils (5 outils stricts journalisés), llm (Claude, Ollama, cache), service (boucle locale)
  core/           config (.env), base, journal, formatage français
  models/         tables SQLAlchemy (§6 du CDC)
rules/*.yaml      règles par lot (aucun seuil dans le code)
```

## Flux du métré IFC (lot 1)
1. `POST /api/projets/{id}/fichiers` → `importers/registry` identifie le type, le fichier est copié dans
   `DATA_DIR/projets/{id}/fichiers/`, puis `importers/traitement` lance l'analyse.
2. `importers/ifc/lecteur.lire_ifc` (sans base) : unités converties en mètres, emprise de chaque IfcSpace / IfcWall /
   réservation par projection de la géométrie 3D, Qto lues, HSP, classement, rattachement des baies.
3. `importers/ifc/service.importer_ifc` enregistre pièces, murs, ouvertures, liens et crée les questions.
4. `POST /api/projets/{id}/metre/calculer` → `metre/service.calculer_projet` applique chaque règle YAML via
   `metre/moteur.calculer` et écrit les lignes avec leur `formule_detail`, leur confiance et leur source.
5. Chaque action (import, calcul, forçage, réponse) est écrite dans la table `journal`.

## Flux d'un plan PDF vectoriel (lot 2)
1. `importers/pdf/extraction.extraire_page` : traits, courbes, aplats, textes en points PDF (page affichée).
2. `detection/echelle.determiner_echelle` : cartouche + cotes → dénominateur et confiance.
3. `importers/pdf/service.analyser_page` : conversion en mètres (matrice stockée), `detection/plan_vectoriel.detecter`
   (accrochage → ponts de baies appariés → polygonisation → faces classées pièce / mur / baie), enregistrement,
   questions par page. Une page sans échelle ou en échec passe en « échelle à caler » ou « à traiter manuellement ».
4. `detection/plan_vectoriel` ne travaille qu'en mètres sur des lignes : il servira tel quel aux DXF (lot 5).

## Formats de plans (lot 5)
```
PDF vectoriel ─► pdf/extraction ─┐
Image / PDF scanné ─► raster/lecteur (OpenCV, OCR) ─┼─► importers/sources.Source (primitives en points de page)
DWG ─► dxf/conversion (ODA) ─► DXF ─► dxf/lecteur ─┘          │
                                                     échelle (cartouche, cotes, unités DXF, calage)
                                                              ▼
                                         detection/plan_vectoriel (commune) ─► pdf/service.analyser_page
```
Les extractions de scans sont mises en cache (`.cache/` à côté du fichier). `importers/rendu.py` produit l'image de
fond de la visionneuse pour chaque format ; `assistant/vision.py` lit un scan par un modèle de vision sur demande.

## Correction et export (lot 3)
Une correction (`api/edition.py`) ouvre une `edition.service.Transaction`, modifie pièces/baies/murs, puis
`valider()` : enregistre l'état avant/après dans la table `edition`, recalcule les liens baie ↔ pièce de la page,
journalise et relance le métré. L'export Excel lit `exports/donnees.rassembler` (lignes groupées par pièce avec les
dimensions et les baies) et traduit la formule YAML de chaque règle en formule Excel (`exports/excel.formule_excel`).

## Traçabilité d'une ligne
`ligne_metre` → `regle` (code YAML) + `piece` (géométrie WKT en mètres) + `page_plan` (niveau IFC ou page PDF)
+ `fichier`. Le texte `formule_detail` reprend les valeurs, les vides déduits ou non et le seuil appliqué.

## Assistant IA (lot 4)
```
Panneau ─► POST /assistant/messages ─► assistant.service.converser
             (refusé si LLM_ENABLED=false)     │  message + résumé du projet (extraits)
                                                ▼
                          llm.AdaptateurEnCache ─► AdaptateurAnthropic (Messages API, tool use)
                          (empreinte, table appel_llm)  └► AdaptateurOllama (localhost)
                                                │ tool_use
                                                ▼
                          assistant.outils.executer ─► services métier (edition, metre, dpgf, questions)
                                                        └► journal (acteur « assistant »)
```
La boucle s'arrête sur une réponse finale, un refus, une réponse tronquée ou après `LLM_MAX_TOURS` tours.

## Lot 6 : portées, chiffrage, 3D
- **Moteur** : `calculer(regle, piece)` (pièce, ou baies par pièce), `calculer_ouverture(regle, baie)` (baie comptée
  une fois), `calculer_mur(regle, mur)` (cloisons). Le service rattache les baies aux murs (lien IFC, sinon mur le
  plus proche sur la même page) et choisit la hauteur des murs (maquette, sinon HSP contiguë, sinon HSP par défaut en
  rouge). Clé d'une quantité forcée : (règle, pièce, baie, mur).
- **Excel** : groupes « mur » (longueur d'axe, éventuellement `=longueur+baies`, hauteur), sous-lignes de déduction
  par largeur, emprise et zone de hauteur ; constantes des règles écrites dans les formules.
- **Chiffrage** : agrégation identique au récapitulatif Excel (article, désignation) ; PU de la bibliothèque par code
  puis par le score de rattachement, avec au moins un mot commun ; montants arrondis comme `ROUND` d'Excel.
- **3D** : `GET /api/projets/{id}/maquette3d` renvoie contours (m, Y vers le haut), hauteurs et identifiants des
  lignes de métré de chaque volume ; niveaux empilés selon `commun.yaml` (`visionneuse_3d`).
