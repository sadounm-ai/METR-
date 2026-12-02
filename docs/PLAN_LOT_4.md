# Plan détaillé – Lot 4 (Assistant et DPGF)

Objectif CDC : panneau de dialogue, questions sur données manquantes, import DPGF, rattachement proposé puis validé.
Recette : sur un DPGF peinture réel, ≥ 80 % des rattachements proposés sont justes ; toutes les actions de
l'assistant sont dans le journal.

## 0. Reliquat du lot 3
Duplication de projet complète : copie des pages (échelle, réponses), pièces, murs, baies, liens, questions,
quantités forcées et sans géométrie, DPGF et rattachements (au lieu d'une ré-analyse).

## 1. Import DPGF (EF-15, EF-50) – `importers/dpgf/lecteur.py`
Excel (xlsx) ou CSV (`;` ou `,`, UTF-8 ou Windows-1252). Ligne d'en-tête trouvée par mots-clés (n°/code,
désignation, unité, quantité, PU, montant). Lignes classées : lot, chapitre, article (a une unité), ligne de
description (complète l'article précédent), sous-total/total (ignorée). Unités normalisées (m², M2 → m2 ; ml ;
U/u/ens/ft → U…), quantités « PM » → vide, virgule décimale. Table `article_dpgf` complétée (lot, chapitre, ordre).

## 2. Rattachement (EF-51) – `dpgf/rattachement.py`
Une proposition par **ouvrage** (règle YAML) appliquée à toutes ses lignes de métré. Score déterministe et
explicable : support (murs, plafonds, portes…), type de pièce (sèche/humide), unité, similarité du libellé ;
mots-clés et mots d'exclusion par règle dans le YAML (`rattachement: {mots_cles, exclure}`), seuils dans
`commun.yaml`. Statuts : proposé → validé / rejeté ; l'utilisateur peut choisir un autre article. Les articles
validés remplacent l'article par défaut dans le métré, l'Excel et le repérage. Quantité du DPGF client affichée à
côté de la quantité métrée.

## 3. Assistant (EF-40 à EF-44) – `assistant/`
- `outils.py` : lire_metre, modifier_parametre, poser_question, proposer_rattachement, relancer_calcul.
  Schémas stricts ; chaque exécution écrite au journal (acteur « assistant »). L'assistant ne valide jamais un
  rattachement.
- `llm.py` : adaptateurs Anthropic (Messages API, tool use, modèle et effort dans `.env`, cache de prompt,
  repli serveur en cas de refus), Ollama (API locale /api/chat avec outils), et « désactivé ».
  Garde stricte : aucun appel si `LLM_ENABLED=false`.
- `service.py` : boucle d'outils locale ; seuls des extraits (résumé du projet, résultats d'outils) partent au
  LLM, jamais un fichier. Cache des réponses par empreinte ; table `appel_llm` (fournisseur, modèle, jetons,
  cache, durée). Historique de conversation par projet (table `message_assistant`).
- Mode hors ligne : boutons d'actions (résumé, relancer le calcul, proposer les rattachements) sans LLM.

## API
`POST /api/projets/{id}/dpgf` (import via l'upload existant, type dpgf) · `GET /api/projets/{id}/dpgf/articles` ·
`POST /api/projets/{id}/rattachements/proposer` · `GET /api/projets/{id}/rattachements` ·
`POST /api/rattachements/{regle}/valider|rejeter|choisir` · `GET/POST /api/projets/{id}/assistant/messages` ·
`GET /api/projets/{id}/assistant/appels`.

## Interface
Panneau assistant : conversation, état du LLM, actions rapides. Onglet « DPGF » : articles importés, tableau des
rattachements par ouvrage (article proposé, score, justification, quantité client / métrée), Valider / Changer /
Rejeter, « Tout valider au-dessus de … ».

## Banc et recette
`benchmark/banc_rattachement.py` : DPGF de référence + rattachements attendus (`benchmark/reference_dpgf.xlsx`) ;
taux de propositions justes. Faute de DPGF réel fourni : 3 DPGF de synthèse aux rédactions et mises en forme
différentes. Tests : lecteur DPGF, rattachement, outils + journal, boucle avec un faux LLM, garde LLM_ENABLED.
