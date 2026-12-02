# Architecture de MétréLocal

Tout tourne sur le poste : un serveur Python (FastAPI) sur `127.0.0.1:8000`, une interface React servie par Vite
sur `127.0.0.1:5173` (qui relaie `/api` vers le serveur). Base SQLite et fichiers dans `DATA_DIR` (par défaut `./data`).

```
Navigateur (React + Konva)
  ProjetsPage ─ ProjetPage ─┬─ PlanViewer   : rendu PDF (PNG) ou plan IFC vectoriel, zoom, panoramique, plein écran
                            ├─ MetreTable   : lignes par ouvrage, sous-totaux, détail du calcul, forçage
                            └─ AssistantPanel : questions sur données manquantes, journal
        │ REST /api
FastAPI (backend/app)
  api/            routes projets, fichiers, métré, questions, divers
  importers/      registry (types, refus EF-16), pdf/ (pages, rendu), ifc/ (lecteur pur + enregistrement)
  detection/      classification sèche/humide, rattachement baie ↔ pièce (Shapely)
  rules_engine/   chargement + validation des YAML, évaluateur de formules sûr
  metre/          moteur (fonctions pures), service (calcul projet, forçages), questions (réponses)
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

## Traçabilité d'une ligne
`ligne_metre` → `regle` (code YAML) + `piece` (géométrie WKT en mètres) + `page_plan` (niveau IFC ou page PDF)
+ `fichier`. Le texte `formule_detail` reprend les valeurs, les vides déduits ou non et le seuil appliqué.

## Assistant IA (lot 4)
Le dossier `assistant/` accueillera l'adaptateur Anthropic (tool use) et Ollama. Les outils prévus
(lire_metre, modifier_parametre, poser_question, proposer_rattachement, relancer_calcul) s'appuieront sur les
services existants (`metre/service`, `metre/questions`) qui journalisent déjà leurs actions.
