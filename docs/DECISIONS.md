# Décisions (CDC muet ou ambigu → option la plus simple)

| # | Date | Sujet | Décision | Raison |
|---|---|---|---|---|
| D01 | 02/12/2026 | Racine du dépôt | La racine du dépôt Git joue le rôle de `metrelocal/` | Évite un niveau de dossier inutile |
| D02 | 02/12/2026 | CDC | `docs/CDC.md` transcrit depuis le PDF fourni | Le fichier n'existait pas dans le dépôt |
| D03 | 02/12/2026 | Paramètres partagés | `rules/commun.yaml` (HSP proposée, classement sec/humide, tolérances de détection) en plus d'un fichier par lot | Ces paramètres servent à plusieurs lots (peinture, faïence, sols) ; aucun seuil dans le code |
| D04 | 02/12/2026 | Seuil de déduction | Vide déduit si surface **> seuil** ; un vide égal au seuil n'est pas déduit | Lecture usuelle « vides ≤ 0,50 m² non déduits » ; modifiable via `seuil_m2` |
| D05 | 02/12/2026 | Tableaux | Si `ajouter_tableaux: true` : (2 × hauteur + largeur) × `profondeur_tableaux_m`, uniquement pour les vides déduits (appui non compté) | Option la plus simple ; profondeur obligatoire dans le YAML |
| D06 | 02/12/2026 | Portes intérieures | Déduites de chaque pièce qu'elles desservent ; boiseries comptées une face par pièce (2 faces au total) | Chaque face de mur est peinte depuis sa pièce |
| D07 | 02/12/2026 | IFC → page source | Une `page_plan` par IfcBuildingStorey ; la source d'une ligne = « fichier – niveau » | Le CDC définit la page source pour les PDF ; équivalent IFC |
| D08 | 02/12/2026 | Géométrie IFC | Surface et périmètre calculés sur l'emprise de l'IfcSpace (géométrie 3D projetée) ; les Qto sont conservées pour contrôle (alerte orange si écart > 1 %) | Traçabilité géométrique exigée par le §6 |
| D09 | 02/12/2026 | HSP IFC | Priorité : Qto FinishCeilingHeight > Qto Height > hauteur géométrique de l'espace (orange) > valeur par défaut (rouge + question) | Ne jamais appliquer une valeur supposée en silence |
| D10 | 02/12/2026 | Donnée manquante | La valeur proposée est appliquée provisoirement, la pièce et ses lignes passent en confiance rouge et une question est créée ; la réponse relance le calcul | Le métré reste complet et chaque hypothèse est visible |
| D11 | 02/12/2026 | Baie ↔ pièce | Rattachement géométrique : le contour de la pièce longe la réservation sur ≥ 50 % de la largeur (tolérance 5 cm) ; IfcRelSpaceBoundary non exploité au lot 1 | Fonctionne aussi sur les maquettes sans limites d'espaces |
| D12 | 02/12/2026 | Logement | Lu depuis l'IfcZone qui regroupe les IfcSpace | Pratique la plus courante des exports |
| D13 | 02/12/2026 | Modèle de données | Ajout des tables `piece_ouverture` (une porte borde deux pièces) et `element_ifc` (dalles, revêtements + Qto) et de champs techniques (guid, attributs, quantite_calculee, confiance…) | Nécessaire à la traçabilité ; le §6 liste les « champs principaux » |
| D14 | 02/12/2026 | Duplication de projet | Copie des fiches et des fichiers puis ré-analyse ; les corrections manuelles et réponses ne sont pas encore copiées | À compléter au lot 3 (corrections manuelles) |
| D15 | 02/12/2026 | Recalcul | Les quantités forcées sont conservées ; la quantité calculée est mise à jour à côté pour comparaison | EF-33 + traçabilité |
| D16 | 02/12/2026 | Base | Schéma créé au démarrage (`create_all`), pas de migrations avant la version 1 | Simplicité ; Alembic à introduire avant diffusion |
| D17 | 02/12/2026 | Import IFC | Analyse synchrone pendant l'envoi du fichier | Suffisant pour les maquettes de test ; à passer en tâche de fond si l'objectif « 100 Mo < 3 min » l'exige |
| D18 | 02/12/2026 | Formules YAML | Évaluateur AST maison : + − × ÷ puissance, min, max, abs, round, variables autorisées par portée | Pas d'`eval` Python ; formule vérifiée au chargement |
| D19 | 02/12/2026 | Échantillons | IFC et PDF d'exemple générés par script (`samples/*/generer_*.py`) aux cotes rondes | Fichiers libres de droits et calculables à la main |
| D20 | 02/12/2026 | Interface | Navigation par ancre d'URL (`#/projets/12`), sans routeur ; l'interface compilée est servie par FastAPI si `frontend/dist` existe | Moins de dépendances |
| D21 | 02/12/2026 | Modèle LLM | `LLM_MODEL=claude-opus-5-5` dans `.env.example`, `LLM_ENABLED=false` par défaut | Configurable ; rien n'est envoyé tant que l'utilisateur ne l'active pas |
