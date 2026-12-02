import { Fragment, useCallback, useEffect, useState } from "react";
import { api, Chiffrage as TChiffrage, Comparaison } from "../../api/client";
import { lireNombre, nombre, unite } from "../../format";

const SOURCES: Record<string, string> = {
  saisi: "saisi", "bibliothèque": "bibliothèque", DPGF: "DPGF", manquant: "à saisir",
};

/** Chiffrage (PU × quantité, sous-totaux par chapitre) et comparaison avec les quantités du DPGF du client. */
export default function Chiffrage({ projetId, version }: { projetId: number; version: number }) {
  const [c, setC] = useState<TChiffrage | null>(null);
  const [cmp, setCmp] = useState<Comparaison | null>(null);
  const [vue, setVue] = useState<"chiffrage" | "comparaison">("chiffrage");
  const [saisie, setSaisie] = useState<Record<string, string>>({});
  const [message, setMessage] = useState("");

  const charger = useCallback(async () => {
    const [a, b] = await Promise.all([api.chiffrage(projetId), api.comparaison(projetId)]);
    setC(a); setCmp(b); setSaisie({});
  }, [projetId]);
  useEffect(() => { charger().catch((e) => setMessage(e.message)); }, [charger, version]);

  const enregistrer = async (article: string, ouvrage: string, texte: string) => {
    const pu = texte.trim() === "" ? null : lireNombre(texte);
    if (texte.trim() !== "" && (pu === null || pu < 0)) return setMessage(`PU invalide : « ${texte} »`);
    try {
      await api.saisirPu(projetId, article, ouvrage, pu);
      setMessage(pu === null ? "PU saisi retiré : retour à la bibliothèque ou au DPGF." : "PU enregistré (journalisé).");
      await charger();
    } catch (e) { setMessage((e as Error).message); }
  };

  if (!c || !cmp) return <p className="vide">Chargement du chiffrage…</p>;
  if (!c.lignes.length) return <p className="vide">Lancez le métré pour chiffrer : les quantités sont multipliées par les PU de votre bibliothèque de prix (importez-la avec le type « Bibliothèque de prix »).</p>;

  const parLot = new Map<string, typeof c.lignes>();
  c.lignes.forEach((l) => parLot.set(l.lot, [...(parLot.get(l.lot) ?? []), l]));
  return (
    <div className="chiffrage">
      <div className="barre-metre">
        <button className={vue === "chiffrage" ? "actif" : ""} onClick={() => setVue("chiffrage")}>Chiffrage</button>
        <button className={vue === "comparaison" ? "actif" : ""} onClick={() => setVue("comparaison")}>
          Comparaison DPGF{cmp.hors_seuil ? ` (${cmp.hors_seuil} écart${cmp.hors_seuil > 1 ? "s" : ""})` : ""}</button>
        {vue === "chiffrage" && <strong>Total HT : {nombre(c.total_ht)} €</strong>}
        {vue === "chiffrage" && c.pu_manquants.length > 0 && <span className="erreur">{c.pu_manquants.length} PU à saisir</span>}
        {message && <span className="info">{message}</span>}
      </div>
      {vue === "chiffrage" ? (
        <table className="tableau">
          <thead><tr><th>Article</th><th>Désignation</th><th className="num">Quantité</th><th className="num">PU HT</th><th>Origine du PU</th><th className="num">Montant HT</th></tr></thead>
          <tbody>
            {[...parLot.entries()].map(([lot, lignes]) => (
              <Fragment key={lot}>
                <tr className="ligne-lot"><td colSpan={6}><strong>{lot}</strong></td></tr>
                {lignes.map((l) => {
                  const cle = `${l.article}|${l.ouvrage}`;
                  return (
                    <tr key={cle} className={l.pu === null ? "pu-manquant" : ""}>
                      <td>{l.article}</td>
                      <td>{l.ouvrage}{l.chapitre !== l.lot && <small className="meta"> · {l.chapitre}</small>}</td>
                      <td className="num">{nombre(l.quantite)} {unite(l.unite)}</td>
                      <td className="num">
                        <input className="saisie-pu" value={saisie[cle] ?? (l.pu === null ? "" : nombre(l.pu))} placeholder="à saisir"
                          onChange={(e) => setSaisie({ ...saisie, [cle]: e.target.value })}
                          onBlur={(e) => saisie[cle] !== undefined && enregistrer(l.article, l.ouvrage, e.target.value)}
                          onKeyDown={(e) => e.key === "Enter" && (e.target as HTMLInputElement).blur()} />
                      </td>
                      <td title={l.detail_pu}><span className={`source-pu source-${l.source_pu}`}>{SOURCES[l.source_pu]}</span>
                        {l.source_pu === "saisi" && <button className="lien" onClick={() => enregistrer(l.article, l.ouvrage, "")} title="Revenir au PU de la bibliothèque ou du DPGF">↺</button>}</td>
                      <td className="num">{l.montant === null ? "—" : `${nombre(l.montant)} €`}</td>
                    </tr>
                  );
                })}
                {c.chapitres.filter((x) => x.lot === lot && x.chapitre !== lot).map((x) => (
                  <tr key={x.chapitre} className="sous-total"><td /><td>Sous-total {x.chapitre}</td><td colSpan={3} /><td className="num">{nombre(x.montant)} €</td></tr>
                ))}
                <tr className="sous-total"><td /><td><strong>Sous-total {lot}</strong></td><td colSpan={3} />
                  <td className="num"><strong>{nombre(c.lots.find((x) => x.lot === lot)?.montant ?? 0)} €</strong></td></tr>
              </Fragment>
            ))}
          </tbody>
        </table>
      ) : (
        <>
          <p className="meta">Seuil de signalement : {nombre(cmp.seuil_pct, 1)} % (rules/commun.yaml). Seuls les rattachements validés sont comparés.</p>
          <table className="tableau">
            <thead><tr><th>Article DPGF</th><th>Désignation</th><th className="num">Qté DPGF</th><th className="num">Qté métrée</th><th className="num">Écart</th><th>Statut</th></tr></thead>
            <tbody>
              {cmp.lignes.map((l, i) => (
                <tr key={i} className={l.hors_seuil ? "hors-seuil" : ""}>
                  <td>{l.article || "—"}</td><td>{l.ouvrage}</td>
                  <td className="num">{nombre(l.quantite_dpgf)} {unite(l.unite)}</td>
                  <td className="num">{nombre(l.quantite_metre)}</td>
                  <td className={`num ${l.hors_seuil ? "erreur" : ""}`}>{l.ecart_pct === null ? "—" : `${l.ecart_pct > 0 ? "+" : ""}${nombre(l.ecart_pct, 1)} %`}</td>
                  <td>{l.statut}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </>
      )}
    </div>
  );
}
