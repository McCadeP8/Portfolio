/**
 * Custom rankings: build-your-own formula.
 *
 * Two layers of knobs:
 *  1. HOW GAMES ARE GRADED — margin cap, diminishing returns, win bonus, home edge, recency,
 *     whether FCS games count. These shape the "power" ingredient and every per-game count.
 *  2. INGREDIENTS — each is a per-team stat (win %, power, SOS, quality wins, bad losses, …).
 *     Continuous stats are converted to z-scores across FBS so a weight of 5 on any of them
 *     means the same "pull". Yes/no stats (unbeaten, conference champ) count as 1 standard unit.
 *
 * score = Σ weight × normalized ingredient, rescaled so your #1 = 100 and your #138 = 0.
 * Ingredients that depend on rankings (quality wins, bad losses, SOS) judge opponents either by
 * pure power or by your own ranking (re-run a few times until it settles).
 */
import { solveSPD, type rateSeason, type TeamRating } from "./rating";
import { conferenceChampions } from "./playoff";
import type { Game, SeasonData } from "./types";
import { lastRegularWeek, weekOf } from "./season";

type Result = ReturnType<typeof rateSeason>;

export interface CustomSettings {
  // game grading
  marginCap: number;     // points; margins beyond this count as the cap
  marginCurve: number;   // 0 = every point counts the same … 1 = heavy diminishing returns
  winBonus: number;      // points added to the winner's margin just for winning
  homeEdge: number;      // points home teams are expected to win by
  recency: number;       // 0 = all weeks equal … 2 = the last week counts 3×
  includeFcs: boolean;   // count games against FCS opponents
  judgeByCustom: boolean; // grade opponents by YOUR ranking (true) or by pure power (false)
  sosFuture: boolean;    // SOS also counts opponents still left on the schedule
  // ingredient weights (0–10)
  wWinPct: number;
  wPower: number;
  wSos: number;
  wQuality: number;
  qualityTop: number;    // a "quality win" = beating a top-N team
  wBadLoss: number;
  badOutside: number;    // a "bad loss" = losing to a team ranked worse than N (or FCS)
  wRoad: number;
  wUnbeaten: number;
  wPd: number;
  wAts: number;
  wClose: number;
  wConf: number;
  wChamp: number;
}

export type WeightKey = Extract<keyof CustomSettings, `w${string}`>;

export const INGREDIENTS: { key: WeightKey; label: string; help: string; flag?: boolean }[] = [
  { key: "wWinPct", label: "Win %", help: "Plain winning percentage." },
  { key: "wPower", label: "Power (margin, opponent-adjusted)", help: "Least-squares rating from graded game margins, adjusted for who you played and where." },
  { key: "wSos", label: "Strength of schedule", help: "Average strength of every opponent you played." },
  { key: "wQuality", label: "Quality wins", help: "Number of wins over top-N teams (set N below)." },
  { key: "wBadLoss", label: "Avoid bad losses", help: "Penalty for each loss to a team outside the top N (set below) or to FCS." },
  { key: "wRoad", label: "Road & neutral wins", help: "Road wins count 1, neutral-site wins ½." },
  { key: "wUnbeaten", label: "Unbeaten bonus", help: "A flat bump for having zero losses.", flag: true },
  { key: "wPd", label: "Point differential / game", help: "Raw margin per game (after the cap), no opponent adjustment." },
  { key: "wAts", label: "Record vs the spread", help: "Share of games where you beat the Vegas line." },
  { key: "wClose", label: "Clutch (one-score games)", help: "Wins minus losses in games decided by 8 or fewer." },
  { key: "wConf", label: "Conference strength", help: "Average power of your conference. Independents count as average." },
  { key: "wChamp", label: "Conference champion", help: "1 for a champion (or a conference with no title game's leader), ½ for reaching an unplayed title game.", flag: true },
];

const BASE: CustomSettings = {
  marginCap: 28, marginCurve: 0.5, winBonus: 7, homeEdge: 2.5, recency: 0, includeFcs: true, judgeByCustom: true, sosFuture: false,
  wWinPct: 0, wPower: 0, wSos: 0, wQuality: 0, qualityTop: 25, wBadLoss: 0, badOutside: 50, wRoad: 0,
  wUnbeaten: 0, wPd: 0, wAts: 0, wClose: 0, wConf: 0, wChamp: 0,
};

export const PRESETS: { id: string; label: string; blurb: string; s: CustomSettings }[] = [
  { id: "balanced", label: "Balanced", blurb: "Close to the Summit formula: power plus a résumé of good wins and bad losses.",
    s: { ...BASE, wPower: 6, wWinPct: 6, wQuality: 3, wBadLoss: 3, wSos: 1, wUnbeaten: 2, qualityTop: 15 } },
  { id: "committee", label: "Committee-ish", blurb: "Wins, top-25 wins, schedule, and conference titles. Margin barely matters.",
    s: { ...BASE, marginCap: 17, marginCurve: 0.7, wWinPct: 9, wQuality: 5, wBadLoss: 5, wSos: 3, wChamp: 3, wPower: 3, wUnbeaten: 2, recency: 0.5 } },
  { id: "record", label: "Just win, baby", blurb: "Record above everything else.",
    s: { ...BASE, wWinPct: 10, wUnbeaten: 3, wBadLoss: 2, wSos: 1 } },
  { id: "computer", label: "Computer poll", blurb: "Pure opponent-adjusted margin, high cap, no résumé.",
    s: { ...BASE, marginCap: 45, marginCurve: 0.3, winBonus: 4, wPower: 10, judgeByCustom: false } },
  { id: "schedule", label: "Schedule snob", blurb: "Who did you play, and who did you beat?",
    s: { ...BASE, wSos: 8, wQuality: 6, wWinPct: 3, wConf: 3, qualityTop: 25 } },
  { id: "road", label: "Road warrior", blurb: "Winning away from home is all that matters.",
    s: { ...BASE, wRoad: 8, wWinPct: 4, wPower: 2, homeEdge: 4 } },
  { id: "vegas", label: "Sharp bettor", blurb: "Beat the number and win big.",
    s: { ...BASE, wAts: 7, wPower: 5, wPd: 3, marginCap: 40 } },
  { id: "hot", label: "Hot hand", blurb: "Late-season games count triple.",
    s: { ...BASE, recency: 2, wPower: 6, wWinPct: 4, wQuality: 3, wBadLoss: 3 } },
];
export const DEFAULT_CUSTOM = PRESETS[0]!.s;

export interface CustomRow {
  team: TeamRating; // clone of the official row with rating / score / rank replaced by yours
  official: TeamRating;
  /** Contribution of each ingredient, in final 0–100 points relative to an average team. */
  parts: Record<WeightKey, number>;
  raw: Record<WeightKey, number>;
}


/** Graded margin from one side: winner bonus + capped, curved margin. */
export function gradeMargin(margin: number, s: CustomSettings) {
  if (margin === 0) return 0;
  const m = Math.min(Math.abs(margin), s.marginCap);
  const curved = s.marginCap * Math.pow(m / s.marginCap, 1 - 0.8 * s.marginCurve);
  return Math.sign(margin) * (s.winBonus + curved);
}

export function customRank(data: SeasonData, official: Result, s: CustomSettings): CustomRow[] {
  const teams = data.teams;
  const idx = new Map(teams.map((t, i) => [t.id, i]));
  const n = teams.length;
  const fbsIdx = teams.map((t, i) => (t.fbs ? i : -1)).filter((i) => i >= 0);
  const lastRegular = lastRegularWeek(data);
  const played = data.games.filter((g) => g.done && g.hs != null && g.as != null && idx.has(g.home) && idx.has(g.away)
    && (s.includeFcs || (g.home !== "FCS" && g.away !== "FCS")));
  const maxWeek = Math.max(...played.map((g) => weekOf(g, lastRegular)), 2);
  const wt = (g: Game) => 1 + s.recency * (Math.min(Math.max(weekOf(g, lastRegular), 1), maxWeek) - 1) / (maxWeek - 1);

  // ---- power (weighted least squares on graded margins)
  const A = Array.from({ length: n }, () => new Array<number>(n).fill(0));
  const b = new Array<number>(n).fill(0);
  for (let i = 0; i < n; i++) A[i]![i] = 2;
  for (const g of played) {
    const h = idx.get(g.home)!, a = idx.get(g.away)!, w = wt(g);
    const y = gradeMargin(g.hs! - g.as!, s) - (g.neutral ? 0 : s.homeEdge);
    A[h]![h]! += w; A[a]![a]! += w; A[h]![a]! -= w; A[a]![h]! -= w;
    b[h]! += w * y; b[a]! -= w * y;
  }
  const power = solveSPD(A, b);
  const pMean = fbsIdx.reduce((acc, i) => acc + power[i]!, 0) / fbsIdx.length;
  for (let i = 0; i < n; i++) power[i]! -= pMean;

  // ---- per-team game list (my side)
  type MyGame = { opp: number; win: boolean; margin: number; site: "H" | "A" | "N"; w: number; cover: number | null };
  const games: MyGame[][] = teams.map(() => []);
  for (const g of played) {
    for (const side of ["home", "away"] as const) {
      const me = idx.get(side === "home" ? g.home : g.away)!;
      const opp = idx.get(side === "home" ? g.away : g.home)!;
      const margin = side === "home" ? g.hs! - g.as! : g.as! - g.hs!;
      const spreadMe = g.spread == null ? null : side === "home" ? g.spread : -g.spread;
      const ats = spreadMe == null ? null : margin + spreadMe;
      games[me]!.push({ opp, win: margin > 0, margin, site: g.neutral ? "N" : side === "home" ? "H" : "A", w: wt(g),
        cover: ats == null || ats === 0 ? null : ats > 0 ? 1 : 0 });
    }
  }

  // remaining schedule (opponents only; used by SOS when sosFuture is on)
  const future: number[][] = teams.map(() => []);
  if (s.sosFuture) {
    for (const g of data.games) {
      if (g.done || !idx.has(g.home) || !idx.has(g.away)) continue;
      if (!s.includeFcs && (g.home === "FCS" || g.away === "FCS")) continue;
      future[idx.get(g.home)!]!.push(idx.get(g.away)!);
      future[idx.get(g.away)!]!.push(idx.get(g.home)!);
    }
  }

  // conference strength: mean power of FBS members (independents = average, 0)
  const confPower = new Map<string, number[]>();
  for (const i of fbsIdx) {
    const c = teams[i]!.conf;
    if (c !== "Ind") confPower.set(c, [...(confPower.get(c) ?? []), power[i]!]);
  }
  const confMean = (i: number) => {
    const xs = confPower.get(teams[i]!.conf);
    return xs ? xs.reduce((u, v) => u + v, 0) / xs.length : 0;
  };

  // conference champions (status from the official ranking; title-game results don't depend on it)
  const champ = new Map<string, number>();
  for (const c of conferenceChampions(data, official.teams)) {
    if (c.status === "projected") {
      champ.set(c.team.team.id, 0.5);
      champ.set(c.titleGame!.opp.team.id, 0.5);
    } else champ.set(c.team.team.id, 1);
  }

  const keys = INGREDIENTS.map((x) => x.key);
  const sum = (xs: MyGame[], f: (g: MyGame) => number) => xs.reduce((acc, g) => acc + f(g), 0);
  const scale = (vals: number[]) => {
    const fb = fbsIdx.map((i) => vals[i]!);
    const lo = Math.min(...fb), span = Math.max(...fb) - lo || 1;
    return vals.map((v) => ((v - lo) / span) * 100);
  };

  // opponent judge: score 0–100 and rank (FCS: score from power scale, rank = ∞)
  let judgeScore = scale(power);
  const rankOf = (scores: number[]) => {
    const r = new Array<number>(n).fill(Infinity);
    [...fbsIdx].sort((x, y) => scores[y]! - scores[x]!).forEach((i, k) => (r[i] = k + 1));
    return r;
  };
  let judgeRank = rankOf(judgeScore);

  let raw: Record<WeightKey, number[]> = {} as Record<WeightKey, number[]>;
  let total = new Array<number>(n).fill(0);
  let norm: Record<WeightKey, number[]> = {} as Record<WeightKey, number[]>;
  const passes = s.judgeByCustom ? 4 : 1;
  for (let pass = 0; pass < passes; pass++) {
    raw = Object.fromEntries(keys.map((k) => [k, new Array<number>(n).fill(0)])) as Record<WeightKey, number[]>;
    for (let i = 0; i < n; i++) {
      const gs = games[i]!;
      const W = sum(gs, (g) => g.w) || 1;
      const lined = gs.filter((g) => g.cover != null);
      const close = gs.filter((g) => Math.abs(g.margin) <= 8);
      raw.wWinPct[i] = sum(gs, (g) => (g.win ? g.w : 0)) / W;
      raw.wPower[i] = power[i]!;
      raw.wSos[i] = (sum(gs, (g) => g.w * judgeScore[g.opp]!) + future[i]!.reduce((acc, o) => acc + judgeScore[o]!, 0))
        / ((gs.length ? W : 0) + future[i]!.length || 1);
      raw.wQuality[i] = sum(gs, (g) => (g.win && judgeRank[g.opp]! <= s.qualityTop ? g.w : 0));
      raw.wBadLoss[i] = -sum(gs, (g) => (!g.win && judgeRank[g.opp]! > s.badOutside ? g.w : 0));
      raw.wRoad[i] = sum(gs, (g) => (g.win ? g.w * (g.site === "A" ? 1 : g.site === "N" ? 0.5 : 0) : 0));
      raw.wUnbeaten[i] = gs.length && gs.every((g) => g.win) ? 1 : 0;
      raw.wPd[i] = sum(gs, (g) => g.w * Math.sign(g.margin) * Math.min(Math.abs(g.margin), s.marginCap)) / W;
      raw.wAts[i] = lined.length ? sum(lined, (g) => g.cover!) / lined.length : 0.5;
      raw.wClose[i] = sum(close, (g) => (g.win ? g.w : -g.w));
      raw.wConf[i] = confMean(i);
      raw.wChamp[i] = champ.get(teams[i]!.id) ?? 0;
    }
    norm = {} as Record<WeightKey, number[]>;
    for (const { key, flag } of INGREDIENTS) {
      const v = raw[key];
      if (flag) { norm[key] = v.slice(); continue; }
      const fb = fbsIdx.map((i) => v[i]!);
      const mu = fb.reduce((u, x) => u + x, 0) / fb.length;
      const sd = Math.sqrt(fb.reduce((u, x) => u + (x - mu) ** 2, 0) / fb.length) || 1;
      norm[key] = v.map((x) => (x - mu) / sd);
    }
    total = new Array<number>(n).fill(0);
    for (const k of keys) for (let i = 0; i < n; i++) total[i]! += s[k] * norm[k][i]!;
    if (s.judgeByCustom) {
      const allZero = keys.every((k) => s[k] === 0);
      if (!allZero) { judgeScore = scale(total); judgeRank = rankOf(judgeScore); }
    }
  }

  // ---- output rows on a 0–100 scale (FBS only)
  const fb = fbsIdx.map((i) => total[i]!);
  const lo = Math.min(...fb), span = Math.max(...fb) - lo || 1;
  const mean = fb.reduce((u, x) => u + x, 0) / fb.length;
  const rows: CustomRow[] = fbsIdx.map((i) => {
    const off = official.byId.get(teams[i]!.id)!;
    const parts = {} as Record<WeightKey, number>, r = {} as Record<WeightKey, number>;
    for (const k of keys) {
      const fbMean = fbsIdx.reduce((u, j) => u + norm[k][j]!, 0) / fbsIdx.length;
      parts[k] = (s[k] * (norm[k][i]! - fbMean) * 100) / span;
      r[k] = raw[k][i]!;
    }
    return {
      team: { ...off, rating: total[i]! - mean, score: ((total[i]! - lo) / span) * 100, rank: 0 },
      official: off, parts, raw: r,
    };
  });
  // ties (e.g. all weights 0) fall back to the official order
  rows.sort((x, y) => y.team.score - x.team.score || x.official.rank - y.official.rank);
  rows.forEach((row, k) => (row.team.rank = k + 1));
  return rows;
}

/** Spearman rank correlation between your ranking and the official one. */
export function spearman(rows: CustomRow[]) {
  const n = rows.length;
  const d2 = rows.reduce((acc, r) => acc + (r.team.rank - r.official.rank) ** 2, 0);
  return 1 - (6 * d2) / (n * (n * n - 1));
}
