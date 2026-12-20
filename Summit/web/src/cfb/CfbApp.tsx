import { formatFor } from "./playoff";
import { useCallback, useEffect, useState } from "react";
import { histUniverse, liveUniverse, loadHist, loadLive, loadModel } from "./data";
import type { HistData, LiveData, ModelData, Universe } from "./types";
import { PlayoffTab } from "./tabs/PlayoffTab";
import { SheetsTab } from "./tabs/SheetsTab";
import { CompareTab } from "./tabs/CompareTab";
import { LabTab } from "./tabs/LabTab";
import { ModelTab } from "./tabs/ModelTab";
import { ConferencesTab } from "./tabs/ConferencesTab";
import { ScheduleTab } from "./tabs/ScheduleTab";
import "../cbb/cbb.css";
import "./cfb.css";

export const LIVE_SEASON = 2026;
export const LIVE_FMT = formatFor(LIVE_SEASON).teams;

const TABS = [
  { id: "playoff", label: "Playoff Projection" },
  { id: "sheets", label: "Team Résumés" },
  { id: "conferences", label: "Conferences" },
  { id: "schedule", label: "Schedule" },
  { id: "compare", label: "Compare Résumés" },
  { id: "lab", label: "Committee Lab" },
  { id: "model", label: "The Model" },
] as const;
export type TabId = (typeof TABS)[number]["id"];

const tabFromHash = (): TabId => {
  const h = window.location.hash.slice(1).replace(/^cfb\/?/, "").split("?")[0];
  return (TABS.find((t) => t.id === h)?.id ?? "playoff") as TabId;
};

export type SeasonKey = "live" | `${number}`;

export interface Ctx {
  live: LiveData;
  model: ModelData;
  compare: string[];
  toggleCompare: (id: string) => void;
  setCompare: (ids: string[]) => void;
  universe: (k: SeasonKey) => Universe | null;
  ensure: (k: SeasonKey) => void;
  weeks: (k: SeasonKey) => number[];
}

const CKEY = "summit-cfb-compare";

export default function CfbApp() {
  const [live, setLive] = useState<LiveData | null>(null);
  const [model, setModel] = useState<ModelData | null>(null);
  const [hist, setHist] = useState<Record<number, HistData>>({});
  const [error, setError] = useState<string | null>(null);
  const [tab, setTab] = useState<TabId>(tabFromHash);
  const [compare, setCompareState] = useState<string[]>(() => {
    try { return JSON.parse(localStorage.getItem(CKEY) ?? "[]"); } catch { return []; }
  });
  const [uCache] = useState(() => new Map<string, Universe>());

  useEffect(() => {
    Promise.all([loadLive(LIVE_SEASON), loadModel()]).then(([l, m]) => { setLive(l); setModel(m); }).catch((e: Error) => setError(e.message));
    const on = () => setTab(tabFromHash());
    window.addEventListener("hashchange", on);
    return () => window.removeEventListener("hashchange", on);
  }, []);

  const setCompare = useCallback((ids: string[]) => { setCompareState(ids); localStorage.setItem(CKEY, JSON.stringify(ids)); }, []);
  const toggleCompare = useCallback((id: string) => {
    setCompareState((cur) => {
      const next = cur.includes(id) ? cur.filter((x) => x !== id) : [...cur, id].slice(-4);
      localStorage.setItem(CKEY, JSON.stringify(next));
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
    else if (hist[Number(k)]) u = histUniverse(hist[Number(k)]!);
    if (u) uCache.set(k, u);
    return u;
  }, [live, hist, uCache]);

  const weeks = useCallback((k: SeasonKey) => (k === "live" ? live?.weeks : hist[Number(k)]?.weeks) ?? [], [live, hist]);

  const ctx: Ctx | null = live && model ? { live, model, compare, toggleCompare, setCompare, universe, ensure, weeks } : null;
  const selDate = live?.selection ? new Date(live.selection).toLocaleDateString("en-US", { weekday: "short", month: "short", day: "numeric" }) : null;

  return (
    <>
      <header className="masthead">
        <div className="kicker">College Football · {LIVE_SEASON} season · The {LIVE_FMT}-team playoff</div>
        <h1>Summit Playoff Committee</h1>
        <p className="tagline">
          Résumés, advanced stats and a committee model trained on how the last five College Football Playoff rankings actually
          came together. Rank your own top 25, build the {LIVE_FMT}-team bracket, then find out how you'd grade as a committee member.
        </p>
        {live && (
          <p className="meta">
            {live.teams.length} FBS teams · {live.gamesPlayed.toLocaleString()} games before selection{live.gamesLeft ? `, ${live.gamesLeft} to go` : ""} ·
            {live.selected ? ` Field announced ${selDate}` : " Selection Day: first Sunday of December"} · data updated {live.updated.replace("T", " ")}
          </p>
        )}
      </header>

      <nav className="tabs">
        {TABS.map((t) => (
          <a key={t.id} href={`#cfb/${t.id}`} className={tab === t.id ? "on" : ""}>
            {t.label}{t.id === "compare" && compare.length > 0 && <span className="tab-count">{compare.length}</span>}
          </a>
        ))}
      </nav>

      {error && <p className="error">Couldn't load data: {error}</p>}
      {!error && !ctx && <p className="meta">Loading…</p>}
      {ctx && (
        <main>
          {tab === "playoff" && <PlayoffTab ctx={ctx} />}
          {tab === "sheets" && <SheetsTab ctx={ctx} />}
          {tab === "conferences" && <ConferencesTab ctx={ctx} />}
          {tab === "schedule" && <ScheduleTab ctx={ctx} />}
          {tab === "compare" && <CompareTab ctx={ctx} />}
          {tab === "lab" && <LabTab ctx={ctx} />}
          {tab === "model" && <ModelTab ctx={ctx} />}
        </main>
      )}
    </>
  );
}
