import { FORMAT_12, formatFor } from "./playoff";
import type { HistData, LiveData, LogGame, ModelData, Sheet, Universe } from "./types";
import { loadJson } from "../cbb/data";
import { matchup } from "./playoff";

export const HIST_SEASONS = [2025, 2024, 2023, 2022, 2021];
const QUAD: Record<number, [number, number, number]> = { 1: [12, 18, 28], 2: [28, 37, 50], 3: [60, 75, 90] };

export function quadOf(rank: number | undefined, loc: "H" | "N" | "A"): 1 | 2 | 3 | 4 {
  if (rank == null) return 4; // FCS
  const c = loc === "H" ? 0 : loc === "N" ? 1 : 2;
  if (rank <= QUAD[1]![c]) return 1;
  if (rank <= QUAD[2]![c]) return 2;
  if (rank <= QUAD[3]![c]) return 3;
  return 4;
}

export const loadLive = (season: number) => loadJson<LiveData>(`cfb_${season}.json`);
export const loadModel = () => loadJson<ModelData>("cfb_model.json");
export const loadHist = (season: number) => loadJson<HistData>(`cfb_hist_${season}.json`);

function h2hFrom(games: { h: string; a: string; hs: number | null; as: number | null }[]) {
  const m = new Map<string, number>();
  for (const g of games) {
    if (g.hs == null || g.as == null) continue;
    const hw = g.hs > g.as ? 1 : -1;
    m.set(`${g.h}|${g.a}`, (m.get(`${g.h}|${g.a}`) ?? 0) + hw);
    m.set(`${g.a}|${g.h}`, (m.get(`${g.a}|${g.h}`) ?? 0) - hw);
  }
  return (a: string, b: string) => m.get(`${a}|${b}`) ?? 0;
}

function actualFrom(teams: Sheet[], hasResults: boolean, twelve: boolean): Universe["actual"] {
  const seeded = teams.filter((t) => t.actual);
  if (!seeded.length) return null;
  return {
    final: new Map(teams.filter((t) => t.cfp).map((t) => [t.id, t.cfp!])),
    seeds: new Map(seeded.map((t) => [t.id, t.actual!.seed])),
    field: [...seeded].sort((a, b) => a.actual!.seed - b.actual!.seed).map((t) => t.id),
    wins: hasResults ? new Map(seeded.map((t) => [t.id, t.actual!.wins ?? 0])) : null,
    hasResults, twelve,
  };
}

/** The live season as a Universe. `mode` picks today's résumé or the projected one. */
export function liveUniverse(d: LiveData, mode: "projected" | "today"): Universe {
  const proj = mode === "projected" && d.sims > 0;
  const teams: Sheet[] = d.teams.map((t) => (proj ? { ...t, espn: t.id, score: t.proj.score, z: t.proj.z } : { ...t, espn: t.id }));
  const byId = new Map(teams.map((t) => [t.id, t]));
  const cut = d.selection;
  const log = (id: string): LogGame[] => {
    const me = byId.get(id)!;
    return d.games.filter((g) => g.h === id || g.a === id).map((g) => {
      const home = g.h === id;
      const opp = home ? g.a : g.h;
      const loc: "H" | "A" | "N" = g.n ? "N" : home ? "H" : "A";
      const o = byId.get(opp);
      const pf = home ? g.hs : g.as, pa = home ? g.as : g.hs;
      let winProb: number | undefined;
      if (!g.done && o) winProb = matchup(me, o, d.sd, loc === "H" ? d.hca : loc === "A" ? -d.hca : 0).p;
      return {
        gid: g.id, date: g.d, opp: o ? opp : null, oppName: o?.name ?? (home ? g.an : g.hn), loc, pf, pa, done: g.done,
        win: g.done && pf != null && pa != null ? pf > pa : null, quad: quadOf(o?.idx, loc), conf: g.c,
        post: g.post || (!!cut && g.d > cut), note: g.note, winProb,
      };
    });
  };
  const pick = proj ? d.projected : d.today;
  return {
    season: d.season, label: `${d.season} (live)`, live: true, rules: "2025", fmt: d.format ?? formatFor(d.season), hca: d.hca, sd: d.sd, fcs: d.fcs,
    teams, byId, champs: pick.champs, champsFixed: Object.keys(d.champs).length >= 9,
    modelOrder: pick.order, modelField: pick.field, sites: d.sites, log,
    h2h: h2hFrom(d.games.filter((g) => g.done && !g.post && (!cut || g.d <= cut))),
    actual: d.selected ? actualFrom(teams, d.hasResults, true) : null,
  };
}

/** A past season on selection day, plus what the committee actually did. */
export function histUniverse(h: HistData): Universe {
  const teams: Sheet[] = h.teams.map((t) => ({ ...t, espn: t.id }));
  const byId = new Map(teams.map((t) => [t.id, t]));
  const log = (id: string): LogGame[] =>
    h.games.filter((g) => g.h === id || g.a === id).map((g) => {
      const home = g.h === id;
      const opp = home ? g.a : g.h;
      const loc: "H" | "A" | "N" = g.n ? "N" : home ? "H" : "A";
      const pf = home ? g.hs : g.as, pa = home ? g.as : g.hs;
      const o = byId.get(opp);
      return { date: g.d, opp: o ? opp : null, oppName: o?.name ?? "FCS opponent", loc, pf, pa, done: true, win: pf > pa, quad: quadOf(o?.idx, loc), conf: g.c };
    });
  return {
    season: h.season, label: String(h.season), live: false, rules: h.rules, fmt: FORMAT_12, hca: h.hca, sd: h.sd, fcs: -20,
    teams, byId, champs: h.champs, champsFixed: true, modelOrder: h.model.order, modelField: h.model.field,
    sites: h.sites, log, h2h: h2hFrom(h.games), actual: actualFrom(teams, h.hasResults, h.twelve),
  };
}
