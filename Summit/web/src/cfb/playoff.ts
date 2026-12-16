/**
 * The 12-team College Football Playoff: field rules, bracket, sites, win odds and picks.
 *
 *   Field   the five highest-ranked conference champions + the seven highest-ranked other teams
 *   Seeds   2025 on: straight by ranking. 2024: the four highest-ranked champions got seeds 1-4.
 *   Byes    seeds 1-4 skip the first round
 *   Bracket first round at the higher seed's stadium (5v12, 6v11, 7v10, 8v9), quarterfinals in
 *           bowls (1 vs 8/9, 2 vs 7/10, 3 vs 6/11, 4 vs 5/12), semis 1/4 side vs 2/3 side, title
 */

import type { Rules, Sheet, Site } from "./types";
import { STATE_LL, milesBetween } from "../cbb/format";

export const ROUND_NAMES = ["First Round", "Quarterfinals", "Semifinals", "Championship"];
export const ROUND_POINTS = [10, 20, 40, 80];
export const MAX_PICK_POINTS = 4 * 10 + 4 * 20 + 2 * 40 + 80;

export function buildField(order: string[], champs: Set<string>, rules: Rules = "2025", n = 12, nChamps = 5): string[] {
  const autos = order.filter((t) => champs.has(t)).slice(0, nChamps);
  const autoSet = new Set(autos);
  const others = order.filter((t) => !autoSet.has(t)).slice(0, n - autos.length);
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

export type GameId = "R1-5" | "R1-6" | "R1-7" | "R1-8" | "QF-1" | "QF-2" | "QF-3" | "QF-4" | "SF-1" | "SF-2" | "F";
export const GAME_IDS: GameId[] = ["R1-8", "R1-5", "R1-7", "R1-6", "QF-1", "QF-4", "QF-2", "QF-3", "SF-1", "SF-2", "F"];
export type Picks = Partial<Record<GameId, string>>;

export const roundOf = (g: GameId): 1 | 2 | 3 | 4 => (g.startsWith("R1") ? 1 : g.startsWith("QF") ? 2 : g.startsWith("SF") ? 3 : 4);

/** Feeders of each game: either a seed number or another game. */
const FEED: Record<GameId, [number | GameId, number | GameId]> = {
  "R1-5": [5, 12], "R1-6": [6, 11], "R1-7": [7, 10], "R1-8": [8, 9],
  "QF-1": [1, "R1-8"], "QF-2": [2, "R1-7"], "QF-3": [3, "R1-6"], "QF-4": [4, "R1-5"],
  "SF-1": ["QF-1", "QF-4"], "SF-2": ["QF-2", "QF-3"], F: ["SF-1", "SF-2"],
};

export interface Sides { a: string | null; b: string | null; seedA: number | null; seedB: number | null }

/** Who plays in a game, given the field (seed order) and the picks/results so far. */
export function sides(field: string[], g: GameId, winners: Picks): Sides {
  const one = (f: number | GameId): [string | null, number | null] => {
    if (typeof f === "number") return [field[f - 1] ?? null, f];
    const w = winners[f] ?? null;
    return [w, w ? field.indexOf(w) + 1 : null];
  };
  const [a, sa] = one(FEED[g][0]);
  const [b, sb] = one(FEED[g][1]);
  return { a, b, seedA: sa, seedB: sb };
}

/** Drop picks that no longer make sense (a picked team that isn't in that game anymore). */
export function prunePicks(field: string[], picks: Picks): Picks {
  const out: Picks = {};
  for (const g of GAME_IDS) {
    const p = picks[g];
    if (!p) continue;
    const s = sides(field, g, out);
    if (p === s.a || p === s.b) out[g] = p;
  }
  return out;
}

/** Real results from the schedule, as winners by game id (only when the field is the real one). */
export function realWinners(field: string[], sites: Site[]): Picks {
  const out: Picks = {};
  for (const g of GAME_IDS) {
    const s = sides(field, g, out);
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
export function siteMap(field: string[], sites: Site[], byId: Map<string, Sheet>): Map<GameId, GameSite> {
  const out = new Map<GameId, GameSite>();
  const r1 = sites.filter((s) => s.round === 1);
  for (const k of [5, 6, 7, 8]) {
    const t = byId.get(field[k - 1] ?? "");
    const real = r1.find((s) => s.home === t?.id);
    out.set(`R1-${k}` as GameId, { name: t?.venue ?? "Campus site", place: t?.city ? `${t.city}${t.state ? `, ${t.state}` : ""}` : "home of the higher seed", date: real?.date ?? r1[0]?.date ?? null });
  }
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
      out.set(`QF-${k}` as GameId, { name: bowlName(s), place: `${s.venue}, ${s.city}`, date: s.date });
    }
  }
  const sf = sites.filter((s) => s.round === 3);
  // semifinal bowls: the real pairing once known, otherwise listed in schedule order
  sf.forEach((s, i) => out.set(`SF-${i + 1}` as GameId, { name: bowlName(s), place: `${s.venue}, ${s.city}`, date: s.date }));
  const f = sites.find((s) => s.round === 4);
  if (f) out.set("F", { name: "National Championship", place: `${f.venue}, ${f.city}`, date: f.date });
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

export function gameProb(field: string[], g: GameId, s: Sides, byId: Map<string, Sheet>, sd: number, hca: number): number | null {
  const A = s.a ? byId.get(s.a) : undefined, B = s.b ? byId.get(s.b) : undefined;
  if (!A || !B) return null;
  const edge = roundOf(g) === 1 ? ((s.seedA ?? 99) < (s.seedB ?? 99) ? hca : -hca) : 0;
  void field;
  return matchup(A, B, sd, edge).p;
}

/** Monte Carlo of the bracket: P(team reaches the quarterfinals, semis, title game, wins it). */
export function bracketOdds(field: string[], byId: Map<string, Sheet>, sd: number, hca: number, fixed: Picks = {}, n = 8000) {
  const reach = new Map<string, number[]>(field.map((t) => [t, [0, 0, 0, 0]]));
  let seed = 12345;
  const rnd = () => { seed = (seed * 1103515245 + 12345) & 0x7fffffff; return seed / 0x7fffffff; };
  for (let i = 0; i < n; i++) {
    const w: Picks = {};
    for (const g of GAME_IDS) {
      const s = sides(field, g, w);
      if (!s.a || !s.b) continue;
      if (fixed[g]) { w[g] = fixed[g]; continue; }
      const p = gameProb(field, g, s, byId, sd, hca) ?? 0.5;
      w[g] = rnd() < p ? s.a : s.b;
    }
    for (const g of GAME_IDS) {
      const t = w[g];
      if (!t) continue;
      const r = roundOf(g);
      // winning round r means reaching round r+1 (index r); round 4 win = champion
      reach.get(t)![r - 1]! += 1;
    }
  }
  const out = new Map<string, { qf: number; sf: number; final: number; title: number }>();
  field.forEach((t, i) => {
    const c = reach.get(t)!;
    const bye = i < 4;
    out.set(t, { qf: bye ? 1 : c[0]! / n, sf: c[1]! / n, final: c[2]! / n, title: c[3]! / n });
  });
  return out;
}

/** Wins in the real playoff → rounds reached (a bye counts as a first-round win). */
export function roundsWon(seed: number, wins: number): number {
  return wins + (seed <= 4 ? 1 : 0);
}

export const STATE_COORDS = STATE_LL;
export { milesBetween };
