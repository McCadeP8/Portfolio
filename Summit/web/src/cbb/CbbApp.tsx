import { useCallback, useEffect, useState } from "react";
import { histUniverse, liveUniverse, loadHist, loadLive, loadModel } from "./data";
import type { HistData, LiveData, ModelData, Universe } from "./types";
import { BracketologyTab } from "./tabs/BracketologyTab";
import { SheetsTab } from "./tabs/SheetsTab";
import { CompareTab } from "./tabs/CompareTab";
import { BuilderTab } from "./tabs/BuilderTab";
import { ModelTab } from "./tabs/ModelTab";
import { ConferencesTab } from "./tabs/ConferencesTab";
import { ScheduleTab } from "./tabs/ScheduleTab";
import { SELECTION_SUNDAY } from "./format";
import "./cbb.css";

export const LIVE_SEASON = 2027;

const TABS = [
  { id: "bracketology", label: "Bracketology" },
  { id: "sheets", label: "Team Sheets" },
  { id: "conferences", label: "Conferences" },
  { id: "schedule", label: "Schedule" },
  { id: "compare", label: "Compare Résumés" },
  { id: "lab", label: "Bracket Lab" },
  { id: "model", label: "The Model" },
] as const;
type TabId = (typeof TABS)[number]["id"];

const tabFromHash = (): TabId => {
  const h = window.location.hash.slice(1).replace(/^cbb\/?/, "").split("?")[0];
  return (TABS.find((t) => t.id === h)?.id ?? "bracketology") as TabId;
};

/** Season key: "live" or a past season year as a string. */
export type SeasonKey = "live" | `${number}`;

export interface Ctx {
  live: LiveData;
  model: ModelData;
  compare: string[];
  toggleCompare: (id: string) => void;
  setCompare: (ids: string[]) => void;
  /** universe for a season key (live uses the projected résumé) */
  universe: (k: SeasonKey) => Universe | null;
  ensure: (k: SeasonKey) => void;
  go: (tab: TabId, query?: string) => void;
}

export default function CbbApp() {
  const [live, setLive] = useState<LiveData | null>(null);
  const [model, setModel] = useState<ModelData | null>(null);
  const [hist, setHist] = useState<Record<number, HistData>>({});
  const [error, setError] = useState<string | null>(null);
  const [tab, setTab] = useState<TabId>(tabFromHash);
  const [compare, setCompareState] = useState<string[]>(() => {
    try { return JSON.parse(localStorage.getItem("summit-cbb-compare") ?? "[]"); } catch { return []; }
  });
  const [uCache] = useState(() => new Map<string, Universe>());

  useEffect(() => {
    Promise.all([loadLive(LIVE_SEASON), loadModel()]).then(([l, m]) => { setLive(l); setModel(m); }).catch((e: Error) => setError(e.message));
    const on = () => setTab(tabFromHash());
    window.addEventListener("hashchange", on);
    return () => window.removeEventListener("hashchange", on);
  }, []);

  const setCompare = useCallback((ids: string[]) => {
    setCompareState(ids);
    localStorage.setItem("summit-cbb-compare", JSON.stringify(ids));
  }, []);
  const toggleCompare = useCallback((id: string) => {
    setCompareState((cur) => {
      const next = cur.includes(id) ? cur.filter((x) => x !== id) : [...cur, id].slice(-4);
      localStorage.setItem("summit-cbb-compare", JSON.stringify(next));
      return next;
    });
  }, []);

  const ensure = useCallback((k: SeasonKey) => {
    if (k === "live") return;
    const s = Number(k);
    if (hist[s]) return;
    loadHist(s).then((h) => setHist((cur) => ({ ...cur, [s]: h }))).catch((e: Error) => setError(e.message));
  }, [hist]);

  const universe = useCallback((k: SeasonKey): Universe | null => {
    if (!live) return null;
    if (uCache.has(k)) return uCache.get(k)!;
    let u: Universe | null = null;
    if (k === "live") u = liveUniverse(live, "projected");
    else if (hist[Number(k)]) u = histUniverse(hist[Number(k)]!, live);
    if (u) uCache.set(k, u);
    return u;
  }, [live, hist, uCache]);

  const go = useCallback((t: TabId, q?: string) => { window.location.hash = `cbb/${t}${q ? `?${q}` : ""}`; }, []);

  const ctx: Ctx | null = live && model ? { live, model, compare, toggleCompare, setCompare, universe, ensure, go } : null;

  return (
    <>
      <header className="masthead">
        <div className="kicker">Men's College Basketball · {LIVE_SEASON - 1}-{String(LIVE_SEASON).slice(2)} · The first 76-team field</div>
        <h1>Summit Bracketology</h1>
        <p className="tagline">
          Team sheets, advanced stats and a committee model trained on how the last five brackets actually came
          together. Build your own 76-team bracket, then find out how you'd grade as a bracketologist.
        </p>
        {live && (
          <p className="meta">
            365 D-I teams · {live.gamesPlayed.toLocaleString()} D-I games played, {live.gamesLeft.toLocaleString()} to go ·
            Selection Sunday {SELECTION_SUNDAY} · data updated {live.updated.replace("T", " ")}
          </p>
        )}
      </header>

      <nav className="tabs">
        {TABS.map((t) => (
          <a key={t.id} href={`#cbb/${t.id}`} className={tab === t.id ? "on" : ""}>
            {t.label}{t.id === "compare" && compare.length > 0 && <span className="tab-count">{compare.length}</span>}
          </a>
        ))}
      </nav>

      {error && <p className="error">Couldn't load data: {error}</p>}
      {!error && !ctx && <p className="meta">Loading…</p>}
      {ctx && (
        <main>
          {tab === "bracketology" && <BracketologyTab ctx={ctx} />}
          {tab === "sheets" && <SheetsTab ctx={ctx} />}
          {tab === "conferences" && <ConferencesTab ctx={ctx} />}
          {tab === "schedule" && <ScheduleTab ctx={ctx} />}
          {tab === "compare" && <CompareTab ctx={ctx} />}
          {tab === "lab" && <BuilderTab ctx={ctx} />}
          {tab === "model" && <ModelTab ctx={ctx} />}
        </main>
      )}
    </>
  );
}
