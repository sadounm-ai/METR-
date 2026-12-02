// Client de l'API locale MétréLocal (même origine, proxifiée par Vite en développement).

export interface Projet {
  id: number; nom: string; adresse: string; phase: string; lots: string[]; archive: boolean; date_creation: string;
}
export interface InfosPage {
  echelle_source?: string; echelle_confiance?: Confiance; echelle_message?: string; message?: string;
  largeur_pt?: number; hauteur_pt?: number; statistiques?: Record<string, number>;
  nature?: "vectoriel" | "scan" | "dxf"; calques?: string[]; calques_murs?: string[];
  source?: { dpi?: number; ocr?: boolean; mots_ocr?: number; unite?: string; textes?: string };
}
export interface Page {
  id: number; num_page: number; libelle: string; largeur: number | null; hauteur: number | null; statut_detection: string;
  echelle: number | null; infos: InfosPage | null;
}
export interface Calques {
  largeur: number; hauteur: number; traits_murs: number[]; traits_autres: number[]; courbes: number[][];
  poches: number[][]; textes: { texte: string; x0: number; y0: number; x1: number; y1: number }[];
}
export interface Fichier {
  id: number; projet_id: number; type: string; nom: string; niveau: string; hash: string; taille: number;
  statut: string; message: string; date_import: string; pages: Page[];
}
export interface Ligne {
  id: number; lot: string; ouvrage: string; unite: string; quantite: number; quantite_calculee: number | null;
  formule_detail: string; forcee: boolean; commentaire: string; confiance: Confiance; article_dpgf_defaut: string;
  article_dpgf: string;
  regle_code: string; piece_id: number | null; piece_nom: string; piece_numero: string; logement: string;
  niveau: string; ouverture_id: number | null; page_id: number | null; source: string; mur_id: number | null;
}
export type Confiance = "vert" | "orange" | "rouge";
export interface Question {
  id: number; objet: string; question: string; valeur_proposee: string | null; valeur_retenue: string | null;
  statut: string;
}
export interface PieceGeo {
  id: number; nom: string; numero: string; logement: string; type: string | null; hsp: number | null; source: string;
  confiance: Confiance; surface: number; perimetre: number; contour: [number, number][]; centre: [number, number];
  alertes: Record<string, string>; hsp_source: string; ouvertures: number[];
    revetement_sol: string; revetement_propose: boolean;
}
export interface Geometries {
  page: { id: number; libelle: string; type: string; echelle: number | null; matrice: number[] | null;
    statut: string; infos: InfosPage };
  revetements_sol: string[];
  pieces: PieceGeo[];
  murs: { id: number; type: string; epaisseur: number | null; longueur: number | null; source: string;
    contour: [number, number][] }[];
  ouvertures: { id: number; type: string; nom: string; largeur: number | null; hauteur: number | null;
    allege: number | null; confiance: Confiance; contour: [number, number][]; indice?: string; hauteur_source?: string; source: string }[];
}
export interface BilanCalcul {
  lots: string[]; pieces: number; lignes_calculees: number; lignes_forcees_conservees: number;
  lignes_forcees_orphelines: number; non_calculees: string[];
}
export interface ResultatImport { importes: Fichier[]; refuses: { nom: string; message: string }[] }
export interface ArticleDpgf {
  id: number; code: string; libelle: string; unite: string; quantite_client: number | null; pu: number | null;
  chapitre: string | null; lot: string | null; fichier?: string;
}
export interface RattachementOuvrage {
  regle_code: string; lot: string; ouvrage: string; unite: string; article_defaut: string; quantite_metree: number | null;
  statut: "proposé" | "validé" | "rejeté" | null; score: number | null; justification: string; acteur: string | null;
  article: ArticleDpgf | null; alternatives: ArticleDpgf[];
}
export interface MessageAssistant {
  id: number; date: string; role: "utilisateur" | "assistant" | "outil"; contenu: string;
  details: { entree?: Record<string, unknown>; resultat?: Record<string, unknown>; erreur?: boolean };
}
export interface JournalEntree { id: number; date: string; acteur: string; action: string; avant: string | null; apres: string | null }

async function appel<T>(url: string, init?: RequestInit): Promise<T> {
  const r = await fetch(url, init);
  if (!r.ok) {
    let message = `${r.status} ${r.statusText}`;
    try {
      const corps = await r.json();
      if (typeof corps.detail === "string") message = corps.detail;
      else if (corps.detail?.refuses) message = corps.detail.refuses.map((x: { nom: string; message: string }) => `${x.nom} : ${x.message}`).join("\n");
      else message = JSON.stringify(corps.detail ?? corps);
    } catch { /* corps non JSON */ }
    throw new Error(message);
  }
  return r.json() as Promise<T>;
}

const json = (methode: string, corps: unknown): RequestInit => ({
  method: methode, headers: { "Content-Type": "application/json" }, body: JSON.stringify(corps),
});

export interface LigneChiffrage {
  lot: string; chapitre: string; article: string; ouvrage: string; unite: string; quantite: number;
  pu: number | null; source_pu: "saisi" | "bibliothèque" | "DPGF" | "manquant"; detail_pu: string; montant: number | null; regles: string[];
}
export interface Chiffrage {
  lignes: LigneChiffrage[]; chapitres: { lot: string; chapitre: string; montant: number }[];
  lots: { lot: string; montant: number }[]; total_ht: number; pu_manquants: string[];
}
export interface LigneComparaison {
  article: string; ouvrage: string; unite: string; chapitre: string; quantite_dpgf: number | null;
  quantite_metre: number | null; ecart: number | null; ecart_pct: number | null; hors_seuil: boolean; statut: string;
}
export interface Comparaison { seuil_pct: number; lignes: LigneComparaison[]; hors_seuil: number }
export type Anneau = [number, number][];
export interface Maquette3d {
  niveaux: { page_id: number; libelle: string; altitude: number }[];
  pieces: { id: number; nom: string; numero: string; page_id: number; type: string | null; hsp: number; contour: Anneau; trous: Anneau[]; confiance: Confiance; lignes: number[] }[];
  murs: { id: number; nom: string; type: string; page_id: number; hauteur: number; contour: Anneau; lignes: number[] }[];
  ouvertures: { id: number; nom: string; type: string; page_id: number; allege: number; hauteur: number | null; contour: Anneau }[];
}

export const api = {
  chiffrage: (id: number) => appel<Chiffrage>(`/api/projets/${id}/chiffrage`),
  saisirPu: (id: number, article: string, ouvrage: string, pu: number | null) =>
    appel<{ ok: boolean }>(`/api/projets/${id}/chiffrage/prix`, json("PUT", { article, ouvrage, pu })),
  comparaison: (id: number) => appel<Comparaison>(`/api/projets/${id}/comparaison`),
  maquette3d: (id: number) => appel<Maquette3d>(`/api/projets/${id}/maquette3d`),
  config: () => appel<{ llm_enabled: boolean; llm_model: string | null; llm_provider: string | null }>("/api/config"),
  regles: () => appel<{ lots: Record<string, { lot: string; description: string;
    regles: { code: string; ouvrage: string; unite: string; portee: string }[] }> }>("/api/regles"),
  projets: (archives = false) => appel<Projet[]>(`/api/projets?archives=${archives}`),
  projet: (id: number) => appel<Projet>(`/api/projets/${id}`),
  creerProjet: (p: Pick<Projet, "nom" | "adresse" | "phase" | "lots">) => appel<Projet>("/api/projets", json("POST", p)),
  modifierProjet: (id: number, p: Partial<Projet>) => appel<Projet>(`/api/projets/${id}`, json("PATCH", p)),
  dupliquer: (id: number) => appel<Projet>(`/api/projets/${id}/dupliquer`, { method: "POST" }),
  archiver: (id: number, archive = true) => appel<Projet>(`/api/projets/${id}/archiver?archive=${archive}`, { method: "POST" }),
  fichiers: (id: number) => appel<Fichier[]>(`/api/projets/${id}/fichiers`),
  importer: (id: number, fichiers: FileList | File[], niveau: string, type = "") => {
    const fd = new FormData();
    Array.from(fichiers).forEach((f) => fd.append("fichiers", f));
    fd.append("niveau", niveau);
    if (type) fd.append("type", type);
    return appel<ResultatImport>(`/api/projets/${id}/fichiers`, { method: "POST", body: fd });
  },
  classer: (fichierId: number, niveau: string) => appel<Fichier>(`/api/fichiers/${fichierId}`, json("PATCH", { niveau })),
  imagePage: (pageId: number, zoom: number) => `/api/pages/${pageId}/image?zoom=${zoom}`,
  geometries: (pageId: number) => appel<Geometries>(`/api/pages/${pageId}/geometries`),
  calques: (pageId: number) => appel<Calques>(`/api/pages/${pageId}/calques`),
  calerEchelle: (pageId: number, corps: { echelle?: number; p1?: [number, number]; p2?: [number, number]; distance_m?: number }) =>
    appel<{ echelle: number; statut: string; pieces?: number }>(`/api/pages/${pageId}/echelle`, json("POST", corps)),
  vision: (pageId: number) => appel<{ pieces_lues: number; echelle_lue: string | null; statut: string; pieces?: number }>(`/api/pages/${pageId}/vision`, { method: "POST" }),
  calquesMurs: (pageId: number, calques: string[]) => appel<{ statut: string }>(`/api/pages/${pageId}/calques-murs`, json("POST", { calques })),
  detecter: (pageId: number) => appel<{ statut: string; pieces?: number }>(`/api/pages/${pageId}/detecter`, { method: "POST" }),
  calculer: (id: number) => appel<BilanCalcul>(`/api/projets/${id}/metre/calculer`, { method: "POST" }),
  lignes: (id: number) => appel<Ligne[]>(`/api/projets/${id}/metre`),
  forcer: (ligneId: number, quantite: number | null, commentaire: string) =>
    appel<Ligne>(`/api/lignes/${ligneId}`, json("PATCH", { quantite, commentaire })),
  questions: (id: number) => appel<Question[]>(`/api/projets/${id}/questions`),
  repondre: (questionId: number, valeur: string) =>
    appel<Question>(`/api/questions/${questionId}/repondre`, json("POST", { valeur, relancer_calcul: true })),
  journal: (id: number) => appel<JournalEntree[]>(`/api/projets/${id}/journal`),
  // Édition du plan (lot 3) — coordonnées en mètres
  creerPiece: (pageId: number, d: { contour: [number, number][]; nom: string; type?: string; hsp?: number }) =>
    appel<{ id: number }>(`/api/pages/${pageId}/pieces`, json("POST", d)),
  modifierPiece: (id: number, d: Partial<{ contour: [number, number][]; nom: string; numero: string; type: string; hsp: number; revetement_sol: string }>) =>
    appel<{ id: number }>(`/api/pieces/${id}`, json("PATCH", d)),
  supprimerPiece: (id: number) => appel<unknown>(`/api/pieces/${id}`, { method: "DELETE" }),
  creerOuverture: (pageId: number, d: { type: string; position: [number, number]; largeur: number; hauteur: number; allege?: number }) =>
    appel<{ id: number; nom: string }>(`/api/pages/${pageId}/ouvertures`, json("POST", d)),
  modifierOuverture: (id: number, d: Partial<{ type: string; largeur: number; hauteur: number; allege: number }>) =>
    appel<unknown>(`/api/ouvertures/${id}`, json("PATCH", d)),
  supprimerOuverture: (id: number) => appel<unknown>(`/api/ouvertures/${id}`, { method: "DELETE" }),
  creerMur: (pageId: number, d: { axe: [number, number][]; epaisseur: number; type: string }) =>
    appel<{ id: number }>(`/api/pages/${pageId}/murs`, json("POST", d)),
  supprimerMur: (id: number) => appel<unknown>(`/api/murs/${id}`, { method: "DELETE" }),
  annuler: (projetId: number) => appel<{ libelle: string }>(`/api/projets/${projetId}/annuler`, { method: "POST" }),
  retablir: (projetId: number) => appel<{ libelle: string }>(`/api/projets/${projetId}/retablir`, { method: "POST" }),
  historique: (projetId: number) => appel<{ annulables: string[]; retablissables: string[] }>(`/api/projets/${projetId}/historique`),
  ligneManuelle: (projetId: number, d: { regle_code: string; quantite: number; commentaire: string }) =>
    appel<{ id: number }>(`/api/projets/${projetId}/lignes`, json("POST", d)),
  supprimerLigne: (id: number) => appel<unknown>(`/api/lignes/${id}`, { method: "DELETE" }),
  export: (projetId: number, format: "excel" | "reperage" | "csv" | "json") => `/api/projets/${projetId}/export/${format}`,
  // DPGF et rattachement (lot 4)
  articlesDpgf: (id: number) => appel<ArticleDpgf[]>(`/api/projets/${id}/dpgf/articles`),
  rattachements: (id: number) => appel<RattachementOuvrage[]>(`/api/projets/${id}/rattachements`),
  proposerRattachements: (id: number) => appel<unknown>(`/api/projets/${id}/rattachements/proposer`, { method: "POST" }),
  validerRattachement: (id: number, regle: string, article_id?: number) =>
    appel<unknown>(`/api/projets/${id}/rattachements/${regle}/valider`, json("POST", { article_id: article_id ?? null })),
  rejeterRattachement: (id: number, regle: string) => appel<unknown>(`/api/projets/${id}/rattachements/${regle}/rejeter`, { method: "POST" }),
  validerTout: (id: number, score_min: number) => appel<{ valides: string[] }>(`/api/projets/${id}/rattachements/valider-tout`, json("POST", { score_min })),
  // Assistant (lot 4)
  messagesAssistant: (id: number) => appel<MessageAssistant[]>(`/api/projets/${id}/assistant/messages`),
  envoyerAssistant: (id: number, texte: string) => appel<MessageAssistant[]>(`/api/projets/${id}/assistant/messages`, json("POST", { texte })),
  actionAssistant: (id: number, action: "resume" | "relancer" | "rattacher") => appel<{ texte: string }>(`/api/projets/${id}/assistant/action`, json("POST", { action })),
  consommation: (id: number) => appel<{ appels: number; jetons_entree: number; jetons_sortie: number; jetons_cache_lus: number; reponses_depuis_cache: number }>(`/api/projets/${id}/assistant/appels`),
};
