import type { HistData, LiveData, LogGame, ModelData, Sheet, Universe } from "./types";
import { REGIONALS } from "./format";
import { matchup } from "./bracket";

export const HIST_SEASONS = [2026, 2025, 2024, 2023, 2022];
const QUAD: Record<number, [number, number, number]> = { 1: [30, 50, 75], 2: [75, 100, 135], 3: [160, 200, 240] };
const Q1A: [number, number, number] = [15, 25, 40];

export function quadOf(rank: number, loc: "H" | "N" | "A"): 1 | 2 | 3 | 4 {
  const c = loc === "H" ? 0 : loc === "N" ? 1 : 2;
  if (rank <= QUAD[1]![c]) return 1;
  if (rank <= QUAD[2]![c]) return 2;
  if (rank <= QUAD[3]![c]) return 3;
  return 4;
}
const isQ1a = (rank: number, loc: "H" | "N" | "A") => rank <= Q1A[loc === "H" ? 0 : loc === "N" ? 1 : 2];

const base = () => import.meta.env.BASE_URL;
const cache = new Map<string, Promise<unknown>>();
export function loadJson<T>(name: string): Promise<T> {
  if (!cache.has(name)) {
    cache.set(name, fetch(`${base()}data/${name}`, { cache: "no-cache" }).then((r) => (r.ok ? r.json() : Promise.reject(new Error(`${name}: HTTP ${r.status}`)))));
  }
  return cache.get(name) as Promise<T>;
}
export const loadLive = (season: number) => loadJson<LiveData>(`cbb_${season}.json`);
export const loadModel = () => loadJson<ModelData>("cbb_model.json");
export const loadHist = (season: number) => loadJson<HistData>(`cbb_hist_${season}.json`);

export const espnLogo = (id: string | null | undefined) =>
  id ? `https://a.espncdn.com/i/teamlogos/ncaa/500/${id}.png` : null;

/** Live season as a Universe. `mode` picks which résumé (today vs projected) the model scores use. */
export function liveUniverse(d: LiveData, mode: "projected" | "today"): Universe {
  const teams: Sheet[] = d.teams.map((t) => (mode === "projected" ? { ...t, espn: t.id, sel: t.proj.sel, seed: t.proj.seed, z: t.proj.z } : { ...t, espn: t.id }));
  const byId = new Map(teams.map((t) => [t.id, t]));
  const rank = new Map(d.teams.map((t) => [t.id, t.net]));
  const games = d.games;
  const log = (id: string): LogGame[] => {
    const me = byId.get(id)!;
    return games.filter((g) => g.h === id || g.a === id).map((g) => {
      const home = g.h === id;
      const opp = home ? g.a : g.h;
      const loc: "H" | "A" | "N" = g.n ? "N" : home ? "H" : "A";
      const r = rank.get(opp);
      const pf = home ? g.hs : g.as;
      const pa = home ? g.as : g.hs;
      const o = byId.get(opp);
      let winProb: number | undefined;
      if (!g.done && o) winProb = matchup(me, o, d.sd, loc === "H" ? d.hca : loc === "A" ? -d.hca : 0).p;
      return {
        gid: g.id, date: g.d, opp: o ? opp : null, oppName: o?.name ?? (home ? g.an : g.hn), loc, pf, pa, done: g.done,
        win: g.done && pf != null && pa != null ? pf > pa : null,
        quad: r ? quadOf(r, loc) : null, q1a: r ? isQ1a(r, loc) : false, conf: g.c, note: g.note, winProb,
      };
    });
  };
  const autos = mode === "projected" ? d.projected.autos : d.today.autos;
  const order = mode === "projected" ? d.projected.order : d.today.order;
  return {
    season: d.season, label: `${d.season - 1}-${String(d.season).slice(2)} (live)`, live: true,
    format: d.format, regions: REGIONALS.map((r) => r.region), hca: d.hca, sd: d.sd,
    teams, byId, autos, autosFixed: false, modelOrder: order, log, actual: null,
  };
}

/** A past season: résumés as of Selection Sunday, plus what the committee actually did. */
export function histUniverse(h: HistData, live: LiveData | null): Universe {
  const stateOf = new Map(live?.teams.map((t) => [t.id, t.state]) ?? []);
  const teams: Sheet[] = h.teams.map((t) => ({
    ...t, logo: t.espn ? `https://a.espncdn.com/i/teamlogos/ncaa/500/${t.espn}.png` : null,
    state: t.espn ? stateOf.get(t.espn) ?? null : null,
  }));
  const byId = new Map<string, Sheet>(teams.map((t) => [t.id, t]));
  const rank = new Map(teams.map((t) => [t.id, t.net]));
  const log = (id: string): LogGame[] =>
    h.games.filter((g) => g.h === id || g.a === id).map((g) => {
      const home = g.h === id;
      const opp = home ? g.a : g.h;
      const loc: "H" | "A" | "N" = g.n ? "N" : home ? "H" : "A";
      const r = rank.get(opp) ?? 300;
      const pf = home ? g.hs : g.as, pa = home ? g.as : g.hs;
      const day = new Date(Date.UTC(h.season - 1, 10, 1) + g.d * 864e5);
      return {
        date: day.toISOString(), opp: byId.has(opp) ? opp : null, oppName: byId.get(opp)?.name ?? "(NET 175+)",
        loc, pf, pa, done: true, win: pf > pa, quad: quadOf(r, loc), q1a: isQ1a(r, loc), conf: g.c,
      };
    });
  const act = h.teams.filter((t) => t.actual);
  return {
    season: h.season, label: `${h.season - 1}-${String(h.season).slice(2)}`, live: false,
    format: h.format, regions: h.regions, hca: h.hca, sd: h.sd, teams, byId,
    autos: h.autos, autosFixed: true, modelOrder: h.model.order, log,
    actual: {
      seeds: new Map(act.map((t) => [t.id, t.actual!.seed])),
      regions: new Map(act.map((t) => [t.id, t.actual!.region])),
      playin: new Set(act.filter((t) => t.actual!.playin).map((t) => t.id)),
      autos: new Set(act.filter((t) => t.actual!.auto).map((t) => t.id)),
      wins: new Map(act.map((t) => [t.id, t.actual!.wins])),
      hasResults: h.hasResults,
    },
  };
}

export const stateOfFn = (u: Universe) => (id: string) => u.byId.get(id)?.state ?? null;
