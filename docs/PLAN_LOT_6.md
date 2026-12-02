# Plan détaillé – Lot 6 (Extensions)

Objectif CDC : autres lots (cloisons, sols, plinthes, faïence), chiffrage, comparaison DPGF, visionneuse 3D.
Recette : un jeu de test par lot ajouté, tous verts.

## 1. Moteur : ce qu'il faut pour les nouveaux lots (sans rien coder en dur)
- Portée **mur** (cloisons) : variables `longueur`, `hauteur`, `epaisseur` ; filtres `type_contient`,
  `epaisseur_min/max` ; hauteur = hauteur du mur, sinon HSP la plus haute des pièces contiguës ; baies du mur
  (IFC : lien mur ↔ baie ; plan détecté : baie la plus proche, et longueur du mur complétée de la baie qui l'interrompt).
- Portée **ouverture unique** (`par_piece: false`) : une baie comptée une seule fois (menuiseries en U ou m²).
- **Constantes** de règle (`constantes: {hauteur_pose: 2.00}`) utilisables dans la formule.
- **Déductions** : mesure `largeur` (plinthes : largeur des portes), objet `emprise` (trous de la pièce : gaines,
  poteaux, au-delà d'un seuil), `zone_hauteur` (faïence : seule la partie de la baie sous la hauteur de pose).
- Filtres de pièce `nom_contient` (faïence des salles d'eau) et `revetement_sol`.
- Libellé d'ouvrage avec champs (`Bloc-porte {largeur} × {hauteur}`) : comptage par dimension automatique.
- Variable `surface_brute` (avant déduction des emprises).

## 2. Lots (un fichier YAML + un jeu de tests chacun)
`cloisons.yaml` (06), `sols.yaml` (08), `plinthes.yaml` (08), `faience.yaml` (08), `menuiseries_interieures.yaml`
(05), `menuiseries_exterieures.yaml` (04). Revêtement de sol par pièce (`revetement_sol`, proposé selon sec/humide,
modifiable dans l'inspecteur).

## 3. Chiffrage (EF-53) et comparaison DPGF (EF-54)
- Bibliothèque de prix (Excel/CSV, type « prix ») lue avec le lecteur de DPGF.
- PU d'un article : saisi > bibliothèque (même code, sinon libellé proche et même unité) > PU du DPGF ; source affichée.
- `GET /chiffrage` : quantités × PU, sous-totaux par lot, total HT ; `PUT /chiffrage/prix` pour saisir un PU.
- `GET /comparaison` : quantité DPGF client / métré, écart, signalement au-delà du seuil (`commun.yaml`).
- Excel : PU reportés dans le récapitulatif (montants en formules), écarts hors seuil en rouge.

## 4. Visionneuse 3D (EF-63)
three.js : murs extrudés à leur hauteur, sols des pièces colorés par type ; clic sur un volume = sélection de la pièce
et de ses lignes de métré (ou du mur et de ses lignes de cloison).

## 5. Tests
`test_lot_cloisons.py`, `test_lot_sols.py`, `test_lot_plinthes.py`, `test_lot_faience.py`, `test_lot_menuiseries.py`
(calculs à la main sur l'IFC d'exemple et cas unitaires), `test_chiffrage.py`, `test_comparaison.py`,
`test_recette_lot6.py`.
