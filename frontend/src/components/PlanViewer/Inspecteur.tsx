import { useEffect, useState } from "react";
import { Geometries } from "../../api/client";
import { lireNombre, nombre } from "../../format";

export type Selection = { genre: "piece" | "ouverture" | "mur"; id: number } | null;

interface Props {
  geo: Geometries;
  selection: Selection;
  occupe: boolean;
  onEnregistrer: (champs: Record<string, string | number>) => void;
  onSupprimer: () => void;
  onFermer: () => void;
}

/** Propriétés de l'élément sélectionné en mode édition. */
export default function Inspecteur({ geo, selection, occupe, onEnregistrer, onSupprimer, onFermer }: Props) {
  const piece = selection?.genre === "piece" ? geo.pieces.find((p) => p.id === selection.id) : undefined;
  const baie = selection?.genre === "ouverture" ? geo.ouvertures.find((o) => o.id === selection.id) : undefined;
  const mur = selection?.genre === "mur" ? geo.murs.find((m) => m.id === selection.id) : undefined;
  const [f, setF] = useState<Record<string, string>>({});
  const [erreur, setErreur] = useState("");

  useEffect(() => {
    setErreur("");
    if (piece) setF({ nom: piece.nom, numero: piece.numero, type: piece.type ?? "seche", hsp: nombre(piece.hsp),
      revetement_sol: piece.revetement_sol });
    else if (baie) setF({ type: baie.type, largeur: nombre(baie.largeur), hauteur: nombre(baie.hauteur), allege: nombre(baie.allege) });
    else setF({});
  }, [selection?.genre, selection?.id, piece?.hsp, piece?.nom, piece?.revetement_sol, baie?.largeur, baie?.hauteur]); // eslint-disable-line react-hooks/exhaustive-deps

  if (!selection || (!piece && !baie && !mur)) return null;

  const enregistrer = () => {
    const champs: Record<string, string | number> = {};
    for (const [k, v] of Object.entries(f)) {
      if (["hsp", "largeur", "hauteur", "allege"].includes(k)) {
        if (v.trim() === "" || v === "—") continue;
        const n = lireNombre(v);
        if (n === null) return setErreur(`Valeur invalide : ${k}`);
        champs[k] = n;
      } else if (k === "revetement_sol" && piece?.revetement_propose && v === piece.revetement_sol) {
        continue; // revêtement proposé non modifié : il continue de suivre le type sec/humide
      } else champs[k] = v;
    }
    onEnregistrer(champs);
  };
  const champ = (cle: string, libelle: string) => (
    <label>{libelle}<input value={f[cle] ?? ""} onChange={(e) => setF({ ...f, [cle]: e.target.value })} /></label>
  );

  return (
    <div className="inspecteur" onKeyDown={(e) => e.stopPropagation()}>
      <div className="inspecteur-titre">
        <strong>{piece ? "Pièce" : baie ? (baie.type === "porte" ? "Porte" : "Fenêtre") + ` ${baie.nom}` : `Mur ${mur?.type}`}</strong>
        <button className="lien" onClick={onFermer} aria-label="Fermer">×</button>
      </div>
      {piece && <>
        <p className="meta">{nombre(piece.surface)} m² · périmètre {nombre(piece.perimetre)} m · {piece.source === "manuel" ? "modifiée à la main" : "détectée"}</p>
        {champ("nom", "Nom")}{champ("numero", "Numéro")}
        <label>Type<select value={f.type} onChange={(e) => setF({ ...f, type: e.target.value })}>
          <option value="seche">Pièce sèche</option><option value="humide">Pièce humide</option></select></label>
        {champ("hsp", "HSP (m)")}
        <label title={piece.revetement_propose ? "Proposé selon le type sec/humide (commun.yaml) : à confirmer" : "Choisi par l'utilisateur"}>
          Revêtement de sol{piece.revetement_propose ? " (proposé)" : ""}
          <select value={f.revetement_sol} onChange={(e) => setF({ ...f, revetement_sol: e.target.value })}>
            {geo.revetements_sol.map((r) => <option key={r} value={r}>{r}</option>)}
          </select></label>
        <p className="aide">Glissez les sommets pour corriger le contour ; double-clic sur la pièce : ajouter un sommet ; Alt+clic sur un sommet : le supprimer.</p>
      </>}
      {baie && <>
        <label>Type<select value={f.type} onChange={(e) => setF({ ...f, type: e.target.value })}>
          <option value="porte">Porte</option><option value="fenetre">Fenêtre</option></select></label>
        {champ("largeur", "Largeur (m)")}{champ("hauteur", "Hauteur (m)")}{f.type === "fenetre" && champ("allege", "Allège (m)")}
      </>}
      {mur && <p className="meta">Épaisseur {nombre(mur.epaisseur)} m · longueur {nombre(mur.longueur)} m</p>}
      <div className="inspecteur-actions">
        {!mur && <button className="primaire" disabled={occupe} onClick={enregistrer}>Enregistrer</button>}
        <button disabled={occupe} onClick={() => window.confirm("Supprimer cet élément ? (annulable)") && onSupprimer()}>Supprimer</button>
      </div>
      {erreur && <p className="erreur">{erreur}</p>}
    </div>
  );
}

interface PropsBaie { onPoser: (d: { type: string; largeur: number; hauteur: number }) => void; onAnnuler: () => void }

export function FormulaireBaie({ onPoser, onAnnuler }: PropsBaie) {
  const [d, setD] = useState({ type: "porte", largeur: "0,90", hauteur: "2,04" });
  const [erreur, setErreur] = useState("");
  const poser = () => {
    const l = lireNombre(d.largeur), h = lireNombre(d.hauteur);
    if (!l || !h) return setErreur("Largeur et hauteur positives attendues");
    onPoser({ type: d.type, largeur: l, hauteur: h });
  };
  return (
    <div className="inspecteur" onKeyDown={(e) => { e.stopPropagation(); if (e.key === "Enter") poser(); }}>
      <div className="inspecteur-titre"><strong>Nouvelle baie</strong></div>
      <label>Type<select value={d.type} onChange={(e) => setD({ ...d, type: e.target.value, hauteur: e.target.value === "porte" ? "2,04" : "1,25" })}>
        <option value="porte">Porte</option><option value="fenetre">Fenêtre</option></select></label>
      <label>Largeur (m)<input autoFocus value={d.largeur} onChange={(e) => setD({ ...d, largeur: e.target.value })} /></label>
      <label>Hauteur (m)<input value={d.hauteur} onChange={(e) => setD({ ...d, hauteur: e.target.value })} /></label>
      <div className="inspecteur-actions">
        <button className="primaire" onClick={poser}>Poser</button><button onClick={onAnnuler}>Annuler</button>
      </div>
      {erreur && <p className="erreur">{erreur}</p>}
    </div>
  );
}
