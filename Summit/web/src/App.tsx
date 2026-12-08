import { useEffect, useMemo, useState } from "react";
import { rateSeason } from "./engine/rating";
import type { SeasonData } from "./engine/types";
import { RankingsTab } from "./tabs/RankingsTab";
import { ConferencesTab } from "./tabs/ConferencesTab";
import { BracketTab } from "./tabs/BracketTab";
import { ProjectedTab } from "./tabs/ProjectedTab";
import { ClimbTab } from "./tabs/ClimbTab";
import { CustomTab } from "./tabs/CustomTab";

const SEASON = 2026;

const TABS = [
  { id: "rankings", label: "Current Rankings" },
  { id: "conferences", label: "Conference Rankings" },
  { id: "bracket", label: "Current Bracket" },
  { id: "projected", label: "Projected Rankings" },
  { id: "climb", label: "The Climb" },
  { id: "custom", label: "Custom Rankings" },
] as const;
type TabId = (typeof TABS)[number]["id"];

const tabFromHash = (): TabId => {
  const h = window.location.hash.slice(1);
  return (TABS.find((t) => t.id === h)?.id ?? "rankings") as TabId;
};

export default function App() {
  const [data, setData] = useState<SeasonData | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [tab, setTab] = useState<TabId>(tabFromHash);

  useEffect(() => {
    fetch(`${import.meta.env.BASE_URL}data/cfb_${SEASON}.json`)
      .then((r) => (r.ok ? r.json() : Promise.reject(new Error(`HTTP ${r.status}`))))
      .then(setData)
      .catch((e: Error) => setError(e.message));
    const onHash = () => setTab(tabFromHash());
    window.addEventListener("hashchange", onHash);
    return () => window.removeEventListener("hashchange", onHash);
  }, []);

  const result = useMemo(() => (data ? rateSeason(data) : null), [data]);

  const played = data?.games.filter((g) => g.done).length ?? 0;

  return (
    <div className="page">
      <header className="masthead">
        <div className="kicker">College Football · {SEASON} Season</div>
        <h1>Summit Résumé Rankings</h1>
        <p className="tagline">
          A backward-looking ranking of what each team has <b>accomplished</b> so far: who they beat,
          where and by how much. It says nothing about how good a team is or will be going forward.
        </p>
        {data && result && (
          <p className="meta">
            {result.teams.length} FBS teams · {played} games · data updated {data.updated.replace("T", " ")}
          </p>
        )}
      </header>

      <nav className="tabs">
        {TABS.map((t) => (
          <a key={t.id} href={`#${t.id}`} className={tab === t.id ? "on" : ""}>{t.label}</a>
        ))}
      </nav>

      {error && <p className="error">Couldn't load data: {error}</p>}
      {!error && (!data || !result) && <p className="meta">Loading…</p>}
      {data && result && (
        <main>
          {tab === "rankings" && <RankingsTab data={data} result={result} />}
          {tab === "conferences" && <ConferencesTab result={result} />}
          {tab === "bracket" && <BracketTab data={data} result={result} />}
          {tab === "projected" && <ProjectedTab data={data} result={result} />}
          {tab === "climb" && <ClimbTab data={data} result={result} />}
          {tab === "custom" && <CustomTab data={data} result={result} />}
        </main>
      )}

      <footer>
        <h3>How the rating works (v0.2)</h3>
        <p>
          <b>Power</b> grades every game: a win bonus plus a margin bonus that shrinks as the margin
          grows, adjusted for home field, solved across all games at once so conference strength
          comes only from non-conference results. Every team and conference starts equal.
        </p>
        <p>
          <b>Résumé</b> adds what you accomplished: big credit for wins over top teams (graded against
          the final ranking), a flat cost for every loss, and a bigger cost for losing to a weak
          team. Weights were fit to a hand-made top 14. Ratings are scaled so the best FBS team is 100
          and the worst is 0. FCS opponents count as one team. Spreads are ignored.
        </p>
      </footer>
    </div>
  );
}
