> Transcription du cahier des charges PDF (source : Cahier_des_charges_MetreLocal.pdf, 02/12/2026). En cas de doute, ce document fait foi.

# Cahier des charges – Logiciel de métré IA en local (type Metr) 

Dec 2, 2026 · Mourad Sadoun 

## 1. Objet et périmètre 

Le projet consiste à développer **MétréLocal** , une application de métré assisté par IA qui fonctionne entièrement sur un poste local. Elle reproduit les fonctions d'un outil comme Metr, sans en copier le code, l'interface ni la marque. 

#### **Dans le périmètre :** 

- Import de plans PDF (vectoriels et scannés), DWG/DXF, images et maquettes IFC. 

- Métré automatique des pièces, murs, cloisons, ouvertures, sols, plafonds, plinthes, faïence, peinture et façades. 

- Correction manuelle sur le plan, avec traçabilité de chaque quantité. 

- Assistant conversationnel en français qui pose des questions quand une donnée manque. 

- Rapprochement des quantités avec les articles d'un DPGF et chiffrage avec une bibliothèque de prix. 

Exports : Excel avec formules, plan de repérage PDF, visionneuse 3D. 

**Hors périmètre (version 1) :** multi-utilisateurs, abonnements et paiement, hébergement cloud, fichiers RVT et ArchiCAD natifs (passer par l'IFC). 

**Contrainte « local » :** les fichiers, la base de données et les calculs restent sur le poste. Seuls les appels au modèle de langage (API Claude) sortent, et ils doivent pouvoir être désactivés ou remplacés par un modèle local (Ollama). 

## 2. Utilisateurs et cas d'usage 

|Utilisateur|Besoin principal|Cas d'usage type|
|---|---|---|
|Économiste de la<br>construction|Quantités fiables et<br>justifiables|Métré d'un lot peinture sur un plan<br>de 9 logements, export DPGF|
|Conducteur de travaux /<br>entreprise|Vérifier un DPGF avant<br>de répondre|Comparer les quantités du DPGF<br>client avec le métré recalculé|
|Bureau d'études|Quantités depuis la<br>maquette|Extraction IFC des surfaces de<br>cloisons par niveau|




|Utilisateur|Besoin principal|Cas d'usage type|
|---|---|---|
|Formateur / apprenant|Comprendre la méthode|Démonstration pas à pas, plan de|
||de métré|repérage commenté|



**Parcours principal :** créer un projet → importer les plans et pièces écrites → choisir le ou les lots → lancer le métré automatique → répondre aux questions de l'assistant → corriger sur le plan → rattacher au DPGF → chiffrer → exporter. 

## 3. Exigences fonctionnelles 

Chaque exigence porte un identifiant (EF-xx) et une priorité : **P1** = MVP, **P2** = version 1, **P3** = évolution. 

### 3.1 Projets et fichiers 

|ID|Exigence|Priorité|
|---|---|---|
|EF-01|Créer, ouvrir, dupliquer et archiver un projet (nom,<br>adresse, phase, lots)|P1|
|EF-02|Importer plusieurs fichiers par projet et les classer<br>par niveau (RDC, R+1…)|P1|
|EF-03|Afficher les plans en vignettes et en plein écran<br>avec zoom et panoramique|P1|
|EF-04|Sauvegarder automatiquement le projet et garder<br>un historique des versions du métré|P2|



### 3.2 Import des plans et maquettes 

|ID|Exigence|Priorité|
|---|---|---|
|EF-10|PDF vectoriel mono ou multi-pages : extraire traits,<br>polylignes, hachures, textes et cotes|P1|
|EF-11|Détecter l'échelle (cartouche, cote connue) ou la<br>faire caler par l'utilisateur sur une cote|P1|
|EF-12|IFC (2x3, 4) jusqu'à 100 Mo : lire IfcSpace, IfcWall,<br>IfcDoor, IfcWindow, IfcSlab, IfcCovering et leurs<br>quantités (Qto)|P1|




|ID|Exigence|Priorité|
|---|---|---|
|EF-13|DWG / DXF : conversion DWG → DXF puis lecture<br>des calques, polylignes et blocs|P2|
|EF-14|PDF scanné et images (PNG, JPG) : détection des<br>pièces, murs et ouvertures par vision|P2|
|EF-15|Pièces écrites : CCTP en PDF, DPGF en Excel ou<br>CSV, bibliothèque de prix en Excel|P1|
|EF-16|Message clair si le format n'est pas pris en charge<br>(RVT, PLN, DWF, Word) avec la conversion à faire|P1|



### 3.3 Reconnaissance et métré 

|ID|Exigence|Priorité|
|---|---|---|
|EF-20|Reconnaître les pièces (contour, nom, numéro,<br>surface)|P1|
|EF-21|Reconnaître murs et cloisons (axe, épaisseur,<br>longueur, type)|P1|
|EF-22|Reconnaître portes et fenêtres (largeur, hauteur,<br>allège) et les rattacher aux murs|P1|
|EF-23|Calculer surfaces, linéaires et comptages, par<br>pièce, par logement et par niveau|P1|
|EF-24|Déduire automatiquement les ouvertures selon les<br>règles du lot (seuils paramétrables)|P1|
|EF-25|Appliquer une hauteur sous plafond par pièce, par<br>logement ou par niveau|P1|
|EF-26|Classer les pièces sèches et humides pour les lots<br>peinture, faïence et sols|P1|
|EF-27|Indiquer un indice de confiance par élément<br>détecté (vert, orange, rouge)|P2|




### 3.4 Correction et traçabilité 

|ID|Exigence|Priorité|
|---|---|---|
|EF-30|Tracer chaque quantité sur le plan (calque coloré<br>par article)|P1|
|EF-31|Cliquer une ligne de métré met en évidence sa<br>géométrie, et inversement|P1|
|EF-32|Modifier une forme à la main : déplacer un sommet,<br>ajouter ou supprimer une pièce, un mur, une<br>ouverture|P1|
|EF-33|Saisir une quantité manuelle avec commentaire,<br>signalée comme « forcée »|P1|
|EF-34|Annuler et rétablir les modifications|P2|



### 3.5 Assistant conversationnel 

|ID|Exigence|Priorité|
|---|---|---|
|EF-40|Dialogue en français dans un panneau latéral|P1|
|EF-41|Questions automatiques sur les données<br>manquantes (hauteur de porte, HSP, type de<br>revêtement), avec valeur proposée à accepter ou<br>corriger|P1|
|EF-42|Commandes en langage naturel : « métré peinture<br>murs et plafonds, pièces humides à part »|P2|
|EF-43|L'assistant agit uniquement via des outils définis<br>(lecture du métré, modification d'un paramètre,<br>relance d'un calcul) et chaque action est<br>journalisée|P1|
|EF-44|Mode hors ligne : règles par défaut sans assistant,<br>ou modèle local via Ollama|P2|




### 3.6 DPGF, CCTP et chiffrage 

|ID|Exigence|Priorité|
|---|---|---|
|EF-50|Importer un DPGF et reconnaître sa structure (lot,<br>chapitre, article, unité, quantité, PU)|P1|
|EF-51|Proposer le rattachement de chaque quantité à un<br>article (correspondance par libellé et unité), à<br>valider par l'utilisateur|P1|
|EF-52|Lire le CCTP pour en tirer les prescriptions utiles<br>au métré (hauteurs, finitions, règles de déduction)|P2|
|EF-53|Chiffrer avec la bibliothèque de prix de l'utilisateur<br>(PU × quantité, sous-totaux par chapitre)|P2|
|EF-54|Comparer les quantités du DPGF importé avec le<br>métré calculé et signaler les écarts au-delà d'un<br>seuil|P2|



### 3.7 Exports 

|ID|Exigence|Priorité|
|---|---|---|
|EF-60|Export Excel : un onglet détail par pièce avec<br>formules actives, un onglet récapitulatif DPGF relié<br>au détail|P1|
|EF-61|Plan de repérage PDF : pièces colorées par article<br>DPGF, légende, cartouche projet|P1|
|EF-62|Export CSV et JSON du métré|P2|
|EF-63|Visionneuse 3D : murs et dalles extrudés depuis le<br>métré, clic sur un volume = ligne de métré|P3|
|EF-64|Export IFC simplifié de la maquette reconstituée|P3|



## 4. Règles de métré par lot 

Les règles sont stockées dans des fichiers de configuration (YAML), un par lot, modifiables sans toucher au code. Les seuils ci-dessous sont des **valeurs par défaut à valider** par l'économiste et à aligner sur le CCTP de chaque projet. 


|Lot|Ouvrages<br>métrés|Unité|Règle de calcul|Déductions<br>(paramétrables)|
|---|---|---|---|---|
|Peinture|Murs,<br>plafonds,<br>boiseries|m²|Murs = périmètre ×<br>HSP ; plafonds =<br>surface pièce ;<br>pièces sèches et<br>humides séparées|Vides au-delà d'un<br>seuil (ex. 0,50 m²) ;<br>tableaux ajoutés ou<br>non|
|Cloisons /<br>doublages|Cloisons,<br>doublages,<br>gaines|m² ou<br>ml|Longueur d'axe ×<br>hauteur, par type<br>(épaisseur,<br>parement)|Baies au-delà d'un seuil|
|Revêtements<br>de sols|Carrelage, sols<br>souples,<br>parquet|m²|Surface pièce, par<br>type de<br>revêtement|Emprises fixes (gaines,<br>poteaux) au-delà d'un<br>seuil|
|Plinthes|Plinthes|ml|Périmètre pièce|Largeur des portes|
|Faïence|Faïence murale|m²|Linéaire de mur<br>concerné × hauteur<br>de pose|Ouvertures dans la<br>zone|
|Faux plafonds|Plafonds<br>suspendus|m²|Surface pièce|Aucune par défaut|
|Menuiseries<br>intérieures|Portes, blocs-<br>portes|U|Comptage par type<br>et dimension|—|
|Menuiseries<br>extérieures|Fenêtres,<br>portes-<br>fenêtres|U et<br>m²|Comptage +<br>surface de baie par<br>type|—|
|Façades /<br>ravalement|Enduit,<br>peinture<br>façade|m²|Longueur de<br>façade × hauteur|Baies au-delà d'un seuil|
|Gros œuvre<br>(IFC)|Voiles, dalles,<br>poteaux,<br>poutres|m²,<br>m³, ml|Quantités Qto de la<br>maquette|Selon réservations<br>modélisées|



#### **Format d'une règle (exemple) :** 


```
lot: "09 - Peinture"
ouvrage: "Peinture murs pièces sèches"
unite: m2
filtre_pieces: {type: seche}
formule: "perimetre * hsp"
deductions:
  - objet: ouverture
    seuil_m2: 0.50
    ajouter_tableaux: false
article_dpgf_defaut: "09.02.01"
```

Le MVP couvre le lot **Peinture** . Chaque nouveau lot s'ajoute par un fichier de règles et un jeu de test. 

## 5. Architecture technique locale 

L'application est un serveur Python local servi à une interface web ouverte dans le navigateur, sur le même poste. Les fichiers et la base restent sur le disque ; seul l'assistant peut envoyer des extraits à un LLM, et cette sortie se coupe par configuration. 



architecture locale · interface, serveur, stockage 


Le moteur de métré ne contient aucune règle en dur : il lit les fichiers YAML du §4, ce qui permet d'ajouter un lot sans modifier le code. 

|Couche|Technologie|Justification|
|---|---|---|
|Interface|React, TypeScript, Vite, Konva,<br>three.js|Calques vectoriels interactifs sur les<br>plans, 3D légère|
|API|FastAPI, Pydantic|Typage, documentation OpenAPI<br>automatique|
|PDF|PyMuPDF|Extraction des traits, textes et rendu<br>raster rapide|
|Géométrie|Shapely|Polygones des pièces, offsets de murs,<br>intersections|
|IFC|ifcopenshell|Lecture des entités et des Qto|
|DWG / DXF|ODA File Converter + ezdxf|Conversion gratuite puis lecture des<br>calques et blocs|
|Images|OpenCV + API vision du LLM|Prétraitement, puis détection assistée|
|Base|SQLite + SQLAlchemy|Un fichier, aucune installation de<br>serveur|
|Exports|openpyxl, PyMuPDF / ReportLab|Excel avec formules, PDF de repérage|
|LLM|SDK anthropic (tool use),<br>adaptateur Ollama|Assistant piloté par outils, mode hors<br>ligne possible|
|Lancement|start.bat, docker-compose.yml|Installation en un clic sous Windows|



## 6. Modèle de données 

Base SQLite unique par installation, géométries stockées en WKT ou GeoJSON en coordonnées réelles (mètres), avec la page source et la transformation plan → réel. 

|Table|Champs principaux|Rôle|
|---|---|---|
|projet|id, nom, adresse, phase, date_creation|Racine d'un projet|
|fichier|id, projet_id, type (pdf, dwg, ifc, image,<br>dpgf, cctp, prix), chemin, niveau, hash|Pièce importée|




|Table|Champs principaux|Rôle|
|---|---|---|
|page_plan|id, fichier_id, num_page, echelle,<br>matrice_transformation, statut_detection|Plan exploitable|
|piece|id, page_id, nom, numero, logement, type<br>(sèche, humide), hsp, geometrie,<br>confiance, source (auto, manuel, ifc)|Local détecté|
|mur|id, page_id, geometrie_axe, epaisseur,<br>hauteur, type, confiance|Mur ou cloison|
|ouverture|id, mur_id, type (porte, fenêtre), largeur,<br>hauteur, allege, confiance|Baie rattachée à un mur|
|regle|id, lot, ouvrage, unite, formule,<br>deductions_json|Règle de métré|
|ligne_metre|id, projet_id, regle_id, piece_id, quantite,<br>formule_detail, forcee, commentaire|Quantité calculée et<br>traçable|
|article_dpgf|id, fichier_id, code, libelle, unite,<br>quantite_client, pu|Article du DPGF<br>importé|
|rattachement|ligne_metre_id, article_id, statut (proposé,<br>validé), score|Lien quantité↔article|
|prix|id, code, libelle, unite, pu, source|Bibliothèque de prix|
|question_assistant|id, projet_id, objet, question,<br>valeur_proposee, valeur_retenue, statut|Questions et réponses|
|journal|id, date, acteur (utilisateur, assistant),<br>action, avant, apres|Traçabilité complète|



**Règle de traçabilité :** toute quantité exportée doit remonter à une géométrie, une règle et une page source. Une quantité sans géométrie est obligatoirement marquée « forcée » avec un commentaire. 

## 7. Exigences non fonctionnelles, précision et tests 

|Domaine|Exigence|
|---|---|
|Installation|Windows 10/11 en priorité ; lancement par un seul|
||script (<br>`start.bat`) ou<br>`docker compose up`;|
||aucune dépendance cloud hors API LLM|




|Domaine|Exigence|
|---|---|
|Confidentialité|Fichiers et base sur le disque local ; clé API dans un<br>fichier<br>`.env`jamais commité ; option « ne rien<br>envoyer au LLM »|
|Performance|Plan PDF vectoriel A1 traité en moins de 2 min sur<br>un PC portable 16 Go ; IFC de 100 Mo chargée en<br>moins de 3 min (objectifs à mesurer)|
|Robustesse|Un échec de détection n'interrompt pas le projet :<br>la page passe en « à traiter manuellement »|
|Ergonomie|Interface en français, unités m, m², ml, U ; décimales<br>avec virgule à l'affichage et dans les exports|
|Maintenabilité|Code typé (Python type hints, TypeScript), tests<br>automatisés, README d'installation, règles métier<br>hors du code|
|Coût LLM|Journal des appels avec tokens consommés ; cache<br>des réponses par empreinte de fichier|



### 7.1 Mesure de la précision 

La précision n'est pas déclarée, elle est **mesurée** sur un jeu de référence. 

1. Constituer 10 à 20 plans réels variés (logements, bureaux, réhabilitation ; vectoriels et scannés) avec un métré manuel de référence. 

2. Calculer pour chaque plan l'écart en % par ouvrage et le taux de pièces correctement détectées. 

3. Fixer les seuils d'acceptation avec l'économiste (proposition : écart global ≤ 3 % sur plans vectoriels, ≤ 5 % sur plans scannés après correction des alertes rouges). 

4. Relancer ce banc de test à chaque modification du moteur (test de non-régression). 

### 7.2 Tests 

- Tests unitaires des formules de métré et des déductions (cas simples calculés à la main). 

- Tests d'intégration : import d'un IFC exemple, d'un PDF exemple, export Excel ouvert et formules recalculées. 

- Banc de précision (7.1) avec rapport HTML généré automatiquement. 


## 8. Plan de livraison et critères de recette 

Le développement avance par lots courts. Un lot n'est commencé que lorsque le précédent passe sa recette. 

1. **Lot 0 – Socle** : structure du dépôt, backend FastAPI, frontend React, base SQLite, création de projet et import de fichiers. 

   - Recette : `start.bat` lance l'application ; un projet est créé, un PDF et un IFC sont importés et affichés. 

2. **Lot 1 – Métré IFC** : lecture IfcSpace, murs, ouvertures, quantités ; règles du lot Peinture appliquées. 

   - Recette : sur un IFC exemple, surfaces de murs et plafonds par pièce identiques à un calcul manuel à 1 % près. 

3. **Lot 2 – PDF vectoriel** : extraction des traits et textes, calage d'échelle, détection des pièces et murs, visualisation des calques. 

   - Recette : sur 3 plans vectoriels de référence, 90 % des pièces détectées et écart de surface ≤ 3 %. 

4. **Lot 3 – Correction et exports** : édition des formes, quantités forcées, export Excel avec formules, plan de repérage PDF. 

   - Recette : une correction sur le plan met à jour l'Excel ; chaque total de l'Excel se recalcule depuis le détail. 

5. **Lot 4 – Assistant et DPGF** : panneau de dialogue, questions sur données manquantes, import DPGF, rattachement proposé puis validé. 

   - Recette : sur un DPGF peinture réel, au moins 80 % des rattachements proposés sont justes ; toutes les actions de l'assistant sont dans le journal. 

6. **Lot 5 – DWG et plans scannés** : conversion DWG, détection par vision sur images, indice de confiance. 

Recette : banc de précision (7.1) atteint sur les plans scannés. 

7. **Lot 6 – Extensions** : autres lots (cloisons, sols, plinthes, faïence), chiffrage, comparaison DPGF, visionneuse 3D. 

Recette : un jeu de test par lot ajouté, tous verts. 

## 9. Prompt pour Claude Code 

Mode d'emploi : créer un dossier vide `metrelocal/` , y enregistrer ce cahier des charges sous `docs/CDC.md` , ouvrir Claude Code dans ce dossier et coller le prompt ci-dessous. Lancer ensuite un lot à la fois avec la phrase « Passe au lot N ». 


```
Tu es le développeur principal de MétréLocal, une application de métré
bâtiment assistée par IA qui fonctionne en local sur Windows. Le cahier des
charges complet est dans docs/CDC.md : lis-le en entier avant toute chose et
respecte-le. En cas de doute, le CDC fait foi ; s'il est muet, choisis
l'option la plus simple et note-la dans docs/DECISIONS.md.
```

##### `CONTEXTE MÉTIER` 

```
- Utilisateur : économiste de la construction français. Vocabulaire : métré,
DPGF, CCTP, lot, ouvrage, HSP, pièces sèches/humides, déduction des vides.
- Unités : m, m², m³, ml, U. Affichage et exports en français, virgule
décimale.
```

- `Toute quantité doit être traçable : géométrie + règle + page source. Jamais de quantité inventée.` 

##### `STACK IMPOSÉE` 

- `Backend : Python 3.12, FastAPI, SQLAlchemy + SQLite, Pydantic. - Géométrie et fichiers : PyMuPDF (PDF), Shapely (polygones), ifcopenshell (IFC), ezdxf (DXF), ODA File Converter appelé en ligne de commande pour DWG - > DXF (chemin dans .env), OpenCV pour les images.` 

- `Exports : openpyxl (Excel avec formules), PyMuPDF ou ReportLab (plan de repérage PDF).` 

```
- IA : SDK Python anthropic, modèle configurable dans .env
(ANTHROPIC_API_KEY, LLM_MODEL), utilisation du tool use ; adaptateur
alternatif Ollama ; option LLM_ENABLED=false.
```

```
- Frontend : React + TypeScript + Vite, affichage des plans en Konva (calques
vectoriels sur le rendu PDF), tableau de métré éditable, panneau assistant ;
three.js pour la 3D (lot 6).
```

- `Règles métier : fichiers YAML dans rules/, un par lot, chargés au démarrage. Aucun seuil métier en dur dans le code.` 

```
- Lancement : start.bat (crée le venv, installe, lance backend et frontend,
ouvre le navigateur) + docker-compose.yml en alternative.
```

##### `ARCHITECTURE DU DÉPÔT` 

```
metrelocal/
```

```
  backend/app/{api, core, models, importers/{pdf,ifc,dxf,image,dpgf},
detection, metre, rules_engine, assistant, exports}
  backend/tests/
```

```
  frontend/src/{pages, components/{PlanViewer, MetreTable, AssistantPanel},
api}
```

```
  rules/  (peinture.yaml en premier)
  samples/ (fichiers de test)
```

```
  benchmark/ (banc de précision)
```

```
  docs/ (CDC.md, DECISIONS.md, ARCHITECTURE.md)
```

##### `MÉTHODE DE TRAVAIL` 

```
1. Commence par proposer un plan détaillé du lot en cours (fichiers créés,
```


```
endpoints, tests), puis exécute-le sans attendre de validation sauf décision
irréversible.
```

`2. Travaille en TDD sur le moteur de métré : écris d'abord les tests avec des cas calculés à la main (ex. pièce 4,00 x 3,00 m, HSP 2,50 m, porte 0,90 x 2,04 m -> murs 35,00 m² brut, 33,16 m² net si la porte est déduite).` 

`3. À la fin de chaque lot : tous les tests passent, le README est à jour, tu exécutes les critères de recette du §8 du CDC et tu me donnes le résultat chiffré.` 

`4. Commits Git fréquents, messages en français.` 

`5. L'assistant IA n'agit que par des outils définis (lire_metre, modifier_parametre, poser_question, proposer_rattachement, relancer_calcul) ; chaque action est écrite dans la table journal.` 

`6. Si une détection est incertaine, n'invente pas : marque l'élément en confiance faible et crée une question pour l'utilisateur.` 

##### `INTERDITS` 

- `Copier le code, l'interface, les textes ou la marque d'un produit existant (Metr ou autre).` 

- `Envoyer des fichiers au LLM sans que LLM_ENABLED soit vrai ; envoyer le fichier entier quand un extrait suffit.` 

- `Mettre la clé API dans le code ou dans Git.` 

##### `PREMIÈRE TÂCHE` 

```
Lis docs/CDC.md, résume-moi en 10 lignes ta compréhension, liste tes
questions bloquantes (3 maximum), puis réalise le Lot 0 – Socle et le Lot 1 –
Métré IFC avec le lot Peinture.
```

#### **Prompts de suite :** 

- « Passe au lot 2. Voici 3 plans PDF de référence dans samples/pdf et leur métré manuel dans benchmark/reference.xlsx. » 

- « Ajoute le lot Cloisons : crée rules/cloisons.yaml selon le §4 du CDC, ses tests et un exemple. » 

- « Lance le banc de précision et donne-moi les 5 plus gros écarts avec leur cause probable. » 


