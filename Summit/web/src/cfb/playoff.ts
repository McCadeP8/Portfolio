/**
 * The College Football Playoff: field rules, bracket, sites, win odds and picks, for any field size.
 *
 *   12 teams (2024-2026): five highest-ranked conference champions + seven others, seeds 1-4 get byes
 *   24 teams (2027 on):    five highest-ranked conference champions + 19 others, seeds 1-8 get byes
 *   Seeds   2025 on: straight by ranking. 2024: the four highest-ranked champions got seeds 1-4.
 *   Bracket first round at the higher seed's stadium (lowest bye seed + 1 vs last, ...), byes meet the
 *           first-round winners (1 vs the 8/9 winner in the 12-team field, 1 vs 16/17 in the 24), then a
 *           fixed bracket: semis are the 1/4 side vs the 2/3 side.
 */

import type { Rules, Sheet, Site } from "./types";
import { STATE_LL, milesBetween } from "../cbb/format";

/** titleGames: conference championship games are played (they end after 2026; champions = standings leaders). */
export interface CfpFormat { teams: number; champs: number; byes: number; titleGames?: boolean }
export const FORMAT_12: CfpFormat = { teams: 12, champs: 5, byes: 4, titleGames: true };
export const FORMAT_24: CfpFormat = { teams: 24, champs: 5, byes: 8, titleGames: false };
/** First season of the 24-team playoff (keep in step with summit/cfb/model.py). */
export const FIRST_24_TEAM_SEASON = 2027;
export const formatFor = (season: number): CfpFormat => (season >= FIRST_24_TEAM_SEASON ? FORMAT_24 : FORMAT_12);

export function buildField(order: string[], champs: Set<string>, rules: Rules = "2025", fmt: CfpFormat = FORMAT_12): string[] {
  const autos = order.filter((t) => champs.has(t)).slice(0, fmt.champs);
  const autoSet = new Set(autos);
  const others = order.filter((t) => !autoSet.has(t)).slice(0, fmt.teams - autos.length);
  const inField = new Set([...autos, ...others]);
  let field = order.filter((t) => inField.has(t));
  if (rules === "2024") {
    const top = autos.slice(0, 4);
    field = [...top, ...field.filter((t) => !top.includes(t))];
  }
  return field;
}

/** A full ranking: the user's (or committee's) ranked teams, then everyone else by Summit Index. */
export function fullOrder(ranked: string[], teams: Sheet[]): string[] {
  const set = new Set(ranked);
  return [...ranked, ...[...teams].sort((a, b) => a.idx - b.idx).map((t) => t.id).filter((t) => !set.has(t))];
}

// --------------------------------------------------------------------------- bracket

/** Game ids: "{round}-{best seed slot}", rounds named from the end (F, SF, QF, then R1, R2...). */
export type GameId = string;
export type Picks = Partial<Record<GameId, string>>;

export interface BracketShape {
  fmt: CfpFormat;
  /** rounds in play order; games top to bottom as drawn */
  rounds: { name: string; games: GameId[] }[];
  /** every game in play order */
  ids: GameId[];
  feed: Record<GameId, [number | GameId, number | GameId]>;
  round: Record<GameId, number>;
  points: number[];
  maxPoints: number;
}

const ROUND_LABELS = (n: number) => Array.from({ length: n }, (_, i) => {
  const fromEnd = n - 1 - i;
  return fromEnd === 0 ? "Championship" : fromEnd === 1 ? "Semifinals" : fromEnd === 2 ? "Quarterfinals" : i === 0 ? "First Round" : "Second Round";
});
const ROUND_SHORT = (n: number) => Array.from({ length: n }, (_, i) => {
  const fromEnd = n - 1 - i;
  return fromEnd === 0 ? "F" : fromEnd === 1 ? "SF" : fromEnd === 2 ? "QF" : `R${i + 1}`;
});

const shapes = new Map<string, BracketShape>();
export function shapeFor(fmt: CfpFormat): BracketShape {
  const key = `${fmt.teams}/${fmt.byes}`;
  if (shapes.has(key)) return shapes.get(key)!;
  // round structure: seeds below the byes play first, then the byes enter; best slot vs worst slot each round
  const tiers = [fmt.teams - fmt.byes, fmt.byes];
  const raw: { enter: number[]; games: [number, number][] }[] = [];
  let hi = fmt.teams, alive: number[] = [], i = 0;
  while (i < tiers.length || alive.length > 1) {
    const ent = i < tiers.length ? Array.from({ length: tiers[i]! }, (_, k) => hi - tiers[i]! + 1 + k) : [];
    if (i < tiers.length) hi -= tiers[i]!;
    const slots = [...alive, ...ent].sort((a, b) => a - b);
    const games: [number, number][] = [];
    for (let k = 0; k < slots.length / 2; k++) games.push([slots[k]!, slots[slots.length - 1 - k]!]);
    raw.push({ enter: ent, games });
    alive = games.map(([a]) => a);
    i++;
  }
  const n = raw.length, short = ROUND_SHORT(n), labels = ROUND_LABELS(n);
  const idOf = (r: number, lab: number) => (short[r] === "F" ? "F" : `${short[r]}-${lab}`);
  const feed: BracketShape["feed"] = {}, round: BracketShape["round"] = {};
  raw.forEach((rd, r) => rd.games.forEach(([a, b]) => {
    const src = (lab: number): number | GameId => (rd.enter.includes(lab) ? lab : idOf(r - 1, lab));
    feed[idOf(r, a)] = [src(a), src(b)];
    round[idOf(r, a)] = r + 1;
  }));
  // drawing order: walk down from the title game
  const order: GameId[][] = raw.map(() => []);
  const walk = (g: GameId) => {
    const [x, y] = feed[g]!;
    for (const f of [x, y]) if (typeof f === "string") walk(f);
    order[round[g]! - 1]!.push(g);
  };
  walk("F");
  const rounds = order.map((games, r) => ({ name: labels[r]!, games: [...games].sort((p, q) => order[r]!.indexOf(p) - order[r]!.indexOf(q)) }));
  // the walk visits the top half first, so each round's list is already top to bottom
  const points = raw.map((_, r) => 10 * 2 ** r);
  const ids = raw.flatMap((rd, r) => rd.games.map(([a]) => idOf(r, a)));
  const maxPoints = raw.reduce((acc, rd, r) => acc + rd.games.length * points[r]!, 0);
  const shape = { fmt, rounds, ids, feed, round, points, maxPoints };
  shapes.set(key, shape);
  return shape;
}

export const roundOf = (sh: BracketShape, g: GameId) => sh.round[g] ?? 0;

export interface Sides { a: string | null; b: string | null; seedA: number | null; seedB: number | null }

/** Who plays in a game, given the field (seed order) and the picks/results so far. */
export function sides(sh: BracketShape, field: string[], g: GameId, winners: Picks): Sides {
  const one = (f: number | GameId): [string | null, number | null] => {
    if (typeof f === "number") return [field[f - 1] ?? null, f];
    const w = winners[f] ?? null;
    return [w, w ? field.indexOf(w) + 1 : null];
  };
  const fd = sh.feed[g];
  if (!fd) return { a: null, b: null, seedA: null, seedB: null };
  const [a, sa] = one(fd[0]);
  const [b, sb] = one(fd[1]);
  return { a, b, seedA: sa, seedB: sb };
}

/** Drop picks that no longer make sense (a picked team that isn't in that game anymore). */
export function prunePicks(sh: BracketShape, field: string[], picks: Picks): Picks {
  const out: Picks = {};
  for (const g of sh.ids) {
    const p = picks[g];
    if (!p) continue;
    const s = sides(sh, field, g, out);
    if (p === s.a || p === s.b) out[g] = p;
  }
  return out;
}

/** Real results from the schedule, as winners by game id (only when the field is the real one). */
export function realWinners(sh: BracketShape, field: string[], sites: Site[]): Picks {
  const out: Picks = {};
  for (const g of sh.ids) {
    const s = sides(sh, field, g, out);
    if (!s.a || !s.b) continue;
    const game = sites.find((x) => x.done && ((x.home === s.a && x.away === s.b) || (x.home === s.b && x.away === s.a)));
    if (game && game.hs != null && game.as != null) out[g] = game.hs > game.as ? game.home : game.away;
  }
  return out;
}

// --------------------------------------------------------------------------- sites

export interface GameSite { name: string; place: string; date: string | null }

/** Where each game is played. First round: the higher seed's stadium. Quarterfinal bowls: the real
 * assignment when that seed is the real one, otherwise the nearest open bowl (seed 1 chooses first). */
export function siteMap(sh: BracketShape, field: string[], sites: Site[], byId: Map<string, Sheet>): Map<GameId, GameSite> {
  const out = new Map<GameId, GameSite>();
  const nR = sh.rounds.length;
  const r1 = sites.filter((s) => s.round === 1);
  for (const g of sh.rounds[0]!.games) {
    const k = sh.feed[g]![0] as number;
    const t = byId.get(field[k - 1] ?? "");
    const real = r1.find((s) => s.home === t?.id);
    out.set(g, { name: t?.venue ?? "Campus site", place: t?.city ? `${t.city}${t.state ? `, ${t.state}` : ""}` : "home of the higher seed", date: real?.date ?? r1[0]?.date ?? null });
  }
  // The schedule's sites only cover the 12-team bracket (round 2 = quarterfinal bowls).
  if (sh.fmt.teams !== 12) return out;
  const qf = sites.filter((s) => s.round === 2);
  const free = new Set(qf.map((_, i) => i));
  for (const k of [1, 2, 3, 4]) {
    const tid = field[k - 1];
    const t = tid ? byId.get(tid) : undefined;
    let pick = qf.findIndex((s, i) => free.has(i) && (s.home === tid || s.away === tid));
    if (pick < 0) {
      const ll = t?.state ? STATE_LL[t.state] : undefined;
      let best = Infinity;
      qf.forEach((s, i) => {
        if (!free.has(i)) return;
        const sl = s.st ? STATE_LL[s.st] : undefined;
        const d = ll && sl ? milesBetween(ll, sl) : 0;
        if (d < best) { best = d; pick = i; }
      });
    }
    if (pick >= 0) {
      free.delete(pick);
      const s = qf[pick]!;
      out.set(`QF-${k}`, { name: bowlName(s), place: `${s.venue}, ${s.city}`, date: s.date });
    }
  }
  const sf = sites.filter((s) => s.round === 3);
  // semifinal bowls: the real pairing once known, otherwise listed in schedule order
  sf.forEach((s, i) => out.set(`SF-${i + 1}`, { name: bowlName(s), place: `${s.venue}, ${s.city}`, date: s.date }));
  const f = sites.find((s) => s.round === 4);
  if (f) out.set("F", { name: "National Championship", place: `${f.venue}, ${f.city}`, date: f.date });
  void nR;
  return out;
}

export function bowlName(s: Site): string {
  const b = s.bowl ?? s.note;
  const m = b.match(/(Rose|Sugar|Orange|Cotton|Fiesta|Peach) Bowl/);
  return m ? `${m[1]} Bowl` : b.replace(/^College Football Playoff /, "");
}

// --------------------------------------------------------------------------- win odds

export function normCdf(x: number) {
  const t = 1 / (1 + 0.2316419 * Math.abs(x));
  const d = 0.3989423 * Math.exp((-x * x) / 2);
  const p = d * t * (0.3193815 + t * (-0.3565638 + t * (1.781478 + t * (-1.821256 + t * 1.330274))));
  return x > 0 ? 1 - p : p;
}

/** P(a beats b). `edge` = home edge in points for a (+hca at a's stadium, 0 neutral). */
export function matchup(a: Pick<Sheet, "power">, b: Pick<Sheet, "power">, sd: number, edge = 0) {
  const margin = a.power - b.power + edge;
  return { margin, p: normCdf(margin / sd) };
}

export function gameProb(sh: BracketShape, g: GameId, s: Sides, byId: Map<string, Sheet>, sd: number, hca: number): number | null {
  const A = s.a ? byId.get(s.a) : undefined, B = s.b ? byId.get(s.b) : undefined;
  if (!A || !B) return null;
  const edge = roundOf(sh, g) === 1 ? ((s.seedA ?? 99) < (s.seedB ?? 99) ? hca : -hca) : 0;
  return matchup(A, B, sd, edge).p;
}

export interface Odds {
  /** P(team plays in round r), r = 1..rounds (a bye counts as reaching the round after it) */
  reach: number[];
  qf: number; sf: number; final: number; title: number;
}

/** Monte Carlo of the bracket: P(team reaches each round and wins it all). */
export function bracketOdds(sh: BracketShape, field: string[], byId: Map<string, Sheet>, sd: number, hca: number, fixed: Picks = {}, n = 8000) {
  const R = sh.rounds.length;
  const wins = new Map<string, number[]>(field.map((t) => [t, Array(R).fill(0)]));
  let seed = 12345;
  const rnd = () => { seed = (seed * 1103515245 + 12345) & 0x7fffffff; return seed / 0x7fffffff; };
  for (let i = 0; i < n; i++) {
    const w: Picks = {};
    for (const g of sh.ids) {
      const s = sides(sh, field, g, w);
      if (!s.a || !s.b) continue;
      if (fixed[g]) { w[g] = fixed[g]; continue; }
      const p = gameProb(sh, g, s, byId, sd, hca) ?? 0.5;
      w[g] = rnd() < p ? s.a : s.b;
    }
    for (const g of sh.ids) {
      const t = w[g];
      if (t) wins.get(t)![roundOf(sh, g) - 1]! += 1;
    }
  }
  const out = new Map<string, Odds>();
  field.forEach((t, i) => {
    const c = wins.get(t)!;
    const entry = i < sh.fmt.byes ? 2 : 1;
    const reach = Array.from({ length: R }, (_, r) => (r + 1 <= entry ? 1 : c[r - 1]! / n));
    const at = (fromEnd: number) => reach[R - 1 - fromEnd] ?? 1;
    out.set(t, { reach, qf: at(2), sf: at(1), final: at(0), title: c[R - 1]! / n });
  });
  return out;
}

/** Wins in the real playoff → rounds won (a bye counts as a first-round win). */
export function roundsWon(seed: number, wins: number, byes: number): number {
  return wins + (seed <= byes ? 1 : 0);
}

export const STATE_COORDS = STATE_LL;
export { milesBetween };
