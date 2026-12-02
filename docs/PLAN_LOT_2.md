# Plan détaillé – Lot 2 (PDF vectoriel)

Objectif CDC : extraction des traits et textes, calage d'échelle, détection des pièces et murs, visualisation des
calques. Recette : sur 3 plans vectoriels de référence, 90 % des pièces détectées et écart de surface ≤ 3 %.

## Chaîne de traitement
1. **Extraction** (`importers/pdf/extraction.py`) : `page.get_drawings()` → segments (lignes, côtés de rectangles,
   polylignes) avec épaisseur, couleur, calque (OCG) ; courbes (arcs de portes) ; remplissages (poché, hachures) ;
   `page.get_text("dict")` → lignes de texte avec boîte et taille. Coordonnées en points PDF, rotation de page appliquée.
2. **Échelle** (`detection/echelle.py`) : (a) texte du cartouche « Échelle 1/50 », (b) cotes connues : texte numérique
   posé sur une ligne de cote → vote des rapports valeur/longueur, (c) calage utilisateur sur deux points.
   Désaccord ou absence → page « échelle à caler » + question. Matrice plan → réel stockée (`page_plan`).
3. **Sélection des traits de murs** : épaisseur de trait ≥ seuil, calques dont le nom contient un mot-clé, contours des
   remplissages sombres (poché). Seuils dans `rules/commun.yaml` (`detection_plan`).
4. **Détection** (`detection/plan_vectoriel.py`, en mètres, réutilisable pour le DXF au lot 5) :
   accrochage des extrémités → fermeture des baies (pont entre extrémités colinéaires séparées d'une largeur de baie)
   → `polygonize` → faces classées : pièce (contient une étiquette ou assez large), mur (face mince), baie (face pont).
   Étiquettes : nom, surface affichée (contrôle → confiance), HSP éventuelle. Porte / fenêtre : arc de battant,
   traits de vitrage, sinon position (entre deux pièces → porte).
5. **Enregistrement** (`importers/pdf/service.py`) : pièces, murs, ouvertures, liens, questions groupées par page
   (échelle, HSP du niveau, hauteur des portes, hauteur des fenêtres, type de pièce inconnu).

## API
- `GET /api/pages/{id}/calques` : traits (murs / autres), remplissages, textes, en points PDF.
- `POST /api/pages/{id}/echelle` : `{echelle: 50}` ou `{p1, p2, distance_m}` → recalcul de la matrice + détection.
- `POST /api/pages/{id}/detecter` : relance la détection (remplace la détection automatique précédente).
- `GET /api/pages/{id}/geometries` : renvoie aussi la matrice pour superposer sur le rendu PDF.
- Questions de niveau page : `page:{id}:echelle|hsp|hauteur_porte|hauteur_fenetre`.

## Interface
Visionneuse PDF : calques activables (plan, traits murs, autres traits, textes, pièces, murs, baies), outil
« Caler l'échelle » (deux clics + distance), bouton « Détecter », état de l'échelle et de la détection.

## Banc de précision (§7.1)
`benchmark/reference.xlsx` (onglets `plans` et `pieces`) + `benchmark/banc_precision.py` → rapport HTML
(taux de pièces détectées, écart de surface par pièce et global). 3 plans de synthèse générés par
`samples/pdf/generer_plans_reference.py` : logement 1/50 (doubles traits + mobilier + cotes), bureaux 1/100 (murs
pochés), réhabilitation sans échelle écrite (échelle par les cotes, murs hachurés, local sans étiquette).

## Tests
`test_extraction_pdf.py`, `test_echelle.py`, `test_plan_vectoriel.py` (cas calculés à la main),
`test_import_pdf.py` (intégration API), `test_recette_lot2.py` (critère §8).
