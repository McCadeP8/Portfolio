/**
 * Summit rating v0.2 = Power + Résumé, rescaled so the best FBS team is 100 and the worst 0.
 *
 * POWER (how good you look, game by game)
 *   Each game becomes a "game value" from the home team's point of view:
 *       value = sign(margin) * (winBonus + marginWeight * ln(1 + |margin| / marginScale))
 *   so every win is worth at least `winBonus` and extra points pay out less and less.
 *   Ratings solve, by least squares over every game at once:
 *       value ≈ r_home − r_away + homeEdge  (homeEdge = 0 at neutral sites)
 *   so road wins clear a higher bar than home wins, with neutral in between. No priors: every
 *   team and conference starts at 0; conference strength comes only from non-conference games.
 *
 * RÉSUMÉ (what you've actually accomplished), in the same points units, judged against
 * opponents' power ratings:
 *   + every win earns  qualityWin · curve(opponent strength)  — big for beating great teams,
 *     near zero for beating bad ones — times (1 + roadWin) on the road, (1 + roadWin/2) neutral
 *   − every loss costs  lossPenalty  (flat: W-L matters, unbeaten matters)
 *     plus  badLoss · (how weak the opponent was)^lossCurve — close-to-free vs great teams
 * FINAL = powerWeight · power + résumé
 */
import type { Game, SeasonData, Team } from "./types";

export interface RatingParams {
  // power
  winBonus: number;
  marginWeight: number;
  marginScale: number;
  homeEdge: number;
  ridge: number;
  // résumé
  qualityWin: number;     // points for beating the very best team
  qualityCenter: number;  // opponent power score (0–100) where a win is worth half of qualityWin
  qualityWidth: number;   // how gradually win credit ramps up around the center
  roadWin: number;        // extra share of win credit for road wins (half that at neutral sites)
  lossPenalty: number;    // flat points per loss
  badLoss: number;        // extra points for losing to the weakest team
  lossCurve: number;      // exponent on opponent weakness: higher = only truly bad losses cost much
  powerWeight: number;    // how much the power rating counts next to the résumé
}

/** Fitted 2026-12-01 to McCade's hand-ranked top 14 — all 14 match exactly (see scripts/fit.ts). */
export const DEFAULT_PARAMS: RatingParams = {
  winBonus: 5.24,
  marginWeight: 5.7,
  marginScale: 24.07,
  homeEdge: 0.5,
  ridge: 2,
  qualityWin: 2.41,
  qualityCenter: 87.7,
  qualityWidth: 16.5,
  roadWin: 0,
  lossPenalty: 1.41,
  badLoss: 0.83,
  lossCurve: 1.81,
  powerWeight: 1.5,
};

export interface Record3 { w: number; l: number }

/** Opponent-rank tiers for "record vs" splits (current ranks). Last entry is the FCS bucket. */
export const TIERS: { label: string; lo: number; hi: number }[] = [
  { label: "1–10", lo: 1, hi: 10 },
  { label: "11–25", lo: 11, hi: 25 },
  { label: "26–40", lo: 26, hi: 40 },
  { label: "41–60", lo: 41, hi: 60 },
  { label: "61–80", lo: 61, hi: 80 },
  { label: "81–100", lo: 81, hi: 100 },
  { label: "101+", lo: 101, hi: 999 },
  { label: "FCS", lo: 0, hi: 0 },
];

export interface TeamGame {
  game: Game;
  oppId: string;
  site: "H" | "A" | "N";
  pf: number;
  pa: number;
  win: boolean;
  /** Game value from this team's side (points, before venue). */
  value: number;
  /** Résumé points this game earned (+ quality win) or cost (− loss). */
  resume: number;
}

export interface TeamRating {
  team: Team;
  /** Final rating in points (power + résumé) relative to an average FBS team. */
  rating: number;
  power: number;
  resume: number;
  /** Final rating rescaled: best FBS team = 100, worst = 0. */
  score: number;
  /** Power alone on the 0–100 scale (used to judge opponents). */
  powerScore: number;
  rank: number; // among FBS teams; 0 for the FCS bucket
  overall: Record3;
  confRec: Record3;
  home: Record3;
  road: Record3;
  neutral: Record3;
  pf: number;
  pa: number;
  sos: number; // mean opponent score (0–100 scale)
  tiers: Record3[]; // record vs each of TIERS
  games: TeamGame[];
}

export interface ConferenceRating {
  conf: string;
  confName: string;
  score: number; // mean member score (0–100)
  rating: number; // mean member rating in points vs an average FBS team (sign = above/below average)
  rank: number;
  teams: number;
  nonConf: Record3; // vs FBS teams from other conferences
  vsFcs: Record3;
  best: TeamRating;
}

export function gameValue(margin: number, p: RatingParams): number {
  if (margin === 0) return 0;
  const m = Math.abs(margin);
  return Math.sign(margin) * (p.winBonus + p.marginWeight * Math.log(1 + m / p.marginScale));
}

const logistic = (x: number) => 1 / (1 + Math.exp(-x));

export function winCredit(oppPowerScore: number, site: "H" | "A" | "N", p: RatingParams): number {
  const venue = site === "A" ? 1 + p.roadWin : site === "N" ? 1 + p.roadWin / 2 : 1;
  return p.qualityWin * logistic((oppPowerScore - p.qualityCenter) / p.qualityWidth) * venue;
}

export function lossCost(oppPowerScore: number, p: RatingParams): number {
  const weakness = Math.min(Math.max(1 - oppPowerScore / 100, 0), 1.2);
  return p.lossPenalty + p.badLoss * Math.pow(weakness, p.lossCurve);
}

/** Solve the symmetric positive-definite system A x = b (Cholesky). */
export function solveSPD(A: number[][], b: number[]): number[] {
  const n = b.length;
  const L = A.map(() => new Array<number>(n).fill(0));
  for (let i = 0; i < n; i++) {
    for (let j = 0; j <= i; j++) {
      let s = A[i]![j]!;
      for (let k = 0; k < j; k++) s -= L[i]![k]! * L[j]![k]!;
      L[i]![j] = i === j ? Math.sqrt(s) : s / L[j]![j]!;
    }
  }
  const y = new Array<number>(n).fill(0);
  for (let i = 0; i < n; i++) {
    let s = b[i]!;
    for (let k = 0; k < i; k++) s -= L[i]![k]! * y[k]!;
    y[i] = s / L[i]![i]!;
  }
  const x = new Array<number>(n).fill(0);
  for (let i = n - 1; i >= 0; i--) {
    let s = y[i]!;
    for (let k = i + 1; k < n; k++) s -= L[k]![i]! * x[k]!;
    x[i] = s / L[i]![i]!;
  }
  return x;
}

const rec = (): Record3 => ({ w: 0, l: 0 });

/** Rescale so FBS max = 100, FBS min = 0. */
function scaler(values: number[], fbsIdx: number[]) {
  const fbs = fbsIdx.map((i) => values[i]!);
  const lo = Math.min(...fbs);
  const span = Math.max(...fbs) - lo || 1;
  return (x: number) => ((x - lo) / span) * 100;
}

export function playedGames(data: SeasonData) {
  const idx = new Map(data.teams.map((t, i) => [t.id, i]));
  return data.games.filter(
    (g) => g.done && g.hs != null && g.as != null && idx.has(g.home) && idx.has(g.away));
}

export function rateSeason(data: SeasonData, p: RatingParams = DEFAULT_PARAMS) {
  const teams = data.teams;
  const idx = new Map(teams.map((t, i) => [t.id, i]));
  const n = teams.length;
  const played = playedGames(data);
  const fbsIdx = teams.map((t, i) => (t.fbs ? i : -1)).filter((i) => i >= 0);

  // ---- power: (XᵀX + λI) r = Xᵀy
  const A = Array.from({ length: n }, () => new Array<number>(n).fill(0));
  const b = new Array<number>(n).fill(0);
  for (let i = 0; i < n; i++) A[i]![i] = p.ridge;
  for (const g of played) {
    const h = idx.get(g.home)!;
    const a = idx.get(g.away)!;
    const y = gameValue(g.hs! - g.as!, p) - (g.neutral ? 0 : p.homeEdge);
    A[h]![h]! += 1;
    A[a]![a]! += 1;
    A[h]![a]! -= 1;
    A[a]![h]! -= 1;
    b[h]! += y;
    b[a]! -= y;
  }
  const raw = solveSPD(A, b);
  const mean = fbsIdx.reduce((s, i) => s + raw[i]!, 0) / fbsIdx.length;
  const power = raw.map((x) => x - mean);
  const toPowerScore = scaler(power, fbsIdx);
  const powerScore = power.map(toPowerScore);

  // ---- per-team records, game logs and résumé
  const out: TeamRating[] = teams.map((team, i) => ({
    team, rating: 0, power: power[i]!, resume: 0, score: 0, powerScore: powerScore[i]!, rank: 0,
    overall: rec(), confRec: rec(), home: rec(), road: rec(), neutral: rec(),
    pf: 0, pa: 0, sos: 0, tiers: TIERS.map(rec), games: [],
  }));

  // Opponent strength used to grade wins/losses. Starts as power, then a few passes re-grade
  // against the final rating (so "a win over a top team" means top in our final ranking).
  let judge = powerScore;
  for (let pass = 0; pass < 4; pass++) {
  for (const t of out) {
    t.overall = rec(); t.confRec = rec(); t.home = rec(); t.road = rec(); t.neutral = rec();
    t.pf = 0; t.pa = 0; t.resume = 0; t.games = [];
  }
  for (const g of played) {
    for (const side of ["home", "away"] as const) {
      const me = idx.get(side === "home" ? g.home : g.away)!;
      const opp = idx.get(side === "home" ? g.away : g.home)!;
      const pf = side === "home" ? g.hs! : g.as!;
      const pa = side === "home" ? g.as! : g.hs!;
      const site = g.neutral ? "N" : side === "home" ? "H" : "A";
      const t = out[me]!;
      const win = pf > pa;
      const resume = win ? winCredit(judge[opp]!, site, p) : -lossCost(judge[opp]!, p);
      const bump = (x: Record3) => (win ? x.w++ : x.l++);
      bump(t.overall);
      if (g.conf) bump(t.confRec);
      bump(site === "H" ? t.home : site === "A" ? t.road : t.neutral);
      t.pf += pf;
      t.pa += pa;
      if (t.team.fbs) t.resume += resume; // the FCS bucket gets power only (no résumé for 100 schools)
      t.games.push({ game: g, oppId: teams[opp]!.id, site, pf, pa, win, value: gameValue(pf - pa, p), resume });
    }
  }

  // ---- final = power + résumé, centered on the average FBS team, then 0–100
  for (const t of out) t.rating = p.powerWeight * t.power + t.resume;
  // Non-FBS (the FCS bucket) has no résumé, so place it on the same scale via the FBS
  // relationship between power and final rating (simple least-squares line).
  {
    const xs = fbsIdx.map((i) => out[i]!.power), ys = fbsIdx.map((i) => out[i]!.rating);
    const mx = xs.reduce((u, v) => u + v, 0) / xs.length, my = ys.reduce((u, v) => u + v, 0) / ys.length;
    let sxy = 0, sxx = 0;
    xs.forEach((x, k) => { sxy += (x - mx) * (ys[k]! - my); sxx += (x - mx) ** 2; });
    const slope = sxx ? sxy / sxx : 1;
    for (const t of out) if (!t.team.fbs) t.rating = my + slope * (t.power - mx);
  }
  const fmean = fbsIdx.reduce((s, i) => s + out[i]!.rating, 0) / fbsIdx.length;
  for (const t of out) t.rating -= fmean;
  const toScore = scaler(out.map((t) => t.rating), fbsIdx);
  for (const t of out) t.score = toScore(t.rating);
  judge = out.map((t) => t.score);
  }

  const fbs = out.filter((t) => t.team.fbs).sort((x, y) => y.rating - x.rating);
  fbs.forEach((t, i) => (t.rank = i + 1));

  for (const t of out) {
    t.games.sort((x, y) => x.game.date.localeCompare(y.game.date));
    t.sos = t.games.length
      ? t.games.reduce((acc, g) => acc + out[idx.get(g.oppId)!]!.score, 0) / t.games.length
      : 0;
    for (const g of t.games) {
      const oppRank = out[idx.get(g.oppId)!]!.rank;
      const k = oppRank === 0 ? TIERS.length - 1 : TIERS.findIndex((x) => oppRank >= x.lo && oppRank <= x.hi);
      g.win ? t.tiers[k]!.w++ : t.tiers[k]!.l++;
    }
  }

  return { teams: fbs, all: out, byId: new Map(out.map((t) => [t.team.id, t])),
           conferences: rateConferences(fbs) };
}

function rateConferences(fbs: TeamRating[]): ConferenceRating[] {
  const groups = new Map<string, TeamRating[]>();
  for (const t of fbs) {
    if (t.team.conf.toLowerCase() === "ind") continue; // independents aren't a conference
    groups.set(t.team.conf, [...(groups.get(t.team.conf) ?? []), t]);
  }
  const confs: ConferenceRating[] = [...groups.entries()].map(([conf, members]) => {
    const nonConf = rec();
    const vsFcs = rec();
    for (const t of members) {
      for (const g of t.games) {
        if (g.game.conf) continue;
        if (g.oppId === "FCS") {
          g.win ? vsFcs.w++ : vsFcs.l++;
        } else if (!members.some((m) => m.team.id === g.oppId)) {
          g.win ? nonConf.w++ : nonConf.l++;
        }
      }
    }
    return {
      conf, confName: members[0]!.team.confName, teams: members.length, rank: 0,
      score: members.reduce((acc, t) => acc + t.score, 0) / members.length,
      rating: members.reduce((acc, t) => acc + t.rating, 0) / members.length,
      nonConf, vsFcs, best: members[0]!,
    };
  });
  confs.sort((a, b) => b.score - a.score).forEach((c, i) => (c.rank = i + 1));
  return confs;
}
