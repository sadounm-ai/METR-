import { useEffect, useState } from "react";
import { api, JournalEntree, Question } from "../../api/client";
import { dateFr } from "../../format";

interface Props { projetId: number; questions: Question[]; onModifie: () => void }

function CarteQuestion({ q, onModifie }: { q: Question; onModifie: () => void }) {
  const [valeur, setValeur] = useState(q.valeur_proposee ?? "");
  const [erreur, setErreur] = useState("");
  const estType = q.objet.endsWith(":type");
  const envoyer = async (v: string) => {
    setErreur("");
    try { await api.repondre(q.id, v); onModifie(); } catch (e) { setErreur((e as Error).message); }
  };
  return (
    <div className="question">
      <p>{q.question}</p>
      {estType ? (
        <div className="choix">
          {["seche", "humide"].map((t) => (
            <button key={t} className={q.valeur_proposee === t ? "primaire" : ""} onClick={() => envoyer(t)}>
              {t === "seche" ? "Pièce sèche" : "Pièce humide"}
            </button>
          ))}
        </div>
      ) : (
        <div className="choix">
          <input value={valeur} onChange={(e) => setValeur(e.target.value)} aria-label="Réponse" />
          <button className="primaire" onClick={() => envoyer(valeur)}>{valeur === q.valeur_proposee ? "Accepter" : "Corriger"}</button>
        </div>
      )}
      {erreur && <p className="erreur">{erreur}</p>}
    </div>
  );
}

export default function AssistantPanel({ projetId, questions, onModifie }: Props) {
  const [onglet, setOnglet] = useState<"questions" | "journal">("questions");
  const [llm, setLlm] = useState<{ llm_enabled: boolean; llm_model: string | null } | null>(null);
  const [journal, setJournal] = useState<JournalEntree[]>([]);
  useEffect(() => { api.config().then(setLlm); }, []);
  useEffect(() => { if (onglet === "journal") api.journal(projetId).then(setJournal); }, [onglet, projetId, questions]);
  const ouvertes = questions.filter((q) => q.statut === "ouverte");
  const repondues = questions.filter((q) => q.statut !== "ouverte");

  return (
    <aside className="colonne-assistant">
      <div className="onglets">
        <button className={onglet === "questions" ? "actif" : ""} onClick={() => setOnglet("questions")}>
          Questions {ouvertes.length > 0 && <span className="compteur">{ouvertes.length}</span>}
        </button>
        <button className={onglet === "journal" ? "actif" : ""} onClick={() => setOnglet("journal")}>Journal</button>
      </div>
      <p className="etat-llm">
        {llm?.llm_enabled ? `Assistant IA : ${llm.llm_model}` : "Assistant IA désactivé (LLM_ENABLED=false) : règles par défaut, rien n'est envoyé."}
      </p>
      {onglet === "questions" ? (
        <>
          {ouvertes.length === 0 && <p className="vide">Aucune donnée manquante.</p>}
          {ouvertes.map((q) => <CarteQuestion key={q.id} q={q} onModifie={onModifie} />)}
          {repondues.length > 0 && (
            <details>
              <summary>{repondues.length} question(s) répondue(s)</summary>
              {repondues.map((q) => <p key={q.id} className="repondue">{q.question} → <strong>{q.valeur_retenue}</strong></p>)}
            </details>
          )}
        </>
      ) : (
        <ol className="journal">
          {journal.map((j) => (
            <li key={j.id}><span className="date">{dateFr(j.date)}</span> <span className={`acteur ${j.acteur}`}>{j.acteur}</span> {j.action}</li>
          ))}
        </ol>
      )}
    </aside>
  );
}
