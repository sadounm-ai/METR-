# Plan détaillé – Lot 5 (DWG et plans scannés)

Objectif CDC : conversion DWG, détection par vision sur images, indice de confiance.
Recette : banc de précision (§7.1) atteint sur les plans scannés (proposition CDC : écart global ≤ 5 % après
correction des alertes rouges).

## Principe : tout plan devient des « primitives » et passe par la même chaîne
`importers/*` produit des primitives (segments, courbes, aplats, textes) dans un repère de page ; la chaîne du lot 2
(échelle → détection → questions → enregistrement) est réutilisée telle quelle.

## DWG / DXF (EF-13) – `importers/dxf/`
- `conversion.py` : DWG → DXF par ODA File Converter en ligne de commande (`ODA_CONVERTER_PATH`), dossier temporaire,
  délai maximal, message clair si l'outil est absent.
- `lecteur.py` (ezdxf) : LINE, LWPOLYLINE, POLYLINE, ARC, CIRCLE, HATCH plein (poché), TEXT, MTEXT, INSERT (blocs
  éclatés récursivement), DIMENSION ignorées pour les murs. Unités `$INSUNITS` ; si absentes : déduites de l'emprise
  (orange) + question. Calques de murs : mots-clés de `commun.yaml` ; sinon question « quels calques sont des murs ? »
  et choix dans l'interface.
- Rendu PNG du dessin (OpenCV) pour la visionneuse et les vignettes ; repère de page normalisé (matrice stockée).

## Images et PDF scannés (EF-14) – `importers/raster/`
- PDF : une page est « scannée » si elle porte une image couvrant l'essentiel de la page et presque aucun trait.
- Prétraitement OpenCV : niveaux de gris, normalisation du fond, binarisation (Otsu), redressement (angle dominant
  des traits, ≤ 5°).
- Murs : ouverture morphologique qui supprime les traits fins (mobilier, textes, hachures, cotes) → masque des murs →
  contours polygonaux → segments (comme un poché vectoriel). Traits fins → segments (LSD) pour les cotes, vitrages,
  battants.
- Textes : OCR Tesseract si installé (`TESSERACT_PATH`, langue fra) → étiquettes de pièces, cartouche, cotes,
  surfaces. Sans OCR : pièces « Local n » et échelle à caler.
- Assistance IA optionnelle (`LLM_ENABLED`) : « Lire le plan avec l'IA » envoie l'image réduite du plan pour
  obtenir noms de pièces et échelle (sortie structurée) ; action explicite, journalisée et comptée.

## Indice de confiance (EF-27)
Tout élément issu d'un scan est au mieux orange tant que l'échelle n'est pas confirmée par des cotes ou des surfaces
lues ; baies typées par position orange ; étiquette OCR peu sûre orange. Légende vert/orange/rouge déjà en place.

## Détection commune
Nouveau critère « battant » : un trait fin de la longueur de la baie, perpendiculaire, partant d'un jambage → porte
(utile aux scans et aux dessins sans arc).

## Banc et recette
Plans scannés de synthèse : les 3 plans de référence imprimés puis « scannés » (300 dpi, gris, flou, bruit,
inclinaison 0,6°, JPEG) en PNG et en PDF image ; une version DXF du logement (calques, blocs de portes, cotes).
`benchmark/reference.xlsx` complété ; critère scanné ≤ 5 %.
