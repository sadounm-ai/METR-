# MétréLocal

Application de métré bâtiment assisté, **entièrement locale** (Windows 10/11 en priorité). Les plans, la base et les
calculs restent sur le poste ; seul l'assistant IA (lot 4, désactivable) pourra envoyer des extraits à un LLM.

Cahier des charges : [`docs/CDC.md`](docs/CDC.md) · Décisions : [`docs/DECISIONS.md`](docs/DECISIONS.md) ·
Architecture : [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md)

## État d'avancement

| Lot | Contenu | État |
|---|---|---|
| 0 – Socle | Projets (créer, ouvrir, dupliquer, archiver), import multi-fichiers classés par niveau, vignettes, plein écran, zoom et panoramique | ✅ recetté |
| 1 – Métré IFC | IfcSpace, IfcWall, IfcDoor, IfcWindow, IfcSlab, IfcCovering + Qto ; règles du lot **Peinture** ; questions sur données manquantes ; quantités forcées ; journal | ✅ recetté sur l'IFC d'exemple |
| 2 – PDF vectoriel | extraction traits/textes, calage d'échelle, détection | à faire |
| 3 – Corrections et exports | édition des formes, Excel avec formules, plan de repérage PDF | à faire |
| 4 – Assistant et DPGF | | à faire |
| 5 – DWG et plans scannés | | à faire |
| 6 – Extensions | | à faire |

## Installation et lancement

### Windows – un clic
Prérequis : [Python 3.12](https://www.python.org/downloads/) (cocher « Add to PATH ») et [Node.js 20+](https://nodejs.org).

Double-cliquer sur **`start.bat`**. Au premier lancement il crée `.env` (à partir de `.env.example`), l'environnement
Python `.venv`, installe les dépendances, puis ouvre deux fenêtres (serveur et interface) et le navigateur sur
<http://localhost:5173>. Pour arrêter : fermer les deux fenêtres.

### Docker (alternative)
```bash
docker compose up --build
```
Puis ouvrir <http://localhost:5173>. Les données sont dans `./data`, les règles dans `./rules` (montés en volume).

### Manuel (Linux / macOS / développement)
```bash
python3.12 -m venv .venv && .venv/bin/pip install -r backend/requirements.txt
```
```bash
cd backend && ../.venv/bin/uvicorn app.main:app --port 8000
```
```bash
cd frontend && npm install && npm run dev
```

## Configuration (`.env`)
| Variable | Rôle | Défaut |
|---|---|---|
| `DATA_DIR` | base SQLite + fichiers des projets | `./data` |
| `RULES_DIR` | dossier des règles YAML | `./rules` |
| `LLM_ENABLED` | `false` = rien n'est envoyé à un LLM | `false` |
| `ANTHROPIC_API_KEY`, `LLM_MODEL` | assistant (lot 4) | vide, `claude-opus-5-5` |
| `OLLAMA_URL`, `OLLAMA_MODEL` | modèle local alternatif (lot 4) | |
| `ODA_CONVERTER_PATH` | conversion DWG → DXF (lot 5) | |

`.env` n'est jamais commité (voir `.gitignore`). La clé API n'apparaît ni dans le code ni dans les réponses de l'API.

## Utilisation (parcours lots 0-1)
1. **Créer un projet** : nom, adresse, phase, lots (Peinture disponible).
2. **Importer** des fichiers en choisissant leur niveau (RDC, R+1…) ; on peut reclasser ensuite. Formats : PDF, IFC,
   DXF/DWG, PNG/JPG, XLSX/XLS/CSV. Les RVT, PLN, DWF et Word sont refusés avec la conversion à faire.
3. Cliquer sur une **vignette** : PDF rendu en image, IFC dessiné en vectoriel par niveau (pièces sèches en bleu,
   humides en vert, contour rouge pointillé = donnée supposée). Molette = zoom, glisser = panoramique, bouton plein écran.
4. **Lancer le métré** : une ligne par pièce et par ouvrage, regroupées avec sous-totaux. Cliquer une ligne met la
   pièce en évidence sur le plan (et inversement) et affiche le **détail du calcul** (formule, valeurs, vides déduits
   ou non, seuil). Double-clic sur une quantité pour la **forcer** (commentaire obligatoire, marquée « F »).
5. Répondre aux **questions** (panneau de droite) : HSP absente, pièce ni clairement sèche ni humide… Le métré est
   recalculé et la réponse est journalisée (onglet **Journal**).

## Règles de métré
Fichiers YAML dans `rules/`, chargés et validés au démarrage (une erreur de formule ou de seuil empêche le démarrage
avec un message explicite) :
- `rules/commun.yaml` : HSP proposée par défaut, mots-clés sèche/humide, tolérances de détection ;
- `rules/peinture.yaml` : murs (périmètre × HSP − vides > 0,50 m²), plafonds (surface), boiseries de portes, pièces
  sèches et humides séparées, article DPGF par défaut.

Variables utilisables dans `formule` : `surface`, `perimetre`, `hsp` ; pour `portee: ouverture` en plus
`largeur`, `hauteur`, `allege`, `surface_ouverture`. Fonctions : `min`, `max`, `abs`, `round`.
Ajouter un lot = ajouter un fichier YAML (+ ses tests), sans toucher au code.

## Tests et recette
```bash
cd backend && ../.venv/bin/python -m pytest -q
```
```bash
.venv/bin/python benchmark/recette_lot1.py
```
Le second script compare le métré de `samples/ifc/logement_exemple.ifc` au métré manuel de
`benchmark/reference_lot1.yaml` (tolérance 1 %) et écrit `benchmark/rapports/recette_lot1.html`.

Échantillons régénérables : `python samples/ifc/generer_ifc_exemple.py`, `python samples/pdf/generer_pdf_exemple.py`.

## Arborescence
```
backend/app/{api, core, models, importers/{pdf,ifc,dxf,image,dpgf}, detection, metre, rules_engine, assistant, exports}
backend/tests/          tests unitaires, d'intégration et de recette
frontend/src/           pages, components/{PlanViewer, MetreTable, AssistantPanel}, api
rules/                  règles YAML par lot
samples/                fichiers d'exemple (et leurs scripts de génération)
benchmark/              références de recette et banc de précision
docs/                   CDC, décisions, architecture, plan des lots
```
