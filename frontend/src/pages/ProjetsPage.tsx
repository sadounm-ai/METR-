import { FormEvent, useEffect, useState } from "react";
import { api, Projet } from "../api/client";
import { dateFr } from "../format";

const PHASES = ["ESQ", "APS", "APD", "PRO", "DCE", "ACT", "EXE", "DOE"];

export default function ProjetsPage({ onOuvrir }: { onOuvrir: (id: number) => void }) {
  const [projets, setProjets] = useState<Projet[]>([]);
  const [archives, setArchives] = useState(false);
  const [lotsDispo, setLotsDispo] = useState<Record<string, string>>({});
  const [form, setForm] = useState({ nom: "", adresse: "", phase: "DCE", lots: ["peinture"] });
  const [erreur, setErreur] = useState("");

  const charger = () => api.projets(archives).then(setProjets).catch((e) => setErreur(e.message));
  useEffect(() => { charger(); }, [archives]); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => {
    api.regles().then((r) => setLotsDispo(Object.fromEntries(Object.entries(r.lots).map(([k, v]) => [k, v.lot]))));
  }, []);

  const creer = async (e: FormEvent) => {
    e.preventDefault();
    setErreur("");
    try {
      const p = await api.creerProjet(form);
      onOuvrir(p.id);
    } catch (err) { setErreur((err as Error).message); }
  };
  const action = async (fn: () => Promise<unknown>) => {
    try { await fn(); await charger(); } catch (err) { setErreur((err as Error).message); }
  };

  return (
    <main className="page-projets">
      <section className="carte">
        <h2>Nouveau projet</h2>
        <form onSubmit={creer} className="formulaire">
          <label>Nom<input required value={form.nom} onChange={(e) => setForm({ ...form, nom: e.target.value })} placeholder="Résidence…" /></label>
          <label>Adresse<input value={form.adresse} onChange={(e) => setForm({ ...form, adresse: e.target.value })} /></label>
          <label>Phase
            <select value={form.phase} onChange={(e) => setForm({ ...form, phase: e.target.value })}>
              {PHASES.map((p) => <option key={p}>{p}</option>)}
            </select>
          </label>
          <fieldset>
            <legend>Lots</legend>
            {Object.entries(lotsDispo).map(([cle, libelle]) => (
              <label key={cle} className="case">
                <input type="checkbox" checked={form.lots.includes(cle)}
                  onChange={(e) => setForm({ ...form, lots: e.target.checked ? [...form.lots, cle] : form.lots.filter((l) => l !== cle) })} />
                {libelle}
              </label>
            ))}
          </fieldset>
          <button className="primaire" type="submit">Créer le projet</button>
        </form>
        {erreur && <p className="erreur">{erreur}</p>}
      </section>

      <section className="carte liste-projets">
        <div className="barre">
          <h2>{archives ? "Projets archivés" : "Projets"}</h2>
          <label className="case"><input type="checkbox" checked={archives} onChange={(e) => setArchives(e.target.checked)} /> Afficher les archives</label>
        </div>
        {projets.length === 0 && <p className="vide">Aucun projet.</p>}
        <table className="tableau">
          <thead><tr><th>Nom</th><th>Adresse</th><th>Phase</th><th>Lots</th><th>Créé le</th><th /></tr></thead>
          <tbody>
            {projets.map((p) => (
              <tr key={p.id}>
                <td><button className="lien" onClick={() => onOuvrir(p.id)}>{p.nom}</button></td>
                <td>{p.adresse}</td><td>{p.phase}</td>
                <td>{p.lots.map((l) => lotsDispo[l] ?? l).join(", ")}</td>
                <td>{dateFr(p.date_creation)}</td>
                <td className="actions">
                  <button onClick={() => onOuvrir(p.id)}>Ouvrir</button>
                  <button onClick={() => action(() => api.dupliquer(p.id))}>Dupliquer</button>
                  <button onClick={() => action(() => api.archiver(p.id, !p.archive))}>{p.archive ? "Désarchiver" : "Archiver"}</button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </section>
    </main>
  );
}
