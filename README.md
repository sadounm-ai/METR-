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
| 2 – PDF vectoriel | extraction des traits, courbes, aplats et textes ; échelle (cartouche, cotes, calage sur deux points) ; détection des pièces, murs et baies ; calques affichables | ✅ recetté sur 3 plans de synthèse (plans réels attendus) |
| 3 – Corrections et exports | édition des pièces, baies et murs avec annuler/rétablir ; quantités forcées et sans géométrie ; Excel avec formules ; plan de repérage PDF ; CSV, JSON | ✅ recetté |
| 4 – Assistant et DPGF | import DPGF (Excel/CSV), rattachement proposé puis validé, assistant IA par outils journalisés (Claude ou Ollama), actions hors ligne, duplication complète | ✅ recetté sur 3 DPGF de synthèse (DPGF réel attendu) |
| 5 – DWG et plans scannés | DXF (calques, blocs, unités), DWG via ODA File Converter, images et PDF scannés (vectorisation OpenCV, OCR Tesseract facultatif, lecture par l'IA en option), indice de confiance | ✅ recetté sur 6 scans de synthèse + 1 DXF (scans réels attendus) |
| 6 – Extensions | lots Cloisons, Sols, Plinthes, Faïence, Menuiseries intérieures et extérieures ; revêtement de sol par pièce ; chiffrage avec bibliothèque de prix ; comparaison DPGF / métré ; visionneuse 3D | ✅ recetté (un jeu de tests par lot, tous verts) |

## Installation et lancement

### Windows – installeur `MetreLocal-Setup-x.y.z.exe` (recommandé)
Double-cliquez le setup : assistant classique (Suivant > Installer > Terminer), **sans droits administrateur ni
connexion Internet**. Il contient Python 3.12 embarqué, les bibliothèques aux versions testées et le runtime Visual C++
(signé Microsoft). Installation dans `%LOCALAPPDATA%\Programs\MetreLocal`, icônes Bureau et menu Démarrer, entrée
dans « Applications » de Windows ; une mise à jour conserve `data` (projets) et `.env`. Le setup n'étant pas signé
numériquement, Windows SmartScreen peut afficher « Windows a protégé votre ordinateur » : « Informations
complémentaires » > « Exécuter quand même ».
Fabriquer le setup (développeur, Linux ou Windows avec NSIS 3) : `python windows/fabriquer_setup.py --version 0.6.0`
(→ `paquets/MetreLocal-Setup-0.6.0.exe` et son empreinte `.sha256`).

### Windows – installation par script (alternative)
1. Décompressez l'archive `MetreLocal-windows-AAAAMMJJ.zip` dans vos Documents (pas dans « Program Files »).
2. Double-cliquez **`windows\installer.bat`** : sans droits administrateur, il installe Python 3.12 pour votre
   compte s'il manque, les bibliothèques aux versions testées (`backend/contraintes-windows.txt`) dans `.venv`, crée
   `.env` (IA désactivée), propose Tesseract (OCR des scans) et crée l'icône **MétréLocal** (Bureau, menu Démarrer).
   Téléchargements contrôlés par SHA-256 ; journal `installation.log` ; relançable sans risque.
3. Icône **MétréLocal** : le serveur local démarre (fenêtre réduite) et le navigateur s'ouvre sur
   `http://localhost:8000`. Fermer la fenêtre arrête l'application. Ensuite, plus besoin d'Internet.

Désinstallation : menu Démarrer > MétréLocal > Désinstaller (projets conservés sauf confirmation). Mode d'emploi
détaillé : `windows/LISEZMOI.txt`. Fabriquer l'archive (développeur) : `python windows/fabriquer_paquet.py`
(compile l'interface et l'inclut : Node.js n'est pas nécessaire sur le poste).

### Windows – développement (`start.bat`)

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
| `LLM_PROVIDER` | `anthropic` (API Claude) ou `ollama` (modèle local) | `anthropic` |
| `ANTHROPIC_API_KEY`, `LLM_MODEL`, `LLM_EFFORT` | assistant Claude | vide, `claude-opus-5-5`, `medium` |
| `OLLAMA_URL`, `OLLAMA_MODEL` | modèle local servi par Ollama | `http://localhost:11434`, vide |
| `LLM_MAX_TOURS` | nombre maximal d'appels d'outils par demande | 8 |
| `ODA_CONVERTER_PATH` | conversion DWG → DXF (lot 5) | |

`.env` n'est jamais commité (voir `.gitignore`). La clé API n'apparaît ni dans le code ni dans les réponses de l'API.

## Utilisation (parcours lots 0-2)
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

### Plans PDF vectoriels (lot 2)
À l'import, chaque page est analysée :
- **Échelle** lue dans le cartouche (« Échelle 1/50 », « ECH. 1/100 »), vérifiée par les **cotes** du plan
  (texte numérique posé sur une ligne de cote, en m, cm ou mm) et par les **surfaces affichées** dans les pièces.
  Le bandeau au-dessus du plan indique l'échelle retenue, sa source et sa fiabilité (vert / orange / rouge).
  Sans échelle, la page passe en « échelle à caler » et une question est posée.
- **Caler l'échelle** : bouton 📏, cliquer les deux extrémités d'une cote connue (le clic s'aimante aux extrémités
  de traits), saisir la distance réelle. La détection est relancée automatiquement.
- **Détection** : les traits de murs (trait épais, calque « mur/cloison », ou aplat sombre) délimitent les pièces ;
  les baies sont refermées pour séparer les pièces ; chaque pièce prend le nom de son étiquette. Une pièce sans
  étiquette devient « Local n » (orange) ; une surface affichée différente de la surface détectée est signalée.
- **Calques** : cases à cocher Plan, Traits murs, Autres traits, Textes, Pièces, Murs, Baies, pour contrôler ce que
  le logiciel a reconnu. Survol d'une pièce ou d'une baie = détail (surface, HSP et sa source, hauteur proposée…).
- Les hauteurs ne se lisent pas sur un plan : HSP du niveau, hauteur des portes et des fenêtres font l'objet
  d'**une question par page**, avec une valeur proposée (`rules/commun.yaml`, rubrique `valeurs_proposees`). Tant
  qu'elles ne sont pas confirmées, les lignes concernées restent en rouge.

Réglages de détection : `rules/commun.yaml`, rubrique `detection_plan` (épaisseur de trait des murs, calques, largeur
des baies, épaisseur maximale de mur, tolérances…).

### Corriger le plan (lot 3)
Bouton **✎ Modifier** au-dessus du plan :
- **Sélection** : cliquer une pièce, une baie ou un mur ouvre l'**inspecteur** (à droite) : nom, numéro, type
  sec/humide, HSP ; type et dimensions d'une baie ; **Supprimer** (ou touche Suppr).
- **Contour d'une pièce** : glisser un sommet (il s'aimante aux traits du plan), double-clic sur la pièce pour
  ajouter un sommet, Alt+clic sur un sommet pour le supprimer.
- **▱ Pièce** : cliquer les sommets, puis le premier point (ou Entrée) pour fermer ; Échap annule.
- **▭ Baie** : cliquer sur le bord d'une pièce, choisir porte/fenêtre, largeur, hauteur. La baie est déduite des
  pièces qu'elle touche (des deux côtés d'une cloison).
- **▬ Mur** : cliquer les deux extrémités de l'axe, saisir l'épaisseur.
- **↶ / ↷** (Ctrl+Z / Ctrl+Y) : annuler / rétablir.

Chaque correction recalcule immédiatement le métré et est inscrite au journal. Les éléments corrigés à la main sont
conservés si l'on relance la détection. Sous le tableau, **＋ Quantité sans géométrie** permet de saisir une quantité
hors plan (commentaire obligatoire, ligne marquée forcée).

### Exporter (lot 3)
Boutons en haut à droite :
- **⬇ Excel** : onglet **Détail** organisé par pièce (dimensions de la pièce sur sa ligne verte, chaque quantité
  calculée par formule, chaque vide en sous-ligne avec son seuil de déduction en formule, colonne « Qté forcée »
  saisissable en jaune), onglet **Récapitulatif DPGF** relié au détail (SOMME.SI.ENS), PU à saisir, montants et
  sous-totaux par lot, onglet **Paramètres** (règles et seuils appliqués). Toute modification du détail dans Excel
  recalcule les totaux.
- **⬇ Repérage PDF** : une page par plan, pièces colorées par articles DPGF, numéro et quantités de chaque pièce,
  baies, légende avec les totaux de la page, cartouche du projet.
- **CSV** (séparateur « ; », virgule décimale) et **JSON**.

### DPGF et rattachement (lot 4)
Importez le DPGF du dossier (Excel `.xlsx` ou CSV) comme n'importe quel fichier : la structure est reconnue seule
(ligne d'en-tête cherchée par mots-clés, colonnes dans n'importe quel ordre, lots, chapitres, descriptions sur
plusieurs lignes, sous-totaux ignorés, unités et « PM » normalisés). Onglet **Rattachement DPGF** sous le plan :
- pour chaque ouvrage métré, l'article proposé avec son **score** et sa **justification** (support, type de pièce,
  unité, libellé), les autres articles possibles, la quantité du DPGF et l'écart avec le métré ;
- **Valider**, **Rejeter**, ou choisir un autre article dans la liste (choix validé) ; « Valider les propositions
  ≥ 0,80 » en un clic ; « Proposer » recalcule les propositions sans toucher à vos décisions ;
- un rattachement validé remplace l'article par défaut dans le tableau, l'Excel (code et libellé du client, quantité
  du DPGF, écart) et le plan de repérage.

### Assistant (lot 4)
Onglet **Assistant** du panneau de droite.
- **Sans IA** (`LLM_ENABLED=false`, par défaut) : rien ne quitte le poste ; actions rapides « Résumé du métré »,
  « Relancer le calcul », « Proposer les rattachements DPGF » ; les questions sur données manquantes fonctionnent.
- **Avec IA** (`LLM_ENABLED=true`) : conversation en français. L'assistant n'agit que par 5 outils : `lire_metre`,
  `modifier_parametre`, `poser_question`, `proposer_rattachement`, `relancer_calcul`. Il ne crée aucune quantité, ne
  valide aucun rattachement, et pose une question quand une donnée manque. **Chaque action est inscrite au journal**
  (acteur « assistant »), et chaque appel au modèle dans le journal des appels (jetons envoyés et reçus, réponse
  servie depuis le cache). Seuls des extraits partent : votre message, un résumé d'une phrase et les résultats des
  outils ; jamais un fichier.
- **Claude** : renseigner `ANTHROPIC_API_KEY` dans `.env` (jamais dans Git) ; le SDK utilise aussi un profil
  `ant auth login`. En cas de refus de sécurité, l'API bascule automatiquement sur un autre modèle (paramètre
  `fallbacks`). **Ollama** : `LLM_PROVIDER=ollama`, `OLLAMA_MODEL=<un modèle qui gère les outils>` ; tout reste local.

### Plans scannés, images, DXF et DWG (lot 5)
- **Image (JPG, PNG) ou PDF scanné** : reconnu automatiquement (page faite d'une image). Les murs sont vectorisés
  (traits épais, aplats), les traits fins servent aux cotes, vitrages et battants, les textes sont lus par
  **Tesseract** s'il est installé (noms de pièces, surfaces, cotes, cartouche). Bandeau : « Scan 300 dpi · OCR : n
  textes ». Sans OCR, les pièces sont nommées « Local n » et l'échelle est à caler (bouton 📏). Avec l'assistant IA
  activé, **Lire avec l'IA** envoie l'image réduite du plan au modèle pour lire les noms et l'échelle (action
  volontaire, journalisée).
- **DXF** : lu tel quel (échelle 1 dans ses unités). Les calques de murs sont reconnus par leur nom (`mur`,
  `cloison`, `A-WALL`…, liste dans `commun.yaml`) ; sinon une question demande lesquels choisir, et le bouton
  « Modifier » du bandeau permet de les changer.
- **DWG** : converti en DXF à l'import par **ODA File Converter** (gratuit, à installer ; chemin dans
  `ODA_CONVERTER_PATH`). Sans l'outil, le fichier est marqué « à traiter manuellement » avec la marche à suivre
  (ou exportez un DXF depuis le logiciel de CAO).

Installation facultative sous Windows : Tesseract (« Tesseract at UB Mannheim », cocher le français) et ODA File
Converter ; renseigner `TESSERACT_PATH` et `ODA_CONVERTER_PATH` dans `.env`. L'image Docker inclut Tesseract.

### Autres lots, chiffrage, comparaison, 3D (lot 6)
- **Lots** : à la création du projet, cochez les lots (peinture, cloisons, sols, plinthes, faïence, menuiseries
  intérieures et extérieures). Les **cloisons** sont métrées par mur (longueur d'axe × hauteur − baies > 0,50 m²) :
  hauteur de la maquette, sinon HSP la plus haute des pièces contiguës (indiquée dans le détail, confiance orange).
  Les **menuiseries** sont comptées une fois par baie, regroupées par dimensions (« Bloc-porte 0,90 × 2,04 m »).
- **Revêtement de sol** : proposé selon le type de pièce (humide → carrelage, sèche → sol souple, `commun.yaml`) ;
  à changer dans l'inspecteur de la pièce (liste des revêtements de `commun.yaml`). Les trous du contour d'une pièce
  (gaine, poteau) sont des **emprises** déduites des sols au-delà de 0,25 m².
- **Bibliothèque de prix** : importez un Excel/CSV (code, désignation, unité, PU) en choisissant le type
  « Bibliothèque de prix ». Elle sert à tous vos projets ; réimporter un fichier du même nom remplace ses prix.
- **Chiffrage** (onglet « Chiffrage et comparaison ») : PU = PU saisi (cellule jaune) > bibliothèque (même code,
  sinon libellé comparable) > PU du DPGF validé ; l'origine de chaque PU est affichée, un PU introuvable reste
  « à saisir » (jamais inventé). Montants arrondis au centime comme Excel, sous-totaux par chapitre et par lot, total HT.
  Les PU sont reportés dans le récapitulatif Excel.
- **Comparaison DPGF** : quantité du DPGF client / quantité métrée par article rattaché (validé) ; écart signalé au-delà
  de `comparaison.seuil_ecart_pct` (5 %), en rouge dans l'interface et dans l'Excel ; articles « non métrés » et
  ouvrages « absents du DPGF » listés.
- **Vue 3D** (bouton « Vue 3D » au-dessus du plan) : dalles des pièces (couleur sèche/humide), murs extrudés à leur
  hauteur (cloisons métrées en ocre), baies ; niveaux empilés et masquables. Un clic sur un volume affiche ses lignes
  de métré et filtre le tableau.

## Règles de métré
Fichiers YAML dans `rules/`, chargés et validés au démarrage (une erreur de formule ou de seuil empêche le démarrage
avec un message explicite) :
- `rules/commun.yaml` : HSP proposée par défaut, mots-clés sèche/humide, tolérances de détection ;
- `rules/peinture.yaml` : murs (périmètre × HSP − vides > 0,50 m²), plafonds (surface), boiseries de portes, pièces
  sèches et humides séparées, article DPGF par défaut ;
- `rules/cloisons.yaml`, `sols.yaml`, `plinthes.yaml`, `faience.yaml`, `menuiseries_interieures.yaml`,
  `menuiseries_exterieures.yaml` (lot 6) : **règles par défaut à valider selon le CCTP**.

Portées (`portee`) et variables de `formule` :
- `piece` : `surface`, `surface_brute` (avant emprises), `perimetre`, `hsp` ;
- `ouverture` : en plus `largeur`, `hauteur`, `allege`, `surface_ouverture` ; `par_piece: false` = baie comptée une
  seule fois (menuiseries) ;
- `mur` : `longueur`, `hauteur`, `epaisseur`.

`constantes` (ex. `hauteur_pose: 2.00`) s'utilisent dans la formule. Filtres : `filtre_pieces` (égalité, liste,
`nom_contient`, `revetement_sol`), `filtre_ouvertures`, `filtre_murs` (`type_contient`, `epaisseur_max`, `_min`).
Déductions : `objet: ouverture` (seuil en m², tableaux), `mesure: largeur` (seuil en m, plinthes), `objet: emprise`,
`zone_hauteur: <constante>` (partie de la baie sous la hauteur de pose, faïence). Libellé d'ouvrage avec champs
(`"Bloc-porte {largeur} × {hauteur} m"`) : comptage par dimension. Fonctions : `min`, `max`, `abs`, `round`.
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

**Banc de précision** (CDC §7.1, recette du lot 2) :
```bash
.venv/bin/python benchmark/banc_precision.py
```
Il lit `benchmark/reference.xlsx` (onglet `plans` : fichier, page, échelle connue ; onglet `pieces` : fichier, page,
pièce, surface manuelle), importe chaque plan (PDF, scans JPEG/PDF, DXF) trouvé dans `samples/pdf/reference/`,
`samples/scans/`, `samples/dxf/` (ou `--dossier`, répétable ; `--filtre` pour une partie), compare et écrit
`benchmark/rapports/banc_precision.html`. Critères : écart global ≤ 3 % (vectoriel, DXF) ou ≤ 5 % (scan), ≥ 90 % des
pièces ; le rapport indique aussi le taux de noms lus. Les scans de test sont régénérés s'ils manquent
(`samples/scans/generer_scans.py`). **Pour vos plans réels** : déposez les PDF dans un dossier, complétez un
`reference.xlsx` au même format et lancez `banc_precision.py --reference … --dossier …`.

**Banc de rattachement DPGF** (recette du lot 4) : `.venv/bin/python benchmark/banc_rattachement.py` lit
`benchmark/reference_dpgf.xlsx` (onglet `attendus` : fichier, code de règle, code d'article attendu) et les DPGF de
`samples/dpgf/` (ou `--dossier`) ; rapport `benchmark/rapports/banc_rattachement.html`. Pour un DPGF réel :
déposez-le, ajoutez ses lignes attendues dans la référence et relancez.

Performance : `.venv/bin/python benchmark/perf_a1.py` (A1 de 9 logements + 20 000 traits parasites).

Recette du lot 6 : `test_recette_lot6.py` (chaque règle de chaque YAML a son test ; sur l'IFC d'exemple, tous lots
confondus, chaque total égale le calcul à la main) ; jeux par lot dans `test_lots_extensions.py`, chiffrage
`test_chiffrage.py`, comparaison `test_comparaison.py`, Excel multi-lots `test_export_lots.py`, 3D `test_maquette3d.py`.

Recette du lot 3 : `test_recette_lot3.py` (une correction sur le plan modifie l'Excel ; chaque total du
récapitulatif, recalculé par LibreOffice, égale la somme du détail, y compris après modification du détail). Les
tests d'export utilisent LibreOffice (`soffice`) pour recalculer réellement les formules ; ils sont ignorés s'il est
absent.

Échantillons régénérables : `python samples/ifc/generer_ifc_exemple.py`, `python samples/pdf/generer_pdf_exemple.py`,
`python samples/pdf/generer_plans_reference.py` (3 plans de référence + `benchmark/reference.xlsx`),
`python samples/dpgf/generer_dpgf_exemples.py` (3 DPGF + `benchmark/reference_dpgf.xlsx`).

## Arborescence
```
backend/app/{api, core, models, importers/{pdf,ifc,dxf,image,dpgf}, detection, metre, rules_engine, assistant, exports, chiffrage}
backend/tests/          tests unitaires, d'intégration et de recette
frontend/src/           pages, components/{PlanViewer, MetreTable, AssistantPanel, Rattachement, Chiffrage, Visionneuse3D}, api
rules/                  règles YAML par lot
samples/                fichiers d'exemple (et leurs scripts de génération)
benchmark/              références de recette et banc de précision
docs/                   CDC, décisions, architecture, plan des lots
```
