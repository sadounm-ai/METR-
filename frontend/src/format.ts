// Affichage français : virgule décimale, unités du métré.
const UNITES: Record<string, string> = { m: "m", m2: "m²", m3: "m³", ml: "ml", U: "U", u: "U" };

export const unite = (u: string) => UNITES[u] ?? u;

export function nombre(v: number | null | undefined, decimales = 2): string {
  if (v === null || v === undefined || Number.isNaN(v)) return "—";
  return v.toLocaleString("fr-FR", { minimumFractionDigits: decimales, maximumFractionDigits: decimales });
}

export const quantite = (v: number | null | undefined, u: string, d = 2) => `${nombre(v, d)} ${unite(u)}`;

/** Saisie utilisateur : accepte « 12,5 » comme « 12.5 ». */
export function lireNombre(texte: string): number | null {
  const v = Number(texte.replace(/\s/g, "").replace(",", "."));
  return texte.trim() !== "" && Number.isFinite(v) ? v : null;
}

export const dateFr = (iso: string) => new Date(iso).toLocaleString("fr-FR", { dateStyle: "short", timeStyle: "short" });

export const LIBELLE_CONFIANCE = { vert: "fiable", orange: "à vérifier", rouge: "donnée manquante ou supposée" } as const;
