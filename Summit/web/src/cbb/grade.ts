/**
 * The Summit grading system.
 *
 * A bracket gets graded against a reference: the real committee's bracket for past seasons, or
 * the Summit Committee model's projection for the live season (until the real one is announced).
 *
 *   Bracketology Score   Bracket Matrix scoring: 3 per correct team, +2 exact seed, +1 within a line
 *   Percentile + letter  against a crowd of 400 simulated bracketologists. Each one is the model with
 *                        its own amount of noise, from sharp to sloppy, so the crowd looks like a
 *                        real field of bracketologists
 *   Committee IQ         100 = the crowd's average, 15 points per standard deviation
 *   Sub-grades           Selection, Seeding, Protected seeds, Bracketing (rules), Picks (when results exist)
 *   Badges               small achievements for doing something specific well (or badly)
 */

import { buildBracket, pickedWins, seedLines, seedMap, type Bracket, type Picks } from "./bracket";
import { ROUND_POINTS } from "./format";
import { stateOfFn } from "./data";
import type { Universe } from "./types";

export interface UserBracket {
  /** overall seed list, best first (all teams in the field) */
  order: string[];
  /** conference -> champion */
  autos: Record<string, string>;
  /** slot number -> region index (manual moves) */
  overrides: Record<number, number>;
  /** overall rank (0-3) -> region name for the 1 seeds, and the Final Four pairing */
  oneSeeds?: Record<number, string>;
  ff?: number;
  picks: Picks;
}

export interface Reference {
  name: string;
  seeds: Map<string, number>;
  autos: Set<string>;
  /** team -> region name (past seasons) */
  regions?: Map<string, string>;
  /** team -> tournament wins (past seasons with results) */
  wins?: Map<string, number>;
}

export interface Paymon { teams: number; of: number; exact: number; within1: number; score: number; max: number; atLarge: number; atLargeOf: number }

export function paymon(user: Map<string, number>, userAutos: Set<string>, ref: Reference): Paymon {
  let teams = 0, exact = 0, within1 = 0, atLarge = 0;
  for (const [t, s] of user) {
    const r = ref.seeds.get(t);
    if (r === undefined) continue;
    teams++;
    if (!ref.autos.has(t) && !userAutos.has(t)) atLarge++;
    if (r === s) exact++;
    else if (Math.abs(r - s) === 1) within1++;
  }
  const of = ref.seeds.size;
  const atLargeOf = [...ref.seeds.keys()].filter((t) => !ref.autos.has(t)).length;
  return { teams, of, exact, within1, score: 3 * teams + 2 * exact + within1, max: 5 * of, atLarge, atLargeOf };
}

// --------------------------------------------------------------------------- builders

/** Field + seed list from a pair of score columns (the model, or a noisy copy of it). */
export function fieldFromScores(u: Universe, sel: (id: string) => number, seed: (id: string) => number, autos: Record<string, string>): string[] {
  const champs = new Set(Object.values(autos));
  const al = u.teams.filter((t) => !champs.has(t.id)).sort((a, b) => sel(b.id) - sel(a.id)).slice(0, u.format.at_large).map((t) => t.id);
  return [...champs, ...al].sort((a, b) => seed(b) - seed(a));
}

export function userSeeds(u: Universe, order: string[], autos: Record<string, string>) {
  const champs = new Set(Object.values(autos));
  return seedMap(seedLines(order, champs, u.format.play_auto, u.format.play_al));
}

export function makeBracket(u: Universe, order: string[], autos: Record<string, string>, overrides: Record<number, number> = {},
  opts: { oneSeeds?: Record<number, string>; ff?: number } = {}): Bracket {
  const slots = seedLines(order, new Set(Object.values(autos)), u.format.play_auto, u.format.play_al);
  return buildBracket(slots, { byId: u.byId, regionNames: u.regions, geo: u.live, stateOf: stateOfFn(u), overrides, ...opts });
}

export function referenceFor(u: Universe): Reference {
  if (u.actual) {
    return { name: "the real committee", seeds: u.actual.seeds, autos: u.actual.autos, regions: u.actual.regions, wins: u.actual.hasResults ? u.actual.wins : undefined };
  }
  const order = u.modelOrder;
  return { name: "the Summit Committee projection", seeds: userSeeds(u, order, u.autos), autos: new Set(Object.values(u.autos)) };
}

// --------------------------------------------------------------------------- crowd

function mulberry(seed: number) {
  return () => {
    seed |= 0; seed = (seed + 0x6d2b79f5) | 0;
    let t = Math.imul(seed ^ (seed >>> 15), 1 | seed);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}
function gauss(rng: () => number) {
  const u = Math.max(rng(), 1e-9), v = rng();
  return Math.sqrt(-2 * Math.log(u)) * Math.cos(2 * Math.PI * v);
}

const crowdCache = new Map<string, number[]>();
/** Scores of 400 simulated bracketologists against `ref` (cached per season + reference). */
export function crowdScores(u: Universe, ref: Reference, n = 400): number[] {
  const key = `${u.season}|${u.live}|${ref.name}|${u.modelOrder.slice(0, 5).join()}`;
  if (crowdCache.has(key)) return crowdCache.get(key)!;
  const rng = mulberry(u.season * 7919);
  const autos = u.actual ? Object.fromEntries([...u.actual.autos].map((t) => [u.byId.get(t)?.conf ?? t, t])) : u.autos;
  const champs = new Set(Object.values(autos));
  const out: number[] = [];
  for (let i = 0; i < n; i++) {
    const sigma = 0.25 + 1.5 * rng() ** 1.5;
    const ns = new Map<string, number>(), nd = new Map<string, number>();
    for (const t of u.teams) {
      ns.set(t.id, t.sel + sigma * gauss(rng));
      nd.set(t.id, t.seed + sigma * gauss(rng));
    }
    const order = fieldFromScores(u, (id) => ns.get(id)!, (id) => nd.get(id)!, autos);
    out.push(paymon(userSeeds(u, order, autos), champs, ref).score);
  }
  out.sort((a, b) => a - b);
  crowdCache.set(key, out);
  return out;
}

export function percentile(sorted: number[], x: number) {
  let below = 0, equal = 0;
  for (const v of sorted) { if (v < x) below++; else if (v === x) equal++; }
  return (100 * (below + equal / 2)) / sorted.length;
}

export function letter(pct: number): string {
  const cuts: [number, string][] = [[97, "A+"], [90, "A"], [84, "A-"], [77, "B+"], [68, "B"], [60, "B-"], [50, "C+"], [40, "C"], [30, "C-"], [15, "D"]];
  return cuts.find(([c]) => pct >= c)?.[1] ?? "F";
}

const ladder = ["F", "D", "C-", "C", "C+", "B-", "B", "B+", "A-", "A", "A+"];
function scaleLetter(x: number, cuts: number[]): string {
  // cuts: thresholds for D, C-, C, C+, B-, B, B+, A-, A, A+ (ascending)
  let i = 0;
  while (i < cuts.length && x >= cuts[i]!) i++;
  return ladder[i]!;
}

// --------------------------------------------------------------------------- report

export interface Badge { icon: string; name: string; text: string; good: boolean }

export interface Report {
  ref: Reference;
  score: Paymon;
  crowd: { scores: number[]; pct: number; mean: number; sd: number };
  iq: number;
  overall: string;
  benchmarks: { name: string; score: number; pct: number }[];
  selection: { grade: string; missed: { id: string; refSeed: number }[]; extra: string[] };
  seeding: { grade: string; index: number; mae: number; diffs: { id: string; mine: number; ref: number }[] };
  protectedSeeds: { grade: string; exact: number; of: number; oneSeeds: number };
  bracketing: { grade: string; issues: string[]; regionMatch: number | null; regionOf: number | null };
  picks: null | { grade: string; points: number; max: number; chalk: number; byRound: { correct: number; of: number }[]; champion: string | null; champHit: boolean };
  badges: Badge[];
}

export function gradeBracket(u: Universe, ub: UserBracket, bracket: Bracket, benchmarks: { name: string; order: string[] }[]): Report {
  const ref = referenceFor(u);
  const champs = new Set(Object.values(ub.autos));
  const seeds = userSeeds(u, ub.order, ub.autos);
  const score = paymon(seeds, champs, ref);
  const crowd = crowdScores(u, ref);
  const mean = crowd.reduce((a, b) => a + b, 0) / crowd.length;
  const sd = Math.sqrt(crowd.reduce((a, b) => a + (b - mean) ** 2, 0) / crowd.length) || 1;
  const pct = percentile(crowd, score.score);
  const refAutosByConf = Object.fromEntries([...ref.autos].map((t) => [u.byId.get(t)?.conf ?? t, t]));

  const bench = benchmarks.map((b) => {
    const autos = u.actual ? refAutosByConf : u.autos;
    const s = paymon(userSeeds(u, b.order, autos), new Set(Object.values(autos)), ref).score;
    return { name: b.name, score: s, pct: percentile(crowd, s) };
  });

  // Selection
  const missed = [...ref.seeds.entries()].filter(([t]) => !seeds.has(t) && !ref.autos.has(t))
    .map(([id, s]) => ({ id, refSeed: s })).sort((a, b) => a.refSeed - b.refSeed);
  const extra = [...seeds.keys()].filter((t) => !ref.seeds.has(t) && !champs.has(t));
  const alMiss = missed.length;
  const selGrade = ["A+", "A", "B+", "B", "C+", "C", "D", "D"][alMiss] ?? "F";

  // Seeding
  const diffs: { id: string; mine: number; ref: number }[] = [];
  let ex = 0, w1 = 0, n = 0, abs = 0;
  for (const [t, s] of seeds) {
    const r = ref.seeds.get(t);
    if (r === undefined) continue;
    n++; abs += Math.abs(r - s);
    if (r === s) ex++; else if (Math.abs(r - s) === 1) w1++;
    if (r !== s) diffs.push({ id: t, mine: s, ref: r });
  }
  diffs.sort((a, b) => Math.abs(b.mine - b.ref) - Math.abs(a.mine - a.ref) || a.ref - b.ref);
  const index = n ? (2 * ex + w1) / (2 * n) : 0;
  const seedGrade = scaleLetter(index, [0.42, 0.49, 0.53, 0.57, 0.61, 0.65, 0.69, 0.73, 0.77, 0.82]);

  // Protected seeds (1-4 lines)
  const topRef = [...ref.seeds.entries()].filter(([, s]) => s <= 4);
  const pExact = topRef.filter(([t, s]) => seeds.get(t) === s).length;
  const oneSeeds = topRef.filter(([t, s]) => s === 1 && seeds.get(t) === 1).length;
  const protGrade = scaleLetter(pExact, [5, 6, 7, 8, 9, 10, 11, 12, 13, 15]);

  // Bracketing: rule issues + (past seasons) region placement of the top 16, judged by which 1 seed they share a region with.
  let regionMatch: number | null = null, regionOf: number | null = null;
  if (ref.regions) {
    const userOne = new Map<number, string>();
    bracket.regions.forEach((r, i) => r.byLine[0] && userOne.set(i, r.byLine[0].teams[0]!));
    const refOne = new Map<string, string>();
    for (const [t, s] of ref.seeds) if (s === 1) refOne.set(ref.regions.get(t)!, t);
    regionMatch = 0; regionOf = 0;
    for (const r of bracket.regions) for (const slot of r.byLine.slice(0, 4)) {
      const t = slot?.teams[0];
      if (!t || !ref.regions.has(t)) continue;
      regionOf++;
      const mine = userOne.get(bracket.regionOf.get(t)!);
      const theirs = refOne.get(ref.regions.get(t)!);
      if (mine === theirs) regionMatch++;
    }
  }
  const issuePenalty = bracket.issues.length;
  const brGrade = regionMatch !== null && regionOf
    ? scaleLetter((regionMatch / regionOf) * 10 - issuePenalty, [2, 3, 3.5, 4, 4.5, 5, 5.5, 6, 7, 8.5])
    : (["A+", "A-", "B", "C+", "C-", "D"][Math.min(issuePenalty, 5)] ?? "D");

  // Picks (only when the real tournament results are known)
  let picks: Report["picks"] = null;
  if (ref.wins && Object.keys(ub.picks).length) {
    const pw = pickedWins(ub.picks);
    const byRound = ROUND_POINTS.map(() => ({ correct: 0, of: 0 }));
    let points = 0;
    for (const [t, k] of pw) for (let r = 1; r <= k; r++) {
      const br = byRound[r - 1]!;
      br.of++;
      if ((ref.wins.get(t) ?? -1) >= r) { br.correct++; points += ROUND_POINTS[r - 1]!; }
    }
    // chalk: better actual seed always wins in the real bracket = sum over teams of min(wins, chalk wins)
    const chalk = chalkPoints(ref);
    const champion = ub.picks["CH"] ?? null;
    picks = {
      grade: scaleLetter(points / Math.max(chalk, 1), [0.45, 0.55, 0.65, 0.72, 0.8, 0.88, 0.95, 1.02, 1.1, 1.25]),
      points, max: 1920, chalk, byRound, champion, champHit: !!champion && (ref.wins.get(champion) ?? 0) >= 6,
    };
  }

  // Badges
  const badges: Badge[] = [];
  const refAL = [...ref.seeds.keys()].filter((t) => !ref.autos.has(t));
  const lastFour = refAL.sort((a, b) => ref.seeds.get(b)! - ref.seeds.get(a)!).slice(0, 4);
  if (lastFour.every((t) => seeds.has(t))) badges.push({ icon: "🫧", name: "Bubble Whisperer", text: "Every one of the last four at-larges made your field.", good: true });
  if (oneSeeds === 4) badges.push({ icon: "👑", name: "Top Line", text: "All four 1 seeds, exactly right.", good: true });
  if (n && ex / n >= 0.6) badges.push({ icon: "🎯", name: "Seed Sniper", text: `${Math.round((100 * ex) / n)}% of your seeds were exact.`, good: true });
  if (score.teams === score.of) badges.push({ icon: "🧩", name: "Perfect Field", text: "Every team in the field. Not one miss.", good: true });
  const model = bench.find((b) => b.name.startsWith("Summit"));
  if (model && u.actual && score.score > model.score) badges.push({ icon: "🤖", name: "Beat the Machine", text: `You out-scored the Summit Committee model (${model.score}).`, good: true });
  const robot = bench.find((b) => b.name.startsWith("NET"));
  if (robot && score.score < robot.score) badges.push({ icon: "🪫", name: "Robot Uprising", text: `Sorting the field by NET would have scored ${robot.score}. Ouch.`, good: false });
  if (extra.length >= 4) badges.push({ icon: "🌀", name: "Committee Contrarian", text: `${extra.length} at-larges the committee didn't take.`, good: false });
  if (!bracket.issues.length) badges.push({ icon: "📐", name: "By the Book", text: "No bracketing-rule conflicts.", good: true });
  if (picks?.champHit) badges.push({ icon: "🏆", name: "Called It", text: "You picked the national champion.", good: true });
  if (ref.wins) {
    const pw = pickedWins(ub.picks);
    const cind = [...pw.entries()].filter(([t, k]) => k >= 2 && (ref.seeds.get(t) ?? 0) >= 10 && (ref.wins!.get(t) ?? 0) >= 2);
    if (cind.length) badges.push({ icon: "👠", name: "Cinderella Seer", text: `Picked ${cind.map(([t]) => u.byId.get(t)?.name).join(", ")} to the second weekend. Nailed it.`, good: true });
  }

  return {
    ref, score, crowd: { scores: crowd, pct, mean, sd }, iq: Math.round(100 + (15 * (score.score - mean)) / sd),
    overall: letter(pct), benchmarks: bench,
    selection: { grade: selGrade, missed, extra },
    seeding: { grade: seedGrade, index, mae: n ? abs / n : 0, diffs: diffs.slice(0, 12) },
    protectedSeeds: { grade: protGrade, exact: pExact, of: topRef.length, oneSeeds },
    bracketing: { grade: brGrade, issues: bracket.issues, regionMatch, regionOf },
    picks, badges,
  };
}

/** Points a "higher seed always wins" bracket would have scored on the real bracket. */
function chalkPoints(ref: Reference): number {
  // Approximation that needs no bracket structure: in each round, the chalk bracket advances
  // the best seeds; credit when the team actually got that far.
  const teams = [...ref.seeds.entries()].sort((a, b) => a[1] - b[1]);
  const quota = [32, 16, 8, 4, 2, 1];
  let pts = 0;
  quota.forEach((q, r) => {
    for (const [t] of teams.slice(0, q)) if ((ref.wins!.get(t) ?? -1) >= r + 1) pts += ROUND_POINTS[r]!;
  });
  return pts;
}
