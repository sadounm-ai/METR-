import { useEffect, useState } from "react";
import ProjetsPage from "./pages/ProjetsPage";
import ProjetPage from "./pages/ProjetPage";

// Navigation minimale par l'ancre de l'URL : #/ (projets) ou #/projets/12
function lireRoute(): number | null {
  const m = window.location.hash.match(/^#\/projets\/(\d+)/);
  return m ? Number(m[1]) : null;
}

export default function App() {
  const [projetId, setProjetId] = useState<number | null>(lireRoute());
  useEffect(() => {
    const maj = () => setProjetId(lireRoute());
    window.addEventListener("hashchange", maj);
    return () => window.removeEventListener("hashchange", maj);
  }, []);
  const ouvrir = (id: number | null) => { window.location.hash = id ? `/projets/${id}` : "/"; };

  return (
    <div className="app">
      <header className="entete">
        <button className="marque" onClick={() => ouvrir(null)} title="Retour aux projets">
          <span className="logo" aria-hidden>▦</span> MétréLocal
        </button>
        <span className="sous-titre">Métré bâtiment sur votre poste</span>
      </header>
      {projetId ? <ProjetPage projetId={projetId} onRetour={() => ouvrir(null)} /> : <ProjetsPage onOuvrir={ouvrir} />}
    </div>
  );
}
