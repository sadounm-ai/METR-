import { FormEvent, useEffect, useRef, useState } from "react";
import { api, JournalEntree, MessageAssistant, Question } from "../../api/client";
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

const LIBELLES_OUTILS: Record<string, string> = {
  lire_metre: "a lu le métré", modifier_parametre: "a modifié une donnée", poser_question: "a posé une question",
  proposer_rattachement: "a proposé un rattachement", relancer_calcul: "a relancé le calcul",
};

function Conversation({ projetId, actif, onModifie }: { projetId: number; actif: boolean; onModifie: () => void }) {
  const [messages, setMessages] = useState<MessageAssistant[]>([]);
  const [texte, setTexte] = useState("");
  const [occupe, setOccupe] = useState(false);
  const [erreur, setErreur] = useState("");
  const [conso, setConso] = useState<{ appels: number; jetons_entree: number; jetons_sortie: number } | null>(null);
  const fin = useRef<HTMLDivElement>(null);
  useEffect(() => { api.messagesAssistant(projetId).then(setMessages); api.consommation(projetId).then(setConso); }, [projetId]);
  useEffect(() => { fin.current?.scrollIntoView({ block: "end" }); }, [messages, occupe]);

  const envoyer = async (e: FormEvent) => {
    e.preventDefault();
    if (!texte.trim()) return;
    setOccupe(true); setErreur("");
    const demande = texte;
    setTexte("");
    try {
      const nouveaux = await api.envoyerAssistant(projetId, demande);
      setMessages((m) => [...m, ...nouveaux]);
      api.consommation(projetId).then(setConso);
      onModifie();
    } catch (err) { setErreur((err as Error).message); setTexte(demande); }
    setOccupe(false);
  };
  const action = async (a: "resume" | "relancer" | "rattacher") => {
    setOccupe(true); setErreur("");
    try {
      const r = await api.actionAssistant(projetId, a);
      setMessages((m) => [...m, { id: -Date.now(), date: new Date().toISOString(), role: "assistant", contenu: r.texte, details: {} }]);
      onModifie();
    } catch (err) { setErreur((err as Error).message); }
    setOccupe(false);
  };

  return (
    <div className="conversation">
      <div className="actions-rapides">
        <button disabled={occupe} onClick={() => action("resume")}>Résumé du métré</button>
        <button disabled={occupe} onClick={() => action("relancer")}>Relancer le calcul</button>
        <button disabled={occupe} onClick={() => action("rattacher")}>Proposer les rattachements DPGF</button>
      </div>
      <div className="fil">
        {messages.length === 0 && <p className="vide">{actif ? "Posez une question sur le métré, par exemple : « Quelles pièces ont une HSP supposée ? »" : "Les actions rapides fonctionnent sans IA."}</p>}
        {messages.map((m) => m.role === "outil" ? (
          <details key={m.id} className={`msg outil ${m.details.erreur ? "erreur" : ""}`}>
            <summary>🔧 L'assistant {LIBELLES_OUTILS[m.contenu] ?? m.contenu}{m.details.erreur ? " (refusé)" : ""}</summary>
            <pre>{JSON.stringify(m.details.entree, null, 1)}</pre>
            <pre>{JSON.stringify(m.details.resultat, null, 1).slice(0, 1500)}</pre>
          </details>
        ) : (
          <div key={m.id} className={`msg ${m.role}`}>{m.contenu}</div>
        ))}
        {occupe && <div className="msg assistant attente">…</div>}
        <div ref={fin} />
      </div>
      {actif ? (
        <form onSubmit={envoyer} className="saisie">
          <textarea value={texte} onChange={(e) => setTexte(e.target.value)} rows={2} placeholder="Votre demande…" disabled={occupe}
            onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); envoyer(e); } }} />
          <button className="primaire" disabled={occupe || !texte.trim()}>Envoyer</button>
        </form>
      ) : null}
      {erreur && <p className="erreur">{erreur}</p>}
      {actif && conso && conso.appels > 0 && <p className="meta">{conso.appels} appel(s) au modèle · {conso.jetons_entree.toLocaleString("fr-FR")} jetons envoyés · {conso.jetons_sortie.toLocaleString("fr-FR")} reçus</p>}
    </div>
  );
}

export default function AssistantPanel({ projetId, questions, onModifie }: Props) {
  const [onglet, setOnglet] = useState<"assistant" | "questions" | "journal">("questions");
  const [llm, setLlm] = useState<{ llm_enabled: boolean; llm_model: string | null; llm_provider: string | null } | null>(null);
  const [journal, setJournal] = useState<JournalEntree[]>([]);
  useEffect(() => { api.config().then(setLlm); }, []);
  useEffect(() => { if (onglet === "journal") api.journal(projetId).then(setJournal); }, [onglet, projetId, questions]);
  const ouvertes = questions.filter((q) => q.statut === "ouverte");
  const repondues = questions.filter((q) => q.statut !== "ouverte");

  return (
    <aside className="colonne-assistant">
      <div className="onglets">
        <button className={onglet === "assistant" ? "actif" : ""} onClick={() => setOnglet("assistant")}>Assistant</button>
        <button className={onglet === "questions" ? "actif" : ""} onClick={() => setOnglet("questions")}>
          Questions {ouvertes.length > 0 && <span className="compteur">{ouvertes.length}</span>}
        </button>
        <button className={onglet === "journal" ? "actif" : ""} onClick={() => setOnglet("journal")}>Journal</button>
      </div>
      <p className="etat-llm">
        {llm?.llm_enabled ? `Assistant IA : ${llm.llm_provider === "ollama" ? "modèle local" : "Claude"} ${llm.llm_model ?? ""} – seuls des extraits du métré sont envoyés.`
          : "Assistant IA désactivé (LLM_ENABLED=false) : rien n'est envoyé ; règles par défaut et actions rapides."}
      </p>
      {onglet === "assistant" && <Conversation projetId={projetId} actif={!!llm?.llm_enabled} onModifie={onModifie} />}
      {onglet === "questions" && <>
        {ouvertes.length === 0 && <p className="vide">Aucune donnée manquante.</p>}
        {ouvertes.map((q) => <CarteQuestion key={q.id} q={q} onModifie={onModifie} />)}
        {repondues.length > 0 && (
          <details>
            <summary>{repondues.length} question(s) traitée(s)</summary>
            {repondues.map((q) => <p key={q.id} className="repondue">{q.question} → <strong>{q.valeur_retenue ?? q.statut}</strong></p>)}
          </details>
        )}
      </>}
      {onglet === "journal" && (
        <ol className="journal">
          {journal.map((j) => (
            <li key={j.id}><span className="date">{dateFr(j.date)}</span> <span className={`acteur ${j.acteur}`}>{j.acteur}</span> {j.action}</li>
          ))}
        </ol>
      )}
    </aside>
  );
}
