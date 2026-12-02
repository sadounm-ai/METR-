import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import Konva from "konva";
import { Circle, Group, Image as KImage, Layer, Line, Shape, Stage, Text } from "react-konva";
import { api, Calques, Geometries } from "../../api/client";
import { lireNombre, nombre } from "../../format";
import type { PageSelection } from "../../pages/ProjetPage";
import Inspecteur, { FormulaireBaie, Selection } from "./Inspecteur";

const COULEURS_TYPE: Record<string, string> = { seche: "rgba(66, 133, 196, 0.28)", humide: "rgba(32, 160, 140, 0.32)" };
const COULEURS_CONFIANCE: Record<string, string> = { vert: "#2f8f4e", orange: "#d98a00", rouge: "#c62828" };
const MARGE = 40;
const ZOOM_RENDU = 2; // le PDF est rendu à 2 px par point
const RAYON_AIMANT_PX = 10;
const CALQUES = [
  ["plan", "Plan"], ["murs_traits", "Traits murs"], ["autres_traits", "Autres traits"], ["textes", "Textes"],
  ["pieces", "Pièces"], ["murs", "Murs"], ["baies", "Baies"],
] as const;
type Calque = (typeof CALQUES)[number][0];
type Outil = "selection" | "piece" | "baie" | "mur" | "calage";
type Pt = [number, number];

interface Props {
  projetId: number;
  selection: PageSelection | null;
  version: number;
  pieceActive: number | null;
  onPiece: (id: number | null) => void;
  onModifie: () => void;
}

function useTaille(ref: React.RefObject<HTMLDivElement>) {
  const [taille, setTaille] = useState({ l: 800, h: 500 });
  useEffect(() => {
    if (!ref.current) return;
    const obs = new ResizeObserver(([e]) => setTaille({ l: e.contentRect.width, h: e.contentRect.height }));
    obs.observe(ref.current);
    return () => obs.disconnect();
  }, [ref]);
  return taille;
}

function dessinerTraits(ctx: Konva.Context, plat: number[]) {
  ctx.beginPath();
  for (let i = 0; i < plat.length; i += 4) { ctx.moveTo(plat[i], plat[i + 1]); ctx.lineTo(plat[i + 2], plat[i + 3]); }
}

const ouvert = (contour: Pt[]): Pt[] =>
  contour.length > 1 && contour[0][0] === contour[contour.length - 1][0] && contour[0][1] === contour[contour.length - 1][1]
    ? contour.slice(0, -1) : contour;

export default function PlanViewer({ projetId, selection, version, pieceActive, onPiece, onModifie }: Props) {
  const conteneur = useRef<HTMLDivElement>(null);
  const stage = useRef<Konva.Stage>(null);
  const { l, h } = useTaille(conteneur);
  const [image, setImage] = useState<HTMLImageElement | null>(null);
  const [geo, setGeo] = useState<Geometries | null>(null);
  const [calques, setCalques] = useState<Calques | null>(null);
  const [visibles, setVisibles] = useState<Record<Calque, boolean>>({
    plan: true, murs_traits: false, autres_traits: false, textes: false, pieces: true, murs: false, baies: true,
  });
  const [vue, setVue] = useState({ echelle: 1, x: 0, y: 0 });
  const [survol, setSurvol] = useState("");
  const [edition, setEdition] = useState(false);
  const [outil, setOutil] = useState<Outil>("selection");
  const [trace, setTrace] = useState<Pt[]>([]);
  const [curseur, setCurseur] = useState<Pt | null>(null);
  const [choix, setChoix] = useState<Selection>(null);
  const [baieEnAttente, setBaieEnAttente] = useState<Pt | null>(null);
  const [historique, setHistorique] = useState<{ annulables: string[]; retablissables: string[] }>({ annulables: [], retablissables: [] });
  const [message, setMessage] = useState("");
  const [occupe, setOccupe] = useState(false);
  const estIfc = selection?.fichier.type === "ifc";
  const estPdf = !!selection && !estIfc;

  const rechargerGeo = useCallback(async () => {
    if (selection) setGeo(await api.geometries(selection.page.id));
    setHistorique(await api.historique(projetId));
  }, [selection, projetId]);

  useEffect(() => {
    setImage(null); setGeo(null); setCalques(null); setTrace([]); setChoix(null); setMessage(""); setOutil("selection");
    if (!selection) return;
    rechargerGeo().catch(() => setGeo(null));
    if (!estIfc) {
      const img = new window.Image();
      img.onload = () => setImage(img);
      img.src = api.imagePage(selection.page.id, ZOOM_RENDU);
    }
  }, [selection, estIfc, version]); // eslint-disable-line react-hooks/exhaustive-deps

  // Calques vectoriels chargés à la demande (affichage ou aimantage)
  useEffect(() => {
    if (!selection || estIfc || calques) return;
    if (visibles.murs_traits || visibles.autres_traits || visibles.textes || outil !== "selection")
      api.calques(selection.page.id).then(setCalques);
  }, [selection, estIfc, calques, visibles, outil]);

  // Repère monde : points PDF pour un plan PDF ; pixels « ajustés » pour une maquette IFC. Données en mètres.
  const repere = useMemo(() => {
    if (!geo) return null;
    const m = geo.page.matrice;
    if (estPdf) {
      if (!m) return null;
      return {
        versMonde: (x: number, y: number): Pt => [(x - m[4]) / m[0], (y - m[5]) / m[3]],
        versMetres: (x: number, y: number): Pt => [m[0] * x + m[4], m[3] * y + m[5]],
      };
    }
    const pts = [...geo.pieces.flatMap((p) => p.contour), ...geo.murs.flatMap((mu) => mu.contour)];
    if (!pts.length) return null;
    const xs = pts.map((p) => p[0]), ys = pts.map((p) => p[1]);
    const [xmin, xmax, ymin, ymax] = [Math.min(...xs), Math.max(...xs), Math.min(...ys), Math.max(...ys)];
    const k = Math.min((l - 2 * MARGE) / (xmax - xmin || 1), (h - 2 * MARGE) / (ymax - ymin || 1));
    return {
      versMonde: (x: number, y: number): Pt => [MARGE + (x - xmin) * k, MARGE + (ymax - y) * k],
      versMetres: (x: number, y: number): Pt => [(x - MARGE) / k + xmin, ymax - (y - MARGE) / k],
    };
    // le repère IFC est figé à l'ouverture du plan pour que l'édition ne le déplace pas
  }, [geo?.page.id, geo?.page.matrice, estPdf, l, h]); // eslint-disable-line react-hooks/exhaustive-deps

  const recadrer = useCallback(() => {
    if (image) {
      const lw = image.width / ZOOM_RENDU, lh = image.height / ZOOM_RENDU;
      const e = Math.min(l / lw, h / lh);
      setVue({ echelle: e, x: (l - lw * e) / 2, y: (h - lh * e) / 2 });
    } else setVue({ echelle: 1, x: 0, y: 0 });
  }, [image, l, h]);
  useEffect(() => { recadrer(); }, [recadrer, estIfc]);

  const pointeurMonde = (): Pt | null => {
    const p = stage.current?.getPointerPosition();
    return p ? [(p.x - vue.x) / vue.echelle, (p.y - vue.y) / vue.echelle] : null;
  };

  // Aimantage : extrémités de traits du PDF et sommets des pièces, à moins de 10 px à l'écran (comme en CAO).
  const aimanter = (p: Pt): Pt => {
    const rayon = RAYON_AIMANT_PX / vue.echelle;
    let meilleur: Pt = p, dmin = rayon;
    const essayer = (x: number, y: number) => {
      const d = Math.hypot(x - p[0], y - p[1]);
      if (d < dmin) { dmin = d; meilleur = [x, y]; }
    };
    if (calques) for (const plat of [calques.traits_autres, calques.traits_murs])
      for (let i = 0; i < plat.length; i += 2) essayer(plat[i], plat[i + 1]);
    if (geo && repere) for (const pc of geo.pieces) for (const [x, y] of pc.contour) essayer(...repere.versMonde(x, y));
    return meilleur;
  };

  const zoomer = (ev: Konva.KonvaEventObject<WheelEvent>) => {
    ev.evt.preventDefault();
    const p = stage.current?.getPointerPosition();
    if (!p) return;
    const facteur = ev.evt.deltaY < 0 ? 1.15 : 1 / 1.15;
    const echelle = Math.min(Math.max(vue.echelle * facteur, 0.05), 80);
    const ancre = { x: (p.x - vue.x) / vue.echelle, y: (p.y - vue.y) / vue.echelle };
    setVue({ echelle, x: p.x - ancre.x * echelle, y: p.y - ancre.y * echelle });
  };

  const action = async (fn: () => Promise<string>) => {
    setOccupe(true);
    try {
      setMessage(await fn());
      await rechargerGeo();
      onModifie();
    } catch (e) { setMessage((e as Error).message); }
    setOccupe(false);
  };

  const enMetres = (pts: Pt[]): Pt[] => (repere ? pts.map(([x, y]) => repere.versMetres(x, y)) : []);

  const terminerPiece = (points: Pt[]) => {
    setTrace([]);
    if (!selection || points.length < 3) return;
    const nom = window.prompt("Nom de la nouvelle pièce :", "Pièce");
    if (nom === null) return setMessage("Création annulée.");
    action(async () => {
      await api.creerPiece(selection.page.id, { contour: enMetres(points), nom });
      return `Pièce « ${nom} » créée.`;
    });
  };

  const clicStage = (e: Konva.KonvaEventObject<MouseEvent>) => {
    if (!selection) return;
    const brut = pointeurMonde();
    if (!brut) return;
    if (outil === "calage") {
      const points = [...trace, aimanter(brut)];
      if (points.length < 2) return setTrace(points);
      setTrace([]); setOutil("selection");
      const saisie = window.prompt("Distance réelle entre les deux points cliqués (m), par exemple 4,20 :");
      const distance = saisie ? lireNombre(saisie) : null;
      if (!distance || distance <= 0) return setMessage("Calage annulé.");
      action(async () => {
        const r = await api.calerEchelle(selection.page.id, { p1: points[0], p2: points[1], distance_m: distance });
        return `Échelle calée au 1/${nombre(r.echelle, 1)} : ${r.pieces ?? 0} pièce(s) détectée(s).`;
      });
      return;
    }
    if (outil === "piece") {
      const p = aimanter(brut);
      if (trace.length >= 3 && Math.hypot(p[0] - trace[0][0], p[1] - trace[0][1]) * vue.echelle < RAYON_AIMANT_PX)
        return terminerPiece(trace);
      return setTrace([...trace, p]);
    }
    if (outil === "mur") {
      const points = [...trace, aimanter(brut)];
      if (points.length < 2) return setTrace(points);
      setTrace([]);
      const saisie = window.prompt("Épaisseur du mur (m) :", "0,20");
      const ep = saisie ? lireNombre(saisie) : null;
      if (!ep || ep <= 0) return setMessage("Création annulée.");
      action(async () => {
        await api.creerMur(selection.page.id, { axe: enMetres(points), epaisseur: ep, type: ep <= 0.12 ? "Cloison" : "Mur" });
        return "Mur créé.";
      });
      return;
    }
    if (outil === "baie") return setBaieEnAttente(repere ? repere.versMetres(...brut) : null);
    if (e.target === e.target.getStage()) { setChoix(null); onPiece(null); }
  };

  const annulerRetablir = (sens: "annuler" | "retablir") => action(async () => {
    const r = sens === "annuler" ? await api.annuler(projetId) : await api.retablir(projetId);
    return `${sens === "annuler" ? "Annulé" : "Rétabli"} : ${r.libelle}`;
  });

  const supprimerChoix = () => {
    if (!choix) return;
    const { genre, id } = choix;
    setChoix(null);
    action(async () => {
      if (genre === "piece") await api.supprimerPiece(id);
      else if (genre === "ouverture") await api.supprimerOuverture(id);
      else await api.supprimerMur(id);
      return "Élément supprimé (Ctrl+Z pour annuler).";
    });
  };

  // Raccourcis clavier : Échap, Entrée, Suppr, Ctrl+Z, Ctrl+Y
  useEffect(() => {
    const clavier = (e: KeyboardEvent) => {
      const cible = e.target as HTMLElement;
      if (cible && ["INPUT", "SELECT", "TEXTAREA"].includes(cible.tagName)) return;
      if (e.key === "Escape") { setTrace([]); setBaieEnAttente(null); setOutil("selection"); }
      else if (e.key === "Enter" && outil === "piece" && trace.length >= 3) terminerPiece(trace);
      else if ((e.key === "Delete" || e.key === "Backspace") && edition && choix) supprimerChoix();
      else if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "z" && !e.shiftKey && historique.annulables.length) { e.preventDefault(); annulerRetablir("annuler"); }
      else if ((e.ctrlKey || e.metaKey) && (e.key.toLowerCase() === "y" || (e.key.toLowerCase() === "z" && e.shiftKey)) && historique.retablissables.length) { e.preventDefault(); annulerRetablir("retablir"); }
    };
    window.addEventListener("keydown", clavier);
    return () => window.removeEventListener("keydown", clavier);
  });

  const pleinEcran = () => {
    if (document.fullscreenElement) document.exitFullscreen();
    else conteneur.current?.parentElement?.requestFullscreen();
  };

  const plat = (contour: Pt[]) => repere ? contour.flatMap(([x, y]) => repere.versMonde(x, y)) : [];
  const etat = geo?.page;
  const nature = etat?.infos.nature;
  const echelleTexte = nature === "dxf" ? `dessin à l'échelle 1 (${etat?.infos.source?.unite ?? "?"})`
    : etat?.echelle ? `1/${nombre(etat.echelle, etat.echelle % 1 ? 1 : 0)}` : "inconnue";
  const [llmActif, setLlmActif] = useState(false);
  useEffect(() => { api.config().then((c) => setLlmActif(c.llm_enabled)); }, []);
  const tailleTexte = 12;
  const pieceChoisie = edition && choix?.genre === "piece" ? geo?.pieces.find((p) => p.id === choix.id) : undefined;

  const deplacerSommet = (index: number, monde: Pt) => {
    if (!pieceChoisie || !repere) return;
    const contour = ouvert(pieceChoisie.contour).map(([x, y]) => repere.versMonde(x, y));
    contour[index] = aimanter(monde);
    action(async () => { await api.modifierPiece(pieceChoisie.id, { contour: enMetres(contour) }); return "Sommet déplacé."; });
  };
  const supprimerSommet = (index: number) => {
    if (!pieceChoisie) return;
    const contour = ouvert(pieceChoisie.contour);
    if (contour.length <= 3) return setMessage("Une pièce garde au moins 3 sommets.");
    action(async () => {
      await api.modifierPiece(pieceChoisie.id, { contour: contour.filter((_, i) => i !== index) });
      return "Sommet supprimé.";
    });
  };
  const ajouterSommet = () => {
    if (!pieceChoisie || !repere) return;
    const p = pointeurMonde();
    if (!p) return;
    const monde = ouvert(pieceChoisie.contour).map(([x, y]) => repere.versMonde(x, y));
    let meilleur = { d: Infinity, i: 0, q: p };
    monde.forEach((a, i) => {
      const b = monde[(i + 1) % monde.length];
      const [dx, dy] = [b[0] - a[0], b[1] - a[1]];
      const t = Math.max(0, Math.min(1, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / (dx * dx + dy * dy || 1)));
      const q: Pt = [a[0] + t * dx, a[1] + t * dy];
      const d = Math.hypot(q[0] - p[0], q[1] - p[1]);
      if (d < meilleur.d) meilleur = { d, i, q };
    });
    monde.splice(meilleur.i + 1, 0, meilleur.q);
    action(async () => { await api.modifierPiece(pieceChoisie.id, { contour: enMetres(monde) }); return "Sommet ajouté."; });
  };

  const choisir = (genre: "piece" | "ouverture" | "mur", id: number) => {
    if (outil !== "selection") return;
    if (genre === "piece") onPiece(pieceActive === id && !edition ? null : id);
    if (edition) setChoix({ genre, id });
  };

  const aide: Record<Outil, string> = {
    selection: edition ? "Cliquez une pièce, une baie ou un mur pour le modifier." : "",
    piece: "Cliquez les sommets ; cliquez le premier point ou Entrée pour fermer ; Échap pour annuler.",
    baie: "Cliquez sur le bord d'une pièce à l'endroit de la baie.",
    mur: "Cliquez les deux extrémités de l'axe du mur.",
    calage: "Cliquez les deux extrémités d'une cote connue.",
  };

  return (
    <div className="visionneuse">
      <div className="visionneuse-outils">
        <button onClick={() => setVue((v) => ({ ...v, echelle: v.echelle * 1.25 }))} title="Zoom avant">＋</button>
        <button onClick={() => setVue((v) => ({ ...v, echelle: v.echelle / 1.25 }))} title="Zoom arrière">－</button>
        <button onClick={recadrer} title="Afficher le plan entier">⤢</button>
        <button onClick={pleinEcran} title="Plein écran">⛶</button>
        <span className="separateur" />
        <button className={edition ? "primaire" : ""} disabled={!geo}
          onClick={() => { setEdition(!edition); setOutil("selection"); setTrace([]); setChoix(null); }}>✎ Modifier</button>
        {edition && <>
          {([["piece", "▱ Pièce"], ["baie", "▭ Baie"], ["mur", "▬ Mur"]] as [Outil, string][]).map(([o, libelle]) => (
            <button key={o} className={outil === o ? "actif" : ""} disabled={occupe}
              onClick={() => { setOutil(outil === o ? "selection" : o); setTrace([]); setChoix(null); }}>{libelle}</button>
          ))}
        </>}
        <button disabled={occupe || !historique.annulables.length} title={historique.annulables[0] ? `Annuler : ${historique.annulables[0]} (Ctrl+Z)` : "Rien à annuler"}
          onClick={() => annulerRetablir("annuler")}>↶</button>
        <button disabled={occupe || !historique.retablissables.length} title={historique.retablissables[0] ? `Rétablir : ${historique.retablissables[0]} (Ctrl+Y)` : "Rien à rétablir"}
          onClick={() => annulerRetablir("retablir")}>↷</button>
        {estPdf && <>
          <span className="separateur" />
          <button className={outil === "calage" ? "primaire" : ""} disabled={occupe}
            onClick={() => { setOutil(outil === "calage" ? "selection" : "calage"); setTrace([]); }}>📏 Échelle</button>
          <button disabled={occupe} title="Relancer la détection (les éléments modifiés à la main sont conservés)"
            onClick={() => selection && action(async () => {
              const r = await api.detecter(selection.page.id);
              return `Détection : ${r.statut}${r.pieces !== undefined ? `, ${r.pieces} pièce(s)` : ""}. Éléments modifiés à la main conservés.`;
            })}>↻ Détecter</button>
        </>}
        <span className="survol">{survol}</span>
      </div>
      {selection && (
        <div className="visionneuse-etat">
          {estPdf && etat && <span className={`etat-echelle ${etat.infos.echelle_confiance ?? ""}`}
            title={etat.infos.echelle_message ?? ""}>Échelle {echelleTexte}{etat.infos.echelle_source && nature !== "dxf" ? ` (${etat.infos.echelle_source})` : ""}</span>}
          {nature === "scan" && <span className="etat-scan" title="Plan scanné : murs vectorisés, textes lus par OCR">
            Scan {etat?.infos.source?.dpi ? `${nombre(etat.infos.source.dpi, 0)} dpi` : ""} · {etat?.infos.source?.textes ?? (etat?.infos.source?.ocr ? `OCR : ${etat.infos.source.mots_ocr ?? 0} textes` : "sans OCR")}
            {llmActif && selection && <button disabled={occupe} title="Envoie l'image réduite du plan au modèle pour lire les noms de pièces et l'échelle"
              onClick={() => action(async () => { const r = await api.vision(selection.page.id); return `IA : ${r.pieces_lues} étiquette(s) lue(s)${r.echelle_lue ? `, échelle ${r.echelle_lue}` : ""} ; détection : ${r.statut}.`; })}>Lire avec l'IA</button>}
          </span>}
          {nature === "dxf" && selection && <span className="etat-scan">Calques murs : {(etat?.infos.calques_murs ?? []).join(", ") || "aucun"}
            <button disabled={occupe} onClick={() => {
              const choix = window.prompt(`Calques contenant les murs, séparés par des virgules.\nCalques du dessin : ${(etat?.infos.calques ?? []).join(", ")}`, (etat?.infos.calques_murs ?? []).join(", "));
              if (choix) action(async () => { const r = await api.calquesMurs(selection.page.id, choix.split(",").map((c) => c.trim()).filter(Boolean)); return `Calques de murs enregistrés ; détection : ${r.statut}.`; });
            }}>Modifier</button></span>}
          {etat && <span>Détection : {etat.statut}{etat.infos.message ? ` – ${etat.infos.message}` : ""}</span>}
          <span className="calques">
            {CALQUES.filter(([c]) => estPdf || ["pieces", "murs", "baies"].includes(c)).map(([c, libelle]) => (
              <label key={c} className="case"><input type="checkbox" checked={visibles[c]}
                onChange={(e) => setVisibles({ ...visibles, [c]: e.target.checked })} />{libelle}</label>
            ))}
          </span>
        </div>
      )}
      <div className={`visionneuse-cadre ${outil !== "selection" ? "mode-trace" : ""}`} ref={conteneur}>
        {(message || aide[outil]) && <div className="message-plan" role="status">{message || aide[outil]}
          {message && <button className="lien" onClick={() => setMessage("")} aria-label="Fermer">×</button>}</div>}
        {edition && geo && !baieEnAttente && <Inspecteur geo={geo} selection={choix} occupe={occupe} onFermer={() => setChoix(null)}
          onSupprimer={supprimerChoix}
          onEnregistrer={(champs) => choix && action(async () => {
            if (choix.genre === "piece") await api.modifierPiece(choix.id, champs);
            else if (choix.genre === "ouverture") await api.modifierOuverture(choix.id, champs);
            return "Modifications enregistrées.";
          })} />}
        {baieEnAttente && selection && <FormulaireBaie onAnnuler={() => setBaieEnAttente(null)} onPoser={(d) => {
          const position = baieEnAttente;
          setBaieEnAttente(null);
          action(async () => {
            const r = await api.creerOuverture(selection.page.id, { ...d, position });
            return `${d.type === "porte" ? "Porte" : "Fenêtre"} ${r.nom} posée.`;
          });
        }} />}
        {!selection && <p className="vide">Importez un PDF ou un IFC puis choisissez une vignette.</p>}
        {selection && (
          <Stage ref={stage} width={l} height={h} draggable={outil === "selection"} x={vue.x} y={vue.y}
            scaleX={vue.echelle} scaleY={vue.echelle} onWheel={zoomer} onClick={clicStage}
            onMouseMove={() => outil !== "selection" && trace.length && setCurseur(pointeurMonde())}
            onDragEnd={(e) => e.target === e.target.getStage() && setVue((v) => ({ ...v, x: e.target.x(), y: e.target.y() }))}>
            <Layer listening={false}>
              {image && visibles.plan && <KImage image={image} width={image.width / ZOOM_RENDU} height={image.height / ZOOM_RENDU} opacity={0.9} />}
              {calques && visibles.autres_traits && <Shape sceneFunc={(ctx, s) => { dessinerTraits(ctx, calques.traits_autres); ctx.strokeShape(s); }}
                stroke="#7a5cc4" strokeWidth={0.6} strokeScaleEnabled={false} />}
              {calques && visibles.murs_traits && <Shape sceneFunc={(ctx, s) => { dessinerTraits(ctx, calques.traits_murs); ctx.strokeShape(s); }}
                stroke="#e0531f" strokeWidth={1.5} strokeScaleEnabled={false} />}
              {calques && visibles.textes && calques.textes.map((t, i) => (
                <Line key={i} points={[t.x0, t.y0, t.x1, t.y0, t.x1, t.y1, t.x0, t.y1]} closed stroke="#1b7fc4" strokeWidth={0.8} strokeScaleEnabled={false} />
              ))}
            </Layer>
            {geo && repere && (
              <Layer listening={outil === "selection"}>
                {visibles.murs && geo.murs.map((m) => {
                  const choisi = choix?.genre === "mur" && choix.id === m.id;
                  return <Line key={`m${m.id}`} points={plat(m.contour)} closed fill={estPdf ? "rgba(224, 83, 31, 0.35)" : "#555"}
                    stroke={choisi ? "#ffaa00" : undefined} strokeWidth={choisi ? 3 : 0} strokeScaleEnabled={false} opacity={0.85}
                    onClick={(e) => { e.cancelBubble = true; choisir("mur", m.id); }}
                    onMouseEnter={() => setSurvol(`${m.type} – ép. ${nombre(m.epaisseur)} m, long. ${nombre(m.longueur)} m`)}
                    onMouseLeave={() => setSurvol("")} />;
                })}
                {visibles.pieces && geo.pieces.map((p) => {
                  const actif = p.id === pieceActive;
                  const [cx, cy] = repere.versMonde(p.centre[0], p.centre[1]);
                  return (
                    <Group key={`p${p.id}`} onClick={(e) => { e.cancelBubble = true; choisir("piece", p.id); }}
                      onDblClick={(e) => { e.cancelBubble = true; if (edition && choix?.id === p.id) ajouterSommet(); }}
                      onMouseEnter={() => setSurvol(`${p.numero} ${p.nom} – ${nombre(p.surface)} m², HSP ${nombre(p.hsp)} m (${p.hsp_source})${p.source === "manuel" ? " – modifiée à la main" : ""}${Object.values(p.alertes).length ? " ⚠ " + Object.values(p.alertes).map((a) => a.split(":").slice(1).join(":")).join(" ; ") : ""}`)}
                      onMouseLeave={() => setSurvol("")}>
                      <Line points={plat(p.contour)} closed fill={actif ? "rgba(255, 170, 0, 0.45)" : COULEURS_TYPE[p.type ?? ""] ?? "rgba(150,150,150,.3)"}
                        stroke={p.confiance === "vert" ? "#1d4f7a" : COULEURS_CONFIANCE[p.confiance]} strokeWidth={actif ? 3 : 1.5}
                        dash={p.confiance === "rouge" ? [8, 5] : undefined} strokeScaleEnabled={false} />
                      {!estPdf && <Text x={cx - 60} y={cy - 14} width={120} align="center" text={`${p.nom}\n${nombre(p.surface)} m²`}
                        fontSize={tailleTexte} fill="#1b1b1b" listening={false} />}
                    </Group>
                  );
                })}
                {visibles.baies && geo.ouvertures.map((o) => {
                  const choisi = choix?.genre === "ouverture" && choix.id === o.id;
                  return <Line key={`o${o.id}`} points={plat(o.contour)} closed fill={o.type === "porte" ? "#f4c77d" : "#8cc8ff"}
                    stroke={choisi ? "#ffaa00" : COULEURS_CONFIANCE[o.confiance]} strokeWidth={choisi ? 3 : 1} strokeScaleEnabled={false}
                    onClick={(e) => { e.cancelBubble = true; choisir("ouverture", o.id); }}
                    onMouseEnter={() => setSurvol(`${o.type === "porte" ? "Porte" : "Fenêtre"} ${o.nom} : ${nombre(o.largeur)} × ${nombre(o.hauteur)} m${o.allege ? `, allège ${nombre(o.allege)} m` : ""}${o.hauteur_source ? ` (hauteur : ${o.hauteur_source})` : ""}${o.indice ? ` – ${o.indice}` : ""}`)}
                    onMouseLeave={() => setSurvol("")} />;
                })}
                {pieceChoisie && ouvert(pieceChoisie.contour).map(([x, y], i) => {
                  const [mx, my] = repere.versMonde(x, y);
                  return <Circle key={`s${pieceChoisie.id}-${i}-${x}-${y}`} x={mx} y={my} radius={6 / vue.echelle} fill="#fff"
                    stroke="#e0531f" strokeWidth={2} strokeScaleEnabled={false} draggable
                    onClick={(e) => { e.cancelBubble = true; if (e.evt.altKey) supprimerSommet(i); }}
                    onDragEnd={(e) => { e.cancelBubble = true; deplacerSommet(i, [e.target.x(), e.target.y()]); }}
                    onMouseEnter={() => setSurvol("Glisser : déplacer · Alt+clic : supprimer le sommet")} onMouseLeave={() => setSurvol("")} />;
                })}
              </Layer>
            )}
            {trace.length > 0 && (
              <Layer listening={false}>
                <Line points={[...trace.flat(), ...(curseur ? curseur : [])]} stroke="#e0531f" strokeWidth={2}
                  strokeScaleEnabled={false} dash={[6, 4]} closed={outil === "piece" && trace.length > 2 && !curseur} />
                {trace.map(([x, y], i) => <Circle key={i} x={x} y={y} radius={4 / vue.echelle} fill="#e0531f" />)}
              </Layer>
            )}
          </Stage>
        )}
      </div>
    </div>
  );
}
