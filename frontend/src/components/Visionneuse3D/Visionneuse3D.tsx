import { useEffect, useMemo, useRef, useState } from "react";
import * as THREE from "three";
import { OrbitControls } from "three/examples/jsm/controls/OrbitControls.js";
import { Anneau, api, Ligne, Maquette3d } from "../../api/client";
import { nombre, unite } from "../../format";

type Choix = { genre: "piece" | "mur"; id: number; nom: string; lignes: number[] } | null;

const COULEURS = { seche: 0xcfe3d6, humide: 0xb9d5ea, mur: 0xd8d4cc, cloison: 0xe9c98f, porte: 0xa0522d, fenetre: 0x6fa8dc, choix: 0xe67e22 };

function forme(contour: Anneau, trous: Anneau[] = []): THREE.Shape {
  const s = new THREE.Shape(contour.map(([x, y]) => new THREE.Vector2(x, y)));
  trous.forEach((t) => s.holes.push(new THREE.Path(t.map(([x, y]) => new THREE.Vector2(x, y)))));
  return s;
}

function extrusion(contour: Anneau, z: number, hauteur: number, couleur: number, opacite = 1, trous: Anneau[] = []) {
  const g = new THREE.ExtrudeGeometry(forme(contour, trous), { depth: hauteur, bevelEnabled: false });
  const m = new THREE.MeshLambertMaterial({ color: couleur, transparent: opacite < 1, opacity: opacite });
  const mesh = new THREE.Mesh(g, m);
  mesh.position.z = z;
  const aretes = new THREE.LineSegments(new THREE.EdgesGeometry(g), new THREE.LineBasicMaterial({ color: 0x5a5a5a }));
  mesh.add(aretes);
  return mesh;
}

/** Visionneuse 3D légère (EF-63) : volumes extrudés depuis le métré ; un clic sélectionne la pièce ou le mur et
 * affiche ses lignes de métré. */
export default function Visionneuse3D({ projetId, version, lignes, onPiece }: {
  projetId: number; version: number; lignes: Ligne[]; onPiece: (id: number | null) => void;
}) {
  const conteneur = useRef<HTMLDivElement>(null);
  const [maquette, setMaquette] = useState<Maquette3d | null>(null);
  const [masques, setMasques] = useState<Set<number>>(new Set());
  const [choix, setChoix] = useState<Choix>(null);
  const [erreur, setErreur] = useState("");

  useEffect(() => { api.maquette3d(projetId).then(setMaquette).catch((e) => setErreur(e.message)); }, [projetId, version]);

  const parId = useMemo(() => new Map(lignes.map((l) => [l.id, l])), [lignes]);

  useEffect(() => {
    const div = conteneur.current;
    if (!div || !maquette || !maquette.niveaux.length) return;
    const largeur = div.clientWidth || 800, hauteur = div.clientHeight || 500;
    const scene = new THREE.Scene();
    scene.background = new THREE.Color(0xf4f5f2);
    const camera = new THREE.PerspectiveCamera(45, largeur / hauteur, 0.1, 2000);
    camera.up.set(0, 0, 1);
    const rendu = new THREE.WebGLRenderer({ antialias: true, preserveDrawingBuffer: true });
    rendu.setPixelRatio(window.devicePixelRatio);
    rendu.setSize(largeur, hauteur);
    div.appendChild(rendu.domElement);
    scene.add(new THREE.AmbientLight(0xffffff, 0.75));
    const soleil = new THREE.DirectionalLight(0xffffff, 0.9);
    soleil.position.set(30, -40, 60);
    scene.add(soleil);

    const altitude = new Map(maquette.niveaux.map((n) => [n.page_id, n.altitude]));
    const cliquables: THREE.Mesh[] = [];
    const visible = (page: number) => altitude.has(page) && !masques.has(page);
    for (const p of maquette.pieces.filter((x) => visible(x.page_id))) {
      const dalle = extrusion(p.contour, altitude.get(p.page_id)!, 0.05, p.type === "humide" ? COULEURS.humide : COULEURS.seche, 1, p.trous);
      dalle.userData = { genre: "piece", id: p.id, nom: `${p.numero} ${p.nom}`.trim(), lignes: p.lignes };
      scene.add(dalle); cliquables.push(dalle);
    }
    for (const m of maquette.murs.filter((x) => visible(x.page_id))) {
      const couleur = m.lignes.length ? COULEURS.cloison : COULEURS.mur;
      const mur = extrusion(m.contour, altitude.get(m.page_id)!, m.hauteur, couleur, 0.92);
      mur.userData = { genre: "mur", id: m.id, nom: `${m.nom} (${m.type})`, lignes: m.lignes };
      scene.add(mur); cliquables.push(mur);
    }
    for (const o of maquette.ouvertures.filter((x) => visible(x.page_id) && x.hauteur)) {
      const baie = extrusion(o.contour, altitude.get(o.page_id)! + o.allege, o.hauteur!, o.type === "porte" ? COULEURS.porte : COULEURS.fenetre, 0.75);
      scene.add(baie);
    }
    // cadrage
    const boite = new THREE.Box3().setFromObject(scene);
    const centre = boite.getCenter(new THREE.Vector3());
    const taille = boite.getSize(new THREE.Vector3()).length() || 10;
    camera.position.set(centre.x - taille * 0.55, centre.y - taille * 0.75, centre.z + taille * 0.65);
    const controles = new OrbitControls(camera, rendu.domElement);
    controles.target.copy(centre);
    controles.update();

    // sélection au clic (un glisser de la souris = rotation, pas une sélection)
    const rayon = new THREE.Raycaster();
    let depart: [number, number] | null = null;
    let surligne: THREE.Mesh | null = null;
    const bas = (e: PointerEvent) => { depart = [e.clientX, e.clientY]; };
    const haut = (e: PointerEvent) => {
      if (!depart || Math.hypot(e.clientX - depart[0], e.clientY - depart[1]) > 4) return;
      const r = rendu.domElement.getBoundingClientRect();
      rayon.setFromCamera(new THREE.Vector2(((e.clientX - r.left) / r.width) * 2 - 1, -((e.clientY - r.top) / r.height) * 2 + 1), camera);
      const touche = rayon.intersectObjects(cliquables, false)[0]?.object as THREE.Mesh | undefined;
      if (surligne) (surligne.material as THREE.MeshLambertMaterial).emissive.setHex(0x000000);
      surligne = touche ?? null;
      if (touche) {
        (touche.material as THREE.MeshLambertMaterial).emissive.setHex(0x7a3d00);
        setChoix(touche.userData as Choix);
        onPiece(touche.userData.genre === "piece" ? touche.userData.id : null);
      } else { setChoix(null); }
    };
    rendu.domElement.addEventListener("pointerdown", bas);
    rendu.domElement.addEventListener("pointerup", haut);

    let anime = true;
    const boucle = () => { if (!anime) return; controles.update(); rendu.render(scene, camera); requestAnimationFrame(boucle); };
    boucle();
    const redim = () => {
      const l = div.clientWidth, h = div.clientHeight;
      if (!l || !h) return;
      camera.aspect = l / h; camera.updateProjectionMatrix(); rendu.setSize(l, h);
    };
    const obs = new ResizeObserver(redim);
    obs.observe(div);
    return () => {
      anime = false; obs.disconnect(); controles.dispose();
      rendu.domElement.removeEventListener("pointerdown", bas);
      rendu.domElement.removeEventListener("pointerup", haut);
      scene.traverse((o) => {
        const m = o as THREE.Mesh;
        m.geometry?.dispose();
        const mat = m.material as THREE.Material | THREE.Material[] | undefined;
        (Array.isArray(mat) ? mat : mat ? [mat] : []).forEach((x) => x.dispose());
      });
      rendu.dispose(); div.removeChild(rendu.domElement);
    };
  }, [maquette, masques]); // eslint-disable-line react-hooks/exhaustive-deps

  if (erreur) return <p className="erreur">{erreur}</p>;
  if (maquette && !maquette.niveaux.length) return <p className="vide">Aucune géométrie à afficher : importez un plan ou une maquette IFC.</p>;
  const lignesChoix = (choix?.lignes ?? []).map((i) => parId.get(i)).filter((l): l is Ligne => !!l);
  return (
    <div className="visionneuse-3d">
      <div className="barre-3d">
        {maquette?.niveaux.map((n) => (
          <label key={n.page_id}><input type="checkbox" checked={!masques.has(n.page_id)}
            onChange={() => setMasques((m) => { const x = new Set(m); if (x.has(n.page_id)) x.delete(n.page_id); else x.add(n.page_id); return x; })} />{n.libelle}</label>
        ))}
        <span className="legende-3d"><i style={{ background: "#cfe3d6" }} />pièce sèche <i style={{ background: "#b9d5ea" }} />pièce humide <i style={{ background: "#e9c98f" }} />cloison métrée <i style={{ background: "#d8d4cc" }} />mur</span>
        <span className="meta">Glisser : tourner · molette : zoom · clic : sélectionner</span>
      </div>
      <div className="scene-3d" ref={conteneur} data-testid="scene-3d" />
      {choix && (
        <div className="panneau-3d">
          <div className="inspecteur-titre"><strong>{choix.genre === "piece" ? "Pièce" : "Mur"} {choix.nom}</strong>
            <button className="lien" onClick={() => { setChoix(null); onPiece(null); }} aria-label="Fermer">×</button></div>
          {lignesChoix.length ? (
            <table className="tableau compact"><tbody>
              {lignesChoix.map((l) => (
                <tr key={l.id} title={l.formule_detail}><td>{l.ouvrage}</td><td className="num">{nombre(l.quantite)} {unite(l.unite)}</td></tr>
              ))}
            </tbody></table>
          ) : <p className="meta">Aucune ligne de métré pour ce volume (lot non retenu ou métré non lancé).</p>}
        </div>
      )}
    </div>
  );
}
