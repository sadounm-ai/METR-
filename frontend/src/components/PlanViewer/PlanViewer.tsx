import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import Konva from "konva";
import { Group, Image as KImage, Layer, Line, Stage, Text } from "react-konva";
import { api, Geometries } from "../../api/client";
import { nombre } from "../../format";
import type { PageSelection } from "../../pages/ProjetPage";

const COULEURS_TYPE: Record<string, string> = { seche: "rgba(66, 133, 196, 0.28)", humide: "rgba(32, 160, 140, 0.32)" };
const COULEURS_CONFIANCE: Record<string, string> = { vert: "#2f8f4e", orange: "#d98a00", rouge: "#c62828" };
const MARGE = 40;

interface Props {
  selection: PageSelection | null;
  version: number;
  pieceActive: number | null;
  onPiece: (id: number | null) => void;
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

export default function PlanViewer({ selection, version, pieceActive, onPiece }: Props) {
  const conteneur = useRef<HTMLDivElement>(null);
  const stage = useRef<Konva.Stage>(null);
  const { l, h } = useTaille(conteneur);
  const [image, setImage] = useState<HTMLImageElement | null>(null);
  const [geo, setGeo] = useState<Geometries | null>(null);
  const [vue, setVue] = useState({ echelle: 1, x: 0, y: 0 });
  const [survol, setSurvol] = useState<string>("");
  const estIfc = selection?.fichier.type === "ifc";

  useEffect(() => {
    setImage(null); setGeo(null);
    if (!selection) return;
    if (estIfc) {
      api.geometries(selection.page.id).then(setGeo).catch(() => setGeo(null));
    } else {
      const img = new window.Image();
      img.onload = () => setImage(img);
      img.src = api.imagePage(selection.page.id, 2);
    }
  }, [selection, estIfc, version]);

  // Transformation mètres → pixels pour la maquette IFC (axe Y inversé : le nord en haut)
  const repere = useMemo(() => {
    if (!geo) return null;
    const pts = [...geo.pieces.flatMap((p) => p.contour), ...geo.murs.flatMap((m) => m.contour)];
    if (!pts.length) return null;
    const xs = pts.map((p) => p[0]), ys = pts.map((p) => p[1]);
    const [xmin, xmax, ymin, ymax] = [Math.min(...xs), Math.max(...xs), Math.min(...ys), Math.max(...ys)];
    const k = Math.min((l - 2 * MARGE) / (xmax - xmin || 1), (h - 2 * MARGE) / (ymax - ymin || 1));
    return { k, px: (x: number) => MARGE + (x - xmin) * k, py: (y: number) => MARGE + (ymax - y) * k };
  }, [geo, l, h]);

  // Recadrage : plan entier visible (à l'ouverture et sur demande)
  const recadrer = useCallback(() => {
    if (image) {
      const e = Math.min(l / image.width, h / image.height);
      setVue({ echelle: e, x: (l - image.width * e) / 2, y: (h - image.height * e) / 2 });
    } else setVue({ echelle: 1, x: 0, y: 0 });
  }, [image, l, h]);
  useEffect(() => { recadrer(); }, [recadrer, geo]);

  const zoomer = (ev: Konva.KonvaEventObject<WheelEvent>) => {
    ev.evt.preventDefault();
    const s = stage.current;
    const p = s?.getPointerPosition();
    if (!s || !p) return;
    const facteur = ev.evt.deltaY < 0 ? 1.15 : 1 / 1.15;
    const echelle = Math.min(Math.max(vue.echelle * facteur, 0.05), 60);
    const ancre = { x: (p.x - vue.x) / vue.echelle, y: (p.y - vue.y) / vue.echelle };
    setVue({ echelle, x: p.x - ancre.x * echelle, y: p.y - ancre.y * echelle });
  };

  const pleinEcran = () => {
    if (document.fullscreenElement) document.exitFullscreen();
    else conteneur.current?.parentElement?.requestFullscreen();
  };

  const plat = (contour: [number, number][]) => repere ? contour.flatMap(([x, y]) => [repere.px(x), repere.py(y)]) : [];

  return (
    <div className="visionneuse">
      <div className="visionneuse-outils">
        <button onClick={() => setVue((v) => ({ ...v, echelle: v.echelle * 1.25 }))} title="Zoom avant">＋</button>
        <button onClick={() => setVue((v) => ({ ...v, echelle: v.echelle / 1.25 }))} title="Zoom arrière">－</button>
        <button onClick={recadrer} title="Afficher le plan entier">⤢ Recadrer</button>
        <button onClick={pleinEcran} title="Plein écran">⛶ Plein écran</button>
        {estIfc && <span className="legende"><i className="pastille seche" /> sèche <i className="pastille humide" /> humide
          <i className="contour rouge" /> donnée supposée</span>}
        <span className="survol">{survol}</span>
      </div>
      <div className="visionneuse-cadre" ref={conteneur}>
        {!selection && <p className="vide">Importez un PDF ou un IFC puis choisissez une vignette.</p>}
        {selection && (
          <Stage ref={stage} width={l} height={h} draggable x={vue.x} y={vue.y} scaleX={vue.echelle} scaleY={vue.echelle}
            onWheel={zoomer} onDragEnd={(e) => e.target === e.target.getStage() && setVue((v) => ({ ...v, x: e.target.x(), y: e.target.y() }))}
            onClick={(e) => e.target === e.target.getStage() && onPiece(null)}>
            <Layer listening={false}>{image && <KImage image={image} />}</Layer>
            {geo && repere && (
              <Layer>
                {geo.murs.map((m) => <Line key={`m${m.id}`} points={plat(m.contour)} closed fill="#555" opacity={0.85} listening={false} />)}
                {geo.pieces.map((p) => {
                  const actif = p.id === pieceActive;
                  return (
                    <Group key={`p${p.id}`} onClick={() => onPiece(actif ? null : p.id)}
                      onMouseEnter={() => setSurvol(`${p.numero} ${p.nom} – ${nombre(p.surface)} m², HSP ${nombre(p.hsp)} m (${p.hsp_source})`)}
                      onMouseLeave={() => setSurvol("")}>
                      <Line points={plat(p.contour)} closed fill={actif ? "rgba(255, 170, 0, 0.45)" : COULEURS_TYPE[p.type ?? ""] ?? "rgba(150,150,150,.3)"}
                        stroke={p.confiance === "vert" ? "#1d4f7a" : COULEURS_CONFIANCE[p.confiance]} strokeWidth={actif ? 3 : 1.5}
                        dash={p.confiance === "rouge" ? [8, 5] : undefined} strokeScaleEnabled={false} />
                      <Text x={repere.px(p.centre[0]) - 60} y={repere.py(p.centre[1]) - 14} width={120} align="center"
                        text={`${p.nom}\n${nombre(p.surface)} m²`} fontSize={12} fill="#1b1b1b" listening={false} />
                    </Group>
                  );
                })}
                {geo.ouvertures.map((o) => (
                  <Line key={`o${o.id}`} points={plat(o.contour)} closed fill={o.type === "porte" ? "#f4e3c1" : "#cfe8ff"}
                    stroke={COULEURS_CONFIANCE[o.confiance]} strokeWidth={1} strokeScaleEnabled={false}
                    onMouseEnter={() => setSurvol(`${o.type === "porte" ? "Porte" : "Fenêtre"} ${o.nom} : ${nombre(o.largeur)} × ${nombre(o.hauteur)} m${o.allege ? `, allège ${nombre(o.allege)} m` : ""}`)}
                    onMouseLeave={() => setSurvol("")} />
                ))}
              </Layer>
            )}
          </Stage>
        )}
      </div>
    </div>
  );
}
