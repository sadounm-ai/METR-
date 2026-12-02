import { useCallback, useEffect, useState } from "react";
import { api, ArticleDpgf, RattachementOuvrage } from "../../api/client";
import { nombre, unite } from "../../format";

/** Rattachement des ouvrages métrés aux articles du DPGF importé : proposé par le logiciel, validé par l'utilisateur. */
export default function Rattachement({ projetId, version, onModifie }: { projetId: number; version: number; onModifie: () => void }) {
  const [lignes, setLignes] = useState<RattachementOuvrage[]>([]);
  const [articles, setArticles] = useState<ArticleDpgf[]>([]);
  const [message, setMessage] = useState("");
  const [occupe, setOccupe] = useState(false);
  const [seuil, setSeuil] = useState<number | null>(null); // % : rules/commun.yaml (comparaison.seuil_ecart_pct)

  const charger = useCallback(async () => {
    const [r, a, c] = await Promise.all([api.rattachements(projetId), api.articlesDpgf(projetId), api.comparaison(projetId)]);
    setLignes(r); setArticles(a); setSeuil(c.seuil_pct);
  }, [projetId]);
  useEffect(() => { charger(); }, [charger, version]);

  const faire = async (fn: () => Promise<unknown>, texte: string) => {
    setOccupe(true);
    try { await fn(); setMessage(texte); await charger(); onModifie(); } catch (e) { setMessage((e as Error).message); }
    setOccupe(false);
  };

  if (!articles.length) return <p className="vide">Aucun DPGF importé : importez le DPGF du dossier (Excel ou CSV) dans la colonne de gauche pour rapprocher les quantités de ses articles.</p>;

  const aValider = lignes.filter((l) => l.statut === "proposé" && l.article).length;
  return (
    <div className="rattachement">
      <div className="barre-metre">
        <strong>{articles.length} articles DPGF</strong> · {lignes.filter((l) => l.statut === "validé").length}/{lignes.length} ouvrages validés
        <button disabled={occupe} onClick={() => faire(() => api.proposerRattachements(projetId), "Propositions mises à jour (vos décisions sont conservées).")}>↻ Proposer</button>
        <button disabled={occupe || !aValider} onClick={() => faire(() => api.validerTout(projetId, 0.8), "Propositions de score ≥ 0,80 validées.")}>✔ Valider les propositions ≥ 0,80</button>
        {message && <span className="info">{message}</span>}
      </div>
      <table className="tableau">
        <thead><tr><th>Ouvrage métré</th><th className="num">Qté métrée</th><th>Article du DPGF</th><th className="num">Qté DPGF</th><th className="num">Écart</th><th>Statut</th><th /></tr></thead>
        <tbody>
          {lignes.map((l) => {
            const choix = [l.article, ...l.alternatives].filter((a): a is ArticleDpgf => !!a);
            const autres = articles.filter((a) => !choix.some((c) => c.id === a.id));
            const ecart = l.article?.quantite_client && l.quantite_metree ? l.quantite_metree / l.article.quantite_client - 1 : null;
            return (
              <tr key={l.regle_code} className={`statut-${l.statut ?? "aucun"}`}>
                <td><div>{l.ouvrage}</div><small className="meta">{l.lot} · défaut {l.article_defaut}</small></td>
                <td className="num">{nombre(l.quantite_metree)} {unite(l.unite)}</td>
                <td>
                  <select value={l.article?.id ?? ""} disabled={occupe}
                    onChange={(e) => e.target.value && faire(() => api.validerRattachement(projetId, l.regle_code, Number(e.target.value)), "Article choisi et validé.")}>
                    {!l.article && <option value="">— aucun article proposé —</option>}
                    {choix.length > 0 && <optgroup label="Proposés">{choix.map((a) => <option key={a.id} value={a.id}>{a.code} · {a.libelle.slice(0, 90)} ({unite(a.unite)})</option>)}</optgroup>}
                    <optgroup label="Autres articles">{autres.map((a) => <option key={a.id} value={a.id}>{a.code} · {a.libelle.slice(0, 90)} ({unite(a.unite)})</option>)}</optgroup>
                  </select>
                  <small className="meta" title={l.justification}>{l.score !== null && l.article ? `score ${nombre(l.score)} · ` : ""}{l.justification}{l.acteur === "assistant" ? " (assistant)" : ""}</small>
                </td>
                <td className="num">{nombre(l.article?.quantite_client)}</td>
                <td className={`num ${ecart !== null && seuil !== null && Math.abs(ecart) * 100 > seuil ? "erreur" : ""}`}>{ecart === null ? "—" : `${ecart > 0 ? "+" : ""}${nombre(ecart * 100, 1)} %`}</td>
                <td>{l.statut ?? "—"}</td>
                <td className="actions">
                  <button disabled={occupe || !l.article || l.statut === "validé"} onClick={() => faire(() => api.validerRattachement(projetId, l.regle_code), "Rattachement validé.")}>Valider</button>
                  <button disabled={occupe || l.statut === "rejeté"} onClick={() => faire(() => api.rejeterRattachement(projetId, l.regle_code), "Rattachement rejeté.")}>Rejeter</button>
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}
