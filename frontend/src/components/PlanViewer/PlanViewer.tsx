import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import Konva from "konva";
import { Circle, Group, Image as KImage, Layer, Line, Shape, Stage, Text } from "react-konva";
import { api, Calques, Geometries } from "../../api/client";
import { lireNombre, nombre } from "../../format";
import type { PageSelection } from "../../pages/ProjetPage";

const COULEURS_TYPE: Record<string, string> = { seche: "rgba(66, 133, 196, 0.28)", humide: "rgba(32, 160, 140, 0.32)" };
const COULEURS_CONFIANCE: Record<string, string> = { vert: "#2f8f4e", orange: "#d98a00", rouge: "#c62828" };
const MARGE = 40;
const ZOOM_RENDU = 2; // le PDF est rendu à 2 px par point
const CALQUES = [
  ["plan", "Plan"], ["murs_traits", "Traits murs"], ["autres_traits", "Autres traits"], ["textes", "Textes"],
  ["pieces", "Pièces"], ["murs", "Murs"], ["baies", "Baies"],
] as const;
type Calque = (typeof CALQUES)[number][0];

interface Props {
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

export default function PlanViewer({ selection, version, pieceActive, onPiece, onModifie }: Props) {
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
  const [calage, setCalage] = useState<[number, number][] | null>(null); // null = outil inactif
  const [message, setMessage] = useState("");
  const [occupe, setOccupe] = useState(false);
  const estIfc = selection?.fichier.type === "ifc";
  const estPdf = !!selection && !estIfc;

  useEffect(() => {
    setImage(null); setGeo(null); setCalques(null); setCalage(null); setMessage("");
    if (!selection) return;
    api.geometries(selection.page.id).then(setGeo).catch(() => setGeo(null));
    if (!estIfc) {
      const img = new window.Image();
      img.onload = () => setImage(img);
      img.src = api.imagePage(selection.page.id, ZOOM_RENDU);
    }
  }, [selection, estIfc, version]);

  // Calques vectoriels chargés à la demande (peuvent être volumineux)
  useEffect(() => {
    if (!selection || estIfc || calques) return;
    if (visibles.murs_traits || visibles.autres_traits || visibles.textes || calage) api.calques(selection.page.id).then(setCalques);
  }, [selection, estIfc, calques, visibles, calage]);

  // Repère monde : points PDF pour un plan PDF ; pixels « ajustés » pour une maquette IFC.
  const versMonde = useMemo(() => {
    if (!geo) return null;
    const m = geo.page.matrice;
    if (estPdf) {
      if (!m) return null;
      return (x: number, y: number): [number, number] => [(x - m[4]) / m[0], (y - m[5]) / m[3]];
    }
    const pts = [...geo.pieces.flatMap((p) => p.contour), ...geo.murs.flatMap((mu) => mu.contour)];
    if (!pts.length) return null;
    const xs = pts.map((p) => p[0]), ys = pts.map((p) => p[1]);
    const [xmin, xmax, ymin, ymax] = [Math.min(...xs), Math.max(...xs), Math.min(...ys), Math.max(...ys)];
    const k = Math.min((l - 2 * MARGE) / (xmax - xmin || 1), (h - 2 * MARGE) / (ymax - ymin || 1));
    return (x: number, y: number): [number, number] => [MARGE + (x - xmin) * k, MARGE + (ymax - y) * k];
  }, [geo, estPdf, l, h]);

  const recadrer = useCallback(() => {
    if (image) {
      const lw = image.width / ZOOM_RENDU, lh = image.height / ZOOM_RENDU;
      const e = Math.min(l / lw, h / lh);
      setVue({ echelle: e, x: (l - lw * e) / 2, y: (h - lh * e) / 2 });
    } else setVue({ echelle: 1, x: 0, y: 0 });
  }, [image, l, h]);
  useEffect(() => { recadrer(); }, [recadrer, estIfc]);

  const pointeurMonde = (): [number, number] | null => {
    const p = stage.current?.getPointerPosition();
    return p ? [(p.x - vue.x) / vue.echelle, (p.y - vue.y) / vue.echelle] : null;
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
      if (selection) setGeo(await api.geometries(selection.page.id));
      onModifie();
    } catch (e) { setMessage((e as Error).message); }
    setOccupe(false);
  };

  // Aimantage du calage : extrémité de trait la plus proche (≤ 10 px à l'écran), comme en CAO.
  const aimanter = (p: [number, number]): [number, number] => {
    if (!calques) return p;
    const rayon = 10 / vue.echelle;
    let meilleur: [number, number] = p, dmin = rayon;
    for (const plat of [calques.traits_autres, calques.traits_murs]) {
      for (let i = 0; i < plat.length; i += 2) {
        const d = Math.hypot(plat[i] - p[0], plat[i + 1] - p[1]);
        if (d < dmin) { dmin = d; meilleur = [plat[i], plat[i + 1]]; }
      }
    }
    return meilleur;
  };

  const clicStage = (e: Konva.KonvaEventObject<MouseEvent>) => {
    if (calage && selection) {
      const brut = pointeurMonde();
      if (!brut) return;
      const points = [...calage, aimanter(brut)];
      if (points.length < 2) return setCalage(points);
      setCalage(null);
      const saisie = window.prompt("Distance réelle entre les deux points cliqués (m), par exemple 4,20 :");
      const distance = saisie ? lireNombre(saisie) : null;
      if (!distance || distance <= 0) return setMessage("Calage annulé.");
      action(async () => {
        const r = await api.calerEchelle(selection.page.id, { p1: points[0], p2: points[1], distance_m: distance });
        return `Échelle calée au 1/${nombre(r.echelle, 1)} : ${r.pieces ?? 0} pièce(s) détectée(s).`;
      });
      return;
    }
    if (e.target === e.target.getStage()) onPiece(null);
  };

  const pleinEcran = () => {
    if (document.fullscreenElement) document.exitFullscreen();
    else conteneur.current?.parentElement?.requestFullscreen();
  };

  const plat = (contour: [number, number][]) => versMonde ? contour.flatMap(([x, y]) => versMonde(x, y)) : [];
  const etat = geo?.page;
  const echelleTexte = etat?.echelle ? `1/${nombre(etat.echelle, etat.echelle % 1 ? 1 : 0)}` : "inconnue";
  const tailleTexte = estPdf ? 9 / Math.max(vue.echelle, 0.2) : 12;

  return (
    <div className="visionneuse">
      <div className="visionneuse-outils">
        <button onClick={() => setVue((v) => ({ ...v, echelle: v.echelle * 1.25 }))} title="Zoom avant">＋</button>
        <button onClick={() => setVue((v) => ({ ...v, echelle: v.echelle / 1.25 }))} title="Zoom arrière">－</button>
        <button onClick={recadrer} title="Afficher le plan entier">⤢ Recadrer</button>
        <button onClick={pleinEcran} title="Plein écran">⛶ Plein écran</button>
        {estPdf && <>
          <button className={calage ? "primaire" : ""} disabled={occupe}
            onClick={() => { setCalage(calage ? null : []); setMessage(calage ? "" : "Cliquez les deux extrémités d'une cote connue."); }}>
            📏 Caler l'échelle
          </button>
          <button disabled={occupe} onClick={() => selection && action(async () => {
            const r = await api.detecter(selection.page.id);
            return `Détection : ${r.statut}${r.pieces !== undefined ? `, ${r.pieces} pièce(s)` : ""}.`;
          })}>↻ Détecter</button>
        </>}
        <span className="survol">{survol}</span>
      </div>
      {selection && (
        <div className="visionneuse-etat">
          {estPdf && etat && <span className={`etat-echelle ${etat.infos.echelle_confiance ?? ""}`}
            title={etat.infos.echelle_message ?? ""}>Échelle {echelleTexte}{etat.infos.echelle_source ? ` (${etat.infos.echelle_source})` : ""}</span>}
          {etat && <span>Détection : {etat.statut}{etat.infos.message ? ` – ${etat.infos.message}` : ""}</span>}
          <span className="calques">
            {CALQUES.filter(([c]) => estPdf || ["pieces", "murs", "baies"].includes(c)).map(([c, libelle]) => (
              <label key={c} className="case"><input type="checkbox" checked={visibles[c]}
                onChange={(e) => setVisibles({ ...visibles, [c]: e.target.checked })} />{libelle}</label>
            ))}
          </span>
        </div>
      )}
      <div className={`visionneuse-cadre ${calage ? "mode-calage" : ""}`} ref={conteneur}>
        {message && <div className="message-plan" role="status">{message}
          <button className="lien" onClick={() => setMessage("")} aria-label="Fermer">×</button></div>}
        {!selection && <p className="vide">Importez un PDF ou un IFC puis choisissez une vignette.</p>}
        {selection && (
          <Stage ref={stage} width={l} height={h} draggable={!calage} x={vue.x} y={vue.y} scaleX={vue.echelle} scaleY={vue.echelle}
            onWheel={zoomer} onClick={clicStage}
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
            {geo && versMonde && (
              <Layer>
                {visibles.murs && geo.murs.map((m) => (
                  <Line key={`m${m.id}`} points={plat(m.contour)} closed fill={estPdf ? "rgba(224, 83, 31, 0.35)" : "#555"}
                    opacity={0.85} listening={estPdf}
                    onMouseEnter={() => setSurvol(`${m.type} – ép. ${nombre(m.epaisseur)} m, long. ${nombre(m.longueur)} m`)}
                    onMouseLeave={() => setSurvol("")} />
                ))}
                {visibles.pieces && geo.pieces.map((p) => {
                  const actif = p.id === pieceActive;
                  const [cx, cy] = versMonde(p.centre[0], p.centre[1]);
                  return (
                    <Group key={`p${p.id}`} onClick={() => !calage && onPiece(actif ? null : p.id)}
                      onMouseEnter={() => setSurvol(`${p.numero} ${p.nom} – ${nombre(p.surface)} m², HSP ${nombre(p.hsp)} m (${p.hsp_source})${Object.values(p.alertes).length ? " ⚠ " + Object.values(p.alertes).map((a) => a.split(":").slice(1).join(":")).join(" ; ") : ""}`)}
                      onMouseLeave={() => setSurvol("")}>
                      <Line points={plat(p.contour)} closed fill={actif ? "rgba(255, 170, 0, 0.45)" : COULEURS_TYPE[p.type ?? ""] ?? "rgba(150,150,150,.3)"}
                        stroke={p.confiance === "vert" ? "#1d4f7a" : COULEURS_CONFIANCE[p.confiance]} strokeWidth={actif ? 3 : 1.5}
                        dash={p.confiance === "rouge" ? [8, 5] : undefined} strokeScaleEnabled={false} />
                      {!estPdf && <Text x={cx - 60} y={cy - 14} width={120} align="center" text={`${p.nom}\n${nombre(p.surface)} m²`}
                        fontSize={tailleTexte} fill="#1b1b1b" listening={false} />}
                    </Group>
                  );
                })}
                {visibles.baies && geo.ouvertures.map((o) => (
                  <Line key={`o${o.id}`} points={plat(o.contour)} closed fill={o.type === "porte" ? "#f4c77d" : "#8cc8ff"}
                    stroke={COULEURS_CONFIANCE[o.confiance]} strokeWidth={1} strokeScaleEnabled={false}
                    onMouseEnter={() => setSurvol(`${o.type === "porte" ? "Porte" : "Fenêtre"} ${o.nom} : ${nombre(o.largeur)} × ${nombre(o.hauteur)} m${o.allege ? `, allège ${nombre(o.allege)} m` : ""}${o.hauteur_source ? ` (hauteur : ${o.hauteur_source})` : ""}${o.indice ? ` – ${o.indice}` : ""}`)}
                    onMouseLeave={() => setSurvol("")} />
                ))}
              </Layer>
            )}
            {calage && calage.length > 0 && (
              <Layer listening={false}>
                {calage.map(([x, y], i) => <Circle key={i} x={x} y={y} radius={4 / vue.echelle} fill="#e0531f" />)}
              </Layer>
            )}
          </Stage>
        )}
      </div>
    </div>
  );
}
