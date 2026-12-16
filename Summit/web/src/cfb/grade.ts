/**
 * Grading a playoff projection.
 *
 * A projection is a top 25 + conference champions; the CFP rules turn it into a 12-team field.
 * It is graded against the real committee (past seasons, and the live season once the field is
 * announced), otherwise against the Summit Committee's projection.
 *
 *   Committee Points   field: 3 per team, +2 exact seed, +1 one seed off (max 60)
 *                      top 25: 1 per team you ranked that the committee ranked, +1 within two spots (max 50)
 *   Percentile/letter  against 400 simulated bracketologists (the model plus its own noise)
 *   Committee IQ       100 = crowd average, 15 per standard deviation
 *   Sub-grades         Selection, Seeding, Byes, Top 25, Picks (once the games are played)
 */

import { buildField, fullOrder, GAME_IDS, MAX_PICK_POINTS, ROUND_POINTS, roundOf, roundsWon, type Picks } from "./playoff";
import type { Universe } from "./types";

export interface Projection { ranked: string[]; champs: Record<string, string>; picks: Picks }

export interface Reference { name: string; final: Map<string, number>; seeds: Map<string, number>; wins: Map<string, number> | null }

export interface Points { field: number; exact: number; within1: number; fieldPts: number; top25: number; close25: number; rankPts: number; score: number; max: number; byes: number }

export function points(myRanked: string[], myField: string[], ref: Reference): Points {
  let field = 0, exact = 0, within1 = 0, byes = 0;
  myField.forEach((t, i) => {
    const r = ref.seeds.get(t);
    if (r === undefined) return;
    field++;
    if (r === i + 1) exact++; else if (Math.abs(r - (i + 1)) === 1) within1++;
    if (r <= 4 && i < 4) byes++;
  });
  let top25 = 0, close25 = 0;
  myRanked.slice(0, 25).forEach((t, i) => {
    const r = ref.final.get(t);
    if (r === undefined) return;
    top25++;
    if (Math.abs(r - (i + 1)) <= 2) close25++;
  });
  const fieldPts = 3 * field + 2 * exact + within1;
  return { field, exact, within1, fieldPts, top25, close25, rankPts: top25 + close25, score: fieldPts + top25 + close25, max: 110, byes };
}

export function referenceFor(u: Universe): Reference {
  if (u.actual) return { name: "the real committee", final: u.actual.final, seeds: u.actual.seeds, wins: u.actual.wins };
  return {
    name: "the Summit Committee projection",
    final: new Map(u.modelOrder.slice(0, 25).map((t, i) => [t, i + 1])),
    seeds: new Map(u.modelField.map((t, i) => [t, i + 1])),
    wins: null,
  };
}

export function fieldOf(u: Universe, ranked: string[], champs: Record<string, string>) {
  return buildField(fullOrder(ranked, u.teams), new Set(Object.values(champs)), u.rules);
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
  const a = Math.max(rng(), 1e-9), b = rng();
  return Math.sqrt(-2 * Math.log(a)) * Math.cos(2 * Math.PI * b);
}

const crowdCache = new Map<string, number[]>();
export function crowdScores(u: Universe, ref: Reference, n = 400): number[] {
  const key = `${u.season}|${u.live}|${ref.name}`;
  if (crowdCache.has(key)) return crowdCache.get(key)!;
  const rng = mulberry(u.season * 7919);
  const top = [...u.teams].sort((a, b) => b.score - a.score).slice(0, 40);
  const mean = top.reduce((a, t) => a + t.score, 0) / top.length;
  const spread = Math.sqrt(top.reduce((a, t) => a + (t.score - mean) ** 2, 0) / top.length);
  const out: number[] = [];
  for (let i = 0; i < n; i++) {
    const sigma = spread * (0.06 + 0.45 * rng() ** 1.5);
    const noisy = u.teams.map((t) => ({ id: t.id, s: t.score + sigma * gauss(rng) })).sort((a, b) => b.s - a.s).map((x) => x.id);
    const ranked = noisy.slice(0, 25);
    out.push(points(ranked, fieldOf(u, ranked, u.champs), ref).score);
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

export function letter(p: number): string {
  const cuts: [number, string][] = [[97, "A+"], [90, "A"], [84, "A-"], [77, "B+"], [68, "B"], [60, "B-"], [50, "C+"], [40, "C"], [30, "C-"], [15, "D"]];
  return cuts.find(([c]) => p >= c)?.[1] ?? "F";
}
const ladder = ["F", "D", "C-", "C", "C+", "B-", "B", "B+", "A-", "A", "A+"];
function scale(x: number, cuts: number[]) {
  let i = 0;
  while (i < cuts.length && x >= cuts[i]!) i++;
  return ladder[i]!;
}

// --------------------------------------------------------------------------- report

export interface Badge { icon: string; name: string; text: string; good: boolean }

export interface Report {
  ref: Reference; pts: Points; field: string[];
  crowd: { scores: number[]; pct: number; mean: number; sd: number };
  iq: number; overall: string;
  benchmarks: { name: string; score: number; pct: number }[];
  selection: { grade: string; missed: string[]; extra: string[] };
  seeding: { grade: string; diffs: { id: string; mine: number; ref: number }[] };
  byes: { grade: string; exact: number };
  top25: { grade: string; misses: string[]; extras: string[]; biggest: { id: string; mine: number; ref: number }[] };
  picks: null | { grade: string; points: number; max: number; chalk: number; byRound: { correct: number; of: number }[]; champion: string | null; champHit: boolean };
  badges: Badge[];
}

export function gradeProjection(u: Universe, p: Projection, benchmarks: { name: string; ranked: string[] }[]): Report {
  const ref = referenceFor(u);
  const field = fieldOf(u, p.ranked, p.champs);
  const pts = points(p.ranked, field, ref);
  const crowd = crowdScores(u, ref);
  const mean = crowd.reduce((a, b) => a + b, 0) / crowd.length;
  const sd = Math.sqrt(crowd.reduce((a, b) => a + (b - mean) ** 2, 0) / crowd.length) || 1;
  const pct = percentile(crowd, pts.score);
  const bench = benchmarks.map((b) => {
    const s = points(b.ranked, fieldOf(u, b.ranked, u.champs), ref).score;
    return { name: b.name, score: s, pct: percentile(crowd, s) };
  });

  const refField = [...ref.seeds.entries()].sort((a, b) => a[1] - b[1]).map(([t]) => t);
  const missed = refField.filter((t) => !field.includes(t));
  const extra = field.filter((t) => !ref.seeds.has(t));
  const selGrade = ["A+", "B+", "C+", "D", "F"][missed.length] ?? "F";

  const diffs = field.map((t, i) => ({ id: t, mine: i + 1, ref: ref.seeds.get(t) ?? 0 })).filter((d) => d.ref && d.ref !== d.mine)
    .sort((a, b) => Math.abs(b.mine - b.ref) - Math.abs(a.mine - a.ref));
  const seedIdx = pts.field ? (2 * pts.exact + pts.within1) / (2 * pts.field) : 0;
  const seedGrade = scale(seedIdx, [0.2, 0.28, 0.35, 0.42, 0.5, 0.57, 0.64, 0.72, 0.8, 0.9]);

  const byesExact = field.slice(0, 4).filter((t, i) => ref.seeds.get(t) === i + 1).length;
  const byeGrade = ["D", "C", "B", "A-", "A+"][byesExact] ?? "D";

  const mine = new Map(p.ranked.slice(0, 25).map((t, i) => [t, i + 1]));
  const misses = [...ref.final.entries()].sort((a, b) => a[1] - b[1]).map(([t]) => t).filter((t) => !mine.has(t));
  const extras = [...mine.keys()].filter((t) => !ref.final.has(t));
  const biggest = [...mine.entries()].filter(([t]) => ref.final.has(t)).map(([t, m]) => ({ id: t, mine: m, ref: ref.final.get(t)! }))
    .filter((d) => d.mine !== d.ref).sort((a, b) => Math.abs(b.mine - b.ref) - Math.abs(a.mine - a.ref)).slice(0, 10);
  const topGrade = scale(pts.rankPts, [22, 26, 29, 32, 34, 36, 38, 40, 43, 46]);

  let picks: Report["picks"] = null;
  if (ref.wins && Object.keys(p.picks).length) {
    const byRound = ROUND_POINTS.map(() => ({ correct: 0, of: 0 }));
    let got = 0;
    for (const g of GAME_IDS) {
      const t = p.picks[g];
      if (!t) continue;
      const r = roundOf(g);
      byRound[r - 1]!.of++;
      const seed = ref.seeds.get(t);
      if (seed !== undefined && roundsWon(seed, ref.wins.get(t) ?? 0) >= r) { byRound[r - 1]!.correct++; got += ROUND_POINTS[r - 1]!; }
    }
    const chalk = chalkPoints(ref);
    const champion = p.picks.F ?? null;
    picks = {
      grade: scale(got / Math.max(chalk, 1), [0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 1.0, 1.1, 1.25, 1.5]),
      points: got, max: MAX_PICK_POINTS, chalk, byRound, champion,
      champHit: !!champion && (ref.wins.get(champion) ?? 0) >= (ref.seeds.get(champion)! <= 4 ? 3 : 4),
    };
  }

  const badges: Badge[] = [];
  if (pts.field === 12) badges.push({ icon: "🧩", name: "Perfect Field", text: "All twelve playoff teams. Not one miss.", good: true });
  if (byesExact === 4) badges.push({ icon: "👑", name: "Bye Week", text: "All four first-round byes, exactly right.", good: true });
  if (pts.exact >= 9) badges.push({ icon: "🎯", name: "Seed Sniper", text: `${pts.exact} of 12 seeds exact.`, good: true });
  if (pts.top25 >= 23) badges.push({ icon: "📋", name: "Committee Clone", text: `${pts.top25} of the committee's 25 in your top 25.`, good: true });
  const lastIn = refField.filter((t) => !Object.values(u.champs).includes(t)).at(-1);
  if (lastIn && field.includes(lastIn)) badges.push({ icon: "🫧", name: "Bubble Whisperer", text: `You had the committee's last at-large, ${u.byId.get(lastIn)?.name}.`, good: true });
  const model = bench.find((b) => b.name.startsWith("Summit"));
  if (model && u.actual && pts.score > model.score) badges.push({ icon: "🤖", name: "Beat the Machine", text: `You out-scored the Summit Committee model (${model.score}).`, good: true });
  const robot = bench.find((b) => b.name.startsWith("Index"));
  if (robot && pts.score < robot.score) badges.push({ icon: "🪫", name: "Robot Uprising", text: `Sorting by Summit Index would have scored ${robot.score}.`, good: false });
  if (extra.length >= 2) badges.push({ icon: "🌀", name: "Committee Contrarian", text: `${extra.length} playoff teams the committee left home.`, good: false });
  if (picks?.champHit) badges.push({ icon: "🏆", name: "Called It", text: "You picked the national champion.", good: true });

  return {
    ref, pts, field, crowd: { scores: crowd, pct, mean, sd }, iq: Math.round(100 + (15 * (pts.score - mean)) / sd),
    overall: letter(pct), benchmarks: bench,
    selection: { grade: selGrade, missed, extra },
    seeding: { grade: seedGrade, diffs: diffs.slice(0, 8) },
    byes: { grade: byeGrade, exact: byesExact },
    top25: { grade: topGrade, misses, extras, biggest },
    picks, badges,
  };
}

/** Points from always picking the better real seed (on the real bracket). */
function chalkPoints(ref: Reference): number {
  const bySeed = [...ref.seeds.entries()].sort((a, b) => a[1] - b[1]);
  const quota = [8, 4, 2, 1]; // teams that "win" each round under chalk (byes count as wins in round 1)
  let pts = 0;
  quota.forEach((q, r) => {
    for (const [t, s] of bySeed.slice(0, q)) {
      if (r === 0 && s <= 4) continue; // byes aren't picks
      if (roundsWon(s, ref.wins!.get(t) ?? 0) >= r + 1) pts += ROUND_POINTS[r]!;
    }
  });
  return pts;
}
