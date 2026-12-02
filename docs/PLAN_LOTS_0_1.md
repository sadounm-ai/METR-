# Plan détaillé – Lot 0 (Socle) et Lot 1 (Métré IFC + Peinture)

## Lot 0 – Socle

| Domaine | Fichiers | Contenu |
|---|---|---|
| Config | `backend/app/core/config.py`, `.env.example` | Lecture `.env` (DATA_DIR, DATABASE_URL, RULES_DIR, LLM_ENABLED, ANTHROPIC_API_KEY, LLM_MODEL, OLLAMA_URL, ODA_CONVERTER_PATH) |
| Base | `backend/app/core/db.py`, `backend/app/models/*.py` | SQLAlchemy 2, SQLite, toutes les tables du §6 + `piece_ouverture`, `element_ifc` |
| Journal | `backend/app/core/journal.py` | `journaliser(acteur, action, avant, apres)` |
| Formats | `backend/app/core/format_fr.py` | Virgule décimale, unités m, m², m³, ml, U |
| Import | `backend/app/importers/registry.py`, `importers/pdf/`, `importers/ifc/` | Typage par extension, message EF-16 pour RVT/PLN/DWF/Word, rendu PNG des pages PDF |
| API | `backend/app/api/projets.py`, `fichiers.py`, `pages.py` | CRUD projet + dupliquer + archiver, upload multi-fichiers classés par niveau, vignettes, rendu |
| Front | `frontend/src/pages/ProjetsPage.tsx`, `ProjetPage.tsx`, `components/PlanViewer` | Liste/création projets, import, vignettes, plein écran Konva zoom + panoramique |
| Lancement | `start.bat`, `docker-compose.yml`, `backend/Dockerfile`, `frontend/Dockerfile` | venv + pip + npm + backend + frontend + navigateur |

Endpoints Lot 0 :
- `GET/POST /api/projets`, `GET/PATCH /api/projets/{id}`, `POST /api/projets/{id}/dupliquer`, `POST /api/projets/{id}/archiver`
- `GET/POST /api/projets/{id}/fichiers`, `PATCH /api/fichiers/{id}` (niveau, type)
- `GET /api/fichiers/{id}/pages`, `GET /api/pages/{id}/image?zoom=` (rendu PNG du PDF)
- `GET /api/sante`, `GET /api/config` (LLM activé ou non, sans la clé)

## Lot 1 – Métré IFC + Peinture

| Domaine | Fichiers | Contenu |
|---|---|---|
| Règles | `rules/commun.yaml`, `rules/peinture.yaml`, `backend/app/rules_engine/` | Chargement + validation Pydantic au démarrage, évaluateur de formules sûr (AST) |
| Import IFC | `backend/app/importers/ifc/lecteur.py` | IfcSpace, IfcWall, IfcDoor, IfcWindow, IfcSlab, IfcCovering + Qto ; une `page_plan` par niveau IfcBuildingStorey |
| Rattachement | `backend/app/detection/rattachement.py` | Ouverture ↔ pièce par contact géométrique (Shapely) |
| Moteur | `backend/app/metre/moteur.py` | Fonctions pures : périmètre × HSP, surface, déductions par seuil, tableaux, détail de formule |
| Orchestration | `backend/app/metre/service.py` | Calcul projet, conservation des quantités forcées, questions si donnée manquante |
| API | `backend/app/api/metre.py`, `questions.py`, `regles.py`, `journal.py` | Calcul, lignes, forçage, géométries pour le plan, questions/réponses |
| Front | `components/MetreTable`, `components/AssistantPanel`, PlanViewer (calque IFC vectoriel) | Clic ligne ↔ pièce, questions à valider |
| Échantillon | `samples/ifc/generer_ifc_exemple.py` → `logement_exemple.ifc` | 4 pièces, 3 portes, 3 fenêtres, cotes rondes calculables à la main |
| Recette | `benchmark/reference_lot1.yaml`, `benchmark/recette_lot1.py` | Comparaison au calcul manuel (tolérance 1 %) |

Endpoints Lot 1 :
- `POST /api/projets/{id}/metre/calculer?lot=peinture`
- `GET /api/projets/{id}/metre`, `PATCH /api/lignes/{id}` (quantité forcée + commentaire obligatoire)
- `GET /api/projets/{id}/geometries?page_id=` (pièces, murs, ouvertures pour Konva)
- `GET /api/projets/{id}/questions`, `POST /api/questions/{id}/repondre`
- `GET /api/regles`, `GET /api/projets/{id}/journal`

## Tests (TDD)
- `test_formule.py` : évaluateur sûr (opérations autorisées, rejet du reste).
- `test_moteur_peinture.py` : cas à la main (4,00 × 3,00, HSP 2,50, porte 0,90 × 2,04 → 35,00 / 33,16 m²), seuil 0,50 m², tableaux, plafonds, filtres sèche/humide, boiseries.
- `test_regles.py` : chargement YAML et erreurs de validation.
- `test_import_ifc.py` : lecture de l'IFC exemple (surfaces, périmètres, HSP, rattachement des ouvertures).
- `test_api.py` : parcours complet projet → import PDF + IFC → calcul → forçage → question → journal.
- `test_recette_lot1.py` : critère §8 du Lot 1 automatisé.
