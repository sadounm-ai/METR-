# Plan détaillé – Lot 3 (Correction et exports)

Objectif CDC : édition des formes, quantités forcées, export Excel avec formules, plan de repérage PDF.
Recette : une correction sur le plan met à jour l'Excel ; chaque total de l'Excel se recalcule depuis le détail.

## Édition des formes (EF-32, EF-33, EF-34)
- `backend/app/edition/service.py` : chaque modification est une **édition** (table `edition`) qui mémorise l'état
  avant/après des objets touchés (pièce, baie, mur). Après chaque édition : rattachement des baies de la page
  recalculé, métré du projet recalculé, entrée au journal.
- Pièce : déplacer / ajouter / supprimer un sommet (= nouveau contour), créer, supprimer, renommer, type, HSP.
- Baie : créer en cliquant sur le bord d'une pièce (largeur, hauteur, type), modifier, supprimer.
- Mur : créer (axe + épaisseur), supprimer.
- Annuler / rétablir (EF-34) : pile des éditions du projet ; une nouvelle édition vide la pile « rétablir ».
- Un élément créé ou modifié à la main passe en source « manuel », confiance verte pour la géométrie ;
  une nouvelle détection automatique le conserve et ignore les pièces détectées qui le recouvrent.
- Quantité manuelle sans géométrie (EF-33) : ligne forcée, commentaire obligatoire, rattachée à une règle.

## Exports (EF-60, EF-61, EF-62)
- `exports/excel.py` (openpyxl) :
  - onglet **Détail**, organisé par pièce (niveau → logement → pièce) : une ligne par quantité avec les
    dimensions en cellules (surface, périmètre, HSP, largeur, hauteur) et la **formule de la règle YAML traduite en
    formule Excel** ; sous-lignes de déduction avec le **seuil en formule** (`SI(surface > seuil ; surface ; 0)`) ;
    quantité calculée = brut − déductions ; colonne « quantité forcée » saisissable ; quantité retenue =
    `SI(forcée vide ; calculée ; forcée)` ;
  - onglet **Récapitulatif DPGF** : une ligne par article, quantité = `SOMME.SI.ENS` sur le détail, PU, montant,
    sous-totaux par lot et total général ;
  - onglet **Paramètres** : projet, règles et seuils appliqués, sources, date.
- `exports/reperage.py` (PyMuPDF) : une page par plan ; pièces colorées par combinaison d'articles DPGF, baies,
  numéro et quantités de chaque pièce, légende (couleur → articles, totaux), cartouche projet. Plan PDF d'origine
  conservé en fond ; plan IFC redessiné à l'échelle.
- CSV et JSON du métré (EF-62).

## API
- `PATCH/DELETE /api/pieces/{id}`, `POST /api/pages/{id}/pieces`
- `POST /api/pages/{id}/ouvertures`, `PATCH/DELETE /api/ouvertures/{id}`
- `POST /api/pages/{id}/murs`, `DELETE /api/murs/{id}`
- `POST /api/projets/{id}/annuler`, `POST /api/projets/{id}/retablir`, `GET /api/projets/{id}/historique`
- `POST /api/projets/{id}/lignes` (quantité manuelle)
- `GET /api/projets/{id}/export/excel|reperage|csv|json`

## Interface
Mode « Modifier » de la visionneuse : sélection, poignées de sommets déplaçables, double-clic sur un bord = nouveau
sommet, Alt+clic sur un sommet = suppression, outils « Nouvelle pièce », « Nouvelle baie », « Nouveau mur »,
inspecteur des propriétés, Supprimer, Annuler / Rétablir (Ctrl+Z / Ctrl+Y). Boutons d'export.

## Tests
`test_edition.py`, `test_export_excel.py` (recalcul réel par LibreOffice, comparaison au moteur, modification d'une
cellule de détail → total recalculé), `test_reperage.py`, `test_recette_lot3.py` (critère §8).
