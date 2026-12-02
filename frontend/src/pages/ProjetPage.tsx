import { lazy, Suspense, useCallback, useEffect, useMemo, useState } from "react";
import { api, BilanCalcul, Fichier, Ligne, Page, Projet, Question } from "../api/client";
import PlanViewer from "../components/PlanViewer/PlanViewer";
import MetreTable from "../components/MetreTable/MetreTable";
import AssistantPanel from "../components/AssistantPanel/AssistantPanel";
import Rattachement from "../components/Rattachement/Rattachement";
import Chiffrage from "../components/Chiffrage/Chiffrage";
// three.js chargé seulement à l'ouverture de la vue 3D
const Visionneuse3D = lazy(() => import("../components/Visionneuse3D/Visionneuse3D"));

const TYPES_IMPORT = [["", "Type : automatique"], ["prix", "Bibliothèque de prix"], ["dpgf", "DPGF"], ["cctp", "CCTP (PDF)"]];
const NIVEAUX = ["", "Sous-sol", "RDC", "R+1", "R+2", "R+3", "R+4", "Combles", "Toiture"];
const AFFICHABLES = new Set(["pdf", "cctp", "ifc", "image", "dxf", "dwg"]);

export interface PageSelection { page: Page; fichier: Fichier }

export default function ProjetPage({ projetId, onRetour }: { projetId: number; onRetour: () => void }) {
  const [projet, setProjet] = useState<Projet | null>(null);
  const [fichiers, setFichiers] = useState<Fichier[]>([]);
  const [selection, setSelection] = useState<PageSelection | null>(null);
  const [lignes, setLignes] = useState<Ligne[]>([]);
  const [questions, setQuestions] = useState<Question[]>([]);
  const [pieceActive, setPieceActive] = useState<number | null>(null);
  const [niveauImport, setNiveauImport] = useState("RDC");
  const [messages, setMessages] = useState<string[]>([]);
  const [bilan, setBilan] = useState<BilanCalcul | null>(null);
  const [occupe, setOccupe] = useState(false);
  const [version, setVersion] = useState(0); // force le rechargement des géométries
  const [vueBas, setVueBas] = useState<"metre" | "dpgf" | "chiffrage">("metre");
  const [vuePlan, setVuePlan] = useState<"plan" | "3d">("plan");
  const [typeImport, setTypeImport] = useState("");

  const charger = useCallback(async () => {
    const [p, f, l, q] = await Promise.all([api.projet(projetId), api.fichiers(projetId), api.lignes(projetId), api.questions(projetId)]);
    setProjet(p); setFichiers(f); setLignes(l); setQuestions(q);
    setSelection((sel) => {
      if (sel) return sel;
      const premier = f.find((x) => AFFICHABLES.has(x.type) && x.pages.length);
      return premier ? { fichier: premier, page: premier.pages[0] } : null;
    });
  }, [projetId]);
  useEffect(() => { charger().catch((e) => setMessages([e.message])); }, [charger]);

  const importer = async (liste: FileList | null) => {
    if (!liste?.length) return;
    setOccupe(true); setMessages([]);
    try {
      const r = await api.importer(projetId, liste, niveauImport, typeImport);
      setMessages([
        ...r.importes.map((f) => `✔ ${f.nom} : ${f.statut}${f.message ? ` – ${f.message}` : ""}`),
        ...r.refuses.map((x) => `✖ ${x.nom} : ${x.message}`),
      ]);
      const premier = r.importes.find((x) => AFFICHABLES.has(x.type) && x.pages.length);
      if (premier) setSelection({ fichier: premier, page: premier.pages[0] });
    } catch (e) { setMessages([(e as Error).message]); }
    await charger(); setOccupe(false);
  };

  const calculer = async () => {
    setOccupe(true);
    try { setBilan(await api.calculer(projetId)); } catch (e) { setMessages([(e as Error).message]); }
    await charger(); setVersion((v) => v + 1); setOccupe(false);
  };

  const apresModification = async () => { await charger(); setVersion((v) => v + 1); };

  const parNiveau = useMemo(() => {
    const groupes = new Map<string, Fichier[]>();
    fichiers.forEach((f) => groupes.set(f.niveau || "Non classé", [...(groupes.get(f.niveau || "Non classé") ?? []), f]));
    return [...groupes.entries()];
  }, [fichiers]);

  if (!projet) return <main className="chargement">Chargement…</main>;

  return (
    <main className="page-projet">
      <aside className="colonne-fichiers">
        <button className="lien" onClick={onRetour}>← Projets</button>
        <h2 title={projet.adresse}>{projet.nom}</h2>
        <p className="meta">{projet.phase} · {projet.adresse}</p>
        <div className="import">
          <label>Niveau des fichiers importés
            <select value={niveauImport} onChange={(e) => setNiveauImport(e.target.value)}>
              {NIVEAUX.map((n) => <option key={n} value={n}>{n || "Non classé"}</option>)}
            </select>
          </label>
          <label>Type de fichier
            <select value={typeImport} onChange={(e) => setTypeImport(e.target.value)}>
              {TYPES_IMPORT.map(([v, t]) => <option key={v} value={v}>{t}</option>)}
            </select>
          </label>
          <label className={`depot ${occupe ? "occupe" : ""}`}>
            <input type="file" multiple disabled={occupe} onChange={(e) => { importer(e.target.files); e.target.value = ""; }}
              accept=".pdf,.ifc,.dxf,.dwg,.png,.jpg,.jpeg,.xlsx,.xls,.csv" />
            {occupe ? "Traitement…" : "Importer des fichiers (PDF, IFC, DWG/DXF, images, DPGF, prix)"}
          </label>
          {messages.map((m, i) => <p key={i} className={m.startsWith("✖") ? "erreur" : "info"}>{m}</p>)}
        </div>
        {parNiveau.map(([niveau, liste]) => (
          <div key={niveau} className="groupe-niveau">
            <h3>{niveau}</h3>
            {liste.map((f) => (
              <div key={f.id} className="fichier">
                <div className="fichier-titre">
                  <span className={`badge type-${f.type}`}>{f.type.toUpperCase()}</span>
                  <span className="nom" title={f.message || f.statut}>{f.nom}</span>
                </div>
                <div className="fichier-statut">
                  {f.statut}
                  <select value={f.niveau} onChange={async (e) => { await api.classer(f.id, e.target.value); charger(); }} title="Classer par niveau">
                    {NIVEAUX.map((n) => <option key={n} value={n}>{n || "Non classé"}</option>)}
                  </select>
                </div>
                <div className="vignettes">
                  {AFFICHABLES.has(f.type) && f.pages.map((p) => (
                    <button key={p.id} className={`vignette ${selection?.page.id === p.id ? "active" : ""}`}
                      onClick={() => setSelection({ fichier: f, page: p })} title={p.libelle}>
                      {f.type === "ifc" ? <span className="vignette-ifc">{p.libelle}</span>
                        : <img src={api.imagePage(p.id, 0.12)} alt={p.libelle} loading="lazy" />}
                    </button>
                  ))}
                </div>
              </div>
            ))}
          </div>
        ))}
      </aside>

      <section className="zone-plan">
        <div className="barre-outils">
          <span>{selection ? `${selection.fichier.nom} – ${selection.page.libelle}` : "Aucun plan sélectionné"}</span>
          <span className="ecart" />
          <span className="onglets bascule-vue">
            <button className={vuePlan === "plan" ? "actif" : ""} onClick={() => setVuePlan("plan")}>Plan 2D</button>
            <button className={vuePlan === "3d" ? "actif" : ""} onClick={() => setVuePlan("3d")}>Vue 3D</button>
          </span>
          <button className="primaire" onClick={calculer} disabled={occupe}>Lancer le métré ({projet.lots.join(", ") || "tous lots"})</button>
          <span className="exports">
            <a className="bouton" href={api.export(projetId, "excel")} download title="Détail par pièce avec formules et récapitulatif DPGF">⬇ Excel</a>
            <a className="bouton" href={api.export(projetId, "reperage")} download title="Pièces colorées par article, légende, cartouche">⬇ Repérage PDF</a>
            <a className="bouton" href={api.export(projetId, "csv")} download>CSV</a>
            <a className="bouton" href={api.export(projetId, "json")} download>JSON</a>
          </span>
        </div>
        {bilan && (
          <p className="bilan">
            {bilan.pieces} pièce(s), {bilan.lignes_calculees} ligne(s) calculée(s), {bilan.lignes_forcees_conservees} quantité(s) forcée(s) conservée(s)
            {bilan.non_calculees.length > 0 && <> · <span className="erreur">{bilan.non_calculees.length} non calculée(s) : {bilan.non_calculees.join(" ; ")}</span></>}
          </p>
        )}
        {vuePlan === "plan"
          ? <PlanViewer projetId={projetId} selection={selection} version={version} pieceActive={pieceActive} onPiece={setPieceActive} onModifie={charger} />
          : <Suspense fallback={<p className="vide">Chargement de la vue 3D…</p>}><Visionneuse3D projetId={projetId} version={version} lignes={lignes} onPiece={setPieceActive} /></Suspense>}
        <div className="zone-bas">
          <div className="onglets onglets-bas">
            <button className={vueBas === "metre" ? "actif" : ""} onClick={() => setVueBas("metre")}>Métré</button>
            <button className={vueBas === "dpgf" ? "actif" : ""} onClick={() => setVueBas("dpgf")}>Rattachement DPGF</button>
            <button className={vueBas === "chiffrage" ? "actif" : ""} onClick={() => setVueBas("chiffrage")}>Chiffrage et comparaison</button>
          </div>
          {vueBas === "metre"
            ? <MetreTable projetId={projetId} lignes={lignes} pieceActive={pieceActive} onPiece={setPieceActive} onModifie={apresModification} />
            : vueBas === "dpgf" ? <Rattachement projetId={projetId} version={version} onModifie={apresModification} />
            : <Chiffrage projetId={projetId} version={version} />}
        </div>
      </section>

      <AssistantPanel projetId={projetId} questions={questions} onModifie={apresModification} />
    </main>
  );
}
