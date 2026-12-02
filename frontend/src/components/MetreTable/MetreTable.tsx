import { Fragment, useEffect, useMemo, useRef, useState } from "react";
import { api, Ligne } from "../../api/client";
import { LIBELLE_CONFIANCE, lireNombre, nombre, unite } from "../../format";

interface Props {
  projetId: number;
  lignes: Ligne[];
  pieceActive: number | null;
  onPiece: (id: number | null) => void;
  onModifie: () => void;
}

function EditeurForcage({ ligne, onFin }: { ligne: Ligne; onFin: (modifie: boolean) => void }) {
  const [q, setQ] = useState(nombre(ligne.quantite));
  const [commentaire, setCommentaire] = useState(ligne.commentaire);
  const [erreur, setErreur] = useState("");
  const valider = async () => {
    const v = lireNombre(q);
    if (v === null) return setErreur("Quantité invalide");
    if (!commentaire.trim()) return setErreur("Commentaire obligatoire pour une quantité forcée");
    try { await api.forcer(ligne.id, v, commentaire); onFin(true); } catch (e) { setErreur((e as Error).message); }
  };
  const annulerForcage = async () => { await api.forcer(ligne.id, null, ""); onFin(true); };
  return (
    <div className="editeur" onClick={(e) => e.stopPropagation()}>
      <input autoFocus value={q} onChange={(e) => setQ(e.target.value)} aria-label="Quantité forcée" />
      <input value={commentaire} onChange={(e) => setCommentaire(e.target.value)} placeholder="Motif du forçage" aria-label="Commentaire" />
      <button className="primaire" onClick={valider}>Forcer</button>
      {ligne.forcee && <button onClick={annulerForcage}>Revenir au calcul</button>}
      <button onClick={() => onFin(false)}>Annuler</button>
      {erreur && <span className="erreur">{erreur}</span>}
    </div>
  );
}

function AjoutManuel({ projetId, onFin }: { projetId: number; onFin: (modifie: boolean) => void }) {
  const [regles, setRegles] = useState<{ code: string; libelle: string }[]>([]);
  const [d, setD] = useState({ regle: "", quantite: "", commentaire: "" });
  const [erreur, setErreur] = useState("");
  useEffect(() => {
    api.regles().then((r) => {
      const liste = Object.values(r.lots).flatMap((lot) => lot.regles.map((x) => ({ code: x.code, libelle: `${lot.lot} · ${x.ouvrage} (${unite(x.unite)})` })));
      setRegles(liste);
      setD((v) => ({ ...v, regle: liste[0]?.code ?? "" }));
    });
  }, []);
  const valider = async () => {
    const q = lireNombre(d.quantite);
    if (q === null || q < 0) return setErreur("Quantité invalide");
    if (!d.commentaire.trim()) return setErreur("Commentaire obligatoire : d'où vient cette quantité ?");
    try { await api.ligneManuelle(projetId, { regle_code: d.regle, quantite: q, commentaire: d.commentaire }); onFin(true); }
    catch (e) { setErreur((e as Error).message); }
  };
  return (
    <div className="editeur ajout-manuel">
      <select value={d.regle} onChange={(e) => setD({ ...d, regle: e.target.value })} aria-label="Ouvrage">
        {regles.map((r) => <option key={r.code} value={r.code}>{r.libelle}</option>)}
      </select>
      <input value={d.quantite} onChange={(e) => setD({ ...d, quantite: e.target.value })} placeholder="Quantité" aria-label="Quantité" />
      <input value={d.commentaire} onChange={(e) => setD({ ...d, commentaire: e.target.value })} placeholder="Origine de la quantité (obligatoire)" aria-label="Commentaire" />
      <button className="primaire" onClick={valider}>Ajouter</button>
      <button onClick={() => onFin(false)}>Annuler</button>
      {erreur && <span className="erreur">{erreur}</span>}
    </div>
  );
}

export default function MetreTable({ projetId, lignes, pieceActive, onPiece, onModifie }: Props) {
  const [edition, setEdition] = useState<number | null>(null);
  const [ajout, setAjout] = useState(false);
  const [detail, setDetail] = useState<number | null>(null);
  const corps = useRef<HTMLTableSectionElement>(null);

  const groupes = useMemo(() => {
    const m = new Map<string, Ligne[]>();
    lignes.forEach((l) => m.set(l.ouvrage, [...(m.get(l.ouvrage) ?? []), l]));
    return [...m.entries()];
  }, [lignes]);

  // Plan → tableau : faire défiler jusqu'à la première ligne de la pièce sélectionnée
  useEffect(() => {
    if (pieceActive === null) return;
    corps.current?.querySelector(`[data-piece="${pieceActive}"]`)?.scrollIntoView({ block: "nearest", behavior: "smooth" });
  }, [pieceActive]);

  const barre = (
    <div className="barre-metre">
      {ajout ? <AjoutManuel projetId={projetId} onFin={(m) => { setAjout(false); if (m) onModifie(); }} />
        : <button onClick={() => setAjout(true)} title="Quantité sans géométrie : forcée et commentée (traçabilité)">＋ Quantité sans géométrie</button>}
    </div>
  );

  if (!lignes.length) return <div className="tableau-metre">{barre}<p className="vide">Aucune ligne de métré : importez un plan ou un IFC puis lancez le métré.</p></div>;

  return (
    <div className="tableau-metre">
      {barre}
      <table className="tableau">
        <thead>
          <tr><th>Niveau</th><th>Logement</th><th>Pièce</th><th className="num">Quantité</th><th>U</th><th>Art. DPGF</th><th>Confiance</th><th>Source</th></tr>
        </thead>
        <tbody ref={corps}>
          {groupes.map(([ouvrage, ls]) => {
            const u = unite(ls[0].unite);
            const total = ls.reduce((s, l) => s + l.quantite, 0);
            return (
              <Fragment key={ouvrage}>
                <tr className="ouvrage"><td colSpan={3}>{ls[0].lot} · {ouvrage}</td><td className="num">{nombre(total)}</td><td>{u}</td><td colSpan={3} /></tr>
                {ls.map((l) => (
                  <Fragment key={l.id}>
                    <tr data-piece={l.piece_id ?? undefined}
                      className={`${l.piece_id === pieceActive ? "active" : ""} ${l.forcee ? "forcee" : ""}`}
                      onClick={() => { onPiece(l.piece_id === pieceActive ? null : l.piece_id); setDetail(detail === l.id ? null : l.id); }}>
                      <td>{l.niveau}</td><td>{l.logement}</td>
                      <td>{l.piece_id ? `${l.piece_numero} ${l.piece_nom}` : <em>{l.formule_detail.startsWith("Quantité saisie") ? "sans géométrie" : "pièce supprimée"}</em>}</td>
                      <td className="num" onDoubleClick={(e) => { e.stopPropagation(); setEdition(l.id); }} title="Double-clic pour forcer la quantité">
                        {nombre(l.quantite)}{l.forcee && <span className="marque-forcee" title={`Forcée : ${l.commentaire} (calculé ${nombre(l.quantite_calculee)})`}> F</span>}
                      </td>
                      <td>{u}</td><td>{l.article_dpgf ? <strong title="Article du DPGF validé">{l.article_dpgf}</strong> : <span className="meta" title="Article par défaut de la règle (aucun rattachement validé)">{l.article_dpgf_defaut}</span>}</td>
                      <td><span className={`pastille-confiance ${l.confiance}`} title={LIBELLE_CONFIANCE[l.confiance]} /> {LIBELLE_CONFIANCE[l.confiance]}</td>
                      <td className="source">{l.source}</td>
                    </tr>
                    {edition === l.id && (
                      <tr><td colSpan={8}><EditeurForcage ligne={l} onFin={(m) => { setEdition(null); if (m) onModifie(); }} /></td></tr>
                    )}
                    {detail === l.id && edition !== l.id && (
                      <tr className="detail"><td colSpan={8}>
                        <strong>Calcul :</strong> {l.formule_detail}
                        {l.forcee && <> · <strong>Forcée</strong> : {l.commentaire} (valeur calculée {nombre(l.quantite_calculee)} {u})</>}
                        <> · règle <code>{l.regle_code}</code></>
                        <button className="lien" onClick={(e) => { e.stopPropagation(); setEdition(l.id); }}>Forcer la quantité…</button>
                        {!l.piece_id && <button className="lien" onClick={async (e) => {
                          e.stopPropagation();
                          if (window.confirm("Supprimer cette ligne sans géométrie ?")) { await api.supprimerLigne(l.id); onModifie(); }
                        }}>Supprimer la ligne</button>}
                      </td></tr>
                    )}
                  </Fragment>
                ))}
              </Fragment>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}
