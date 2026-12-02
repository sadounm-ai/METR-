import { Fragment, useEffect, useMemo, useRef, useState } from "react";
import { api, Ligne } from "../../api/client";
import { LIBELLE_CONFIANCE, lireNombre, nombre, unite } from "../../format";

interface Props {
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

export default function MetreTable({ lignes, pieceActive, onPiece, onModifie }: Props) {
  const [edition, setEdition] = useState<number | null>(null);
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

  if (!lignes.length) return <div className="tableau-metre vide">Aucune ligne de métré : importez un IFC puis lancez le métré.</div>;

  return (
    <div className="tableau-metre">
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
                      <td>{l.niveau}</td><td>{l.logement}</td><td>{l.piece_numero} {l.piece_nom}</td>
                      <td className="num" onDoubleClick={(e) => { e.stopPropagation(); setEdition(l.id); }} title="Double-clic pour forcer la quantité">
                        {nombre(l.quantite)}{l.forcee && <span className="marque-forcee" title={`Forcée : ${l.commentaire} (calculé ${nombre(l.quantite_calculee)})`}> F</span>}
                      </td>
                      <td>{u}</td><td>{l.article_dpgf_defaut}</td>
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
