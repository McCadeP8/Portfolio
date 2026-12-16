/**
 * Bracket engine: overall seed list -> seed lines (with Opening Round pairs) -> regions -> pods.
 *
 * Seed lines mirror summit/cbb/model.py `seed_lines` exactly, so the Python backtest and the
 * site's brackets agree. Region placement follows the committee's principles in a simplified form:
 *   - S-curve balance (snake order across regions)
 *   - teams from one conference kept apart: never in the same pod, and as late as possible
 *   - the top four teams of a conference (seeds 1-4) in four different regions
 *   - geography for the protected seeds (1-4 lines): closer regional sites preferred
 *   - host schools can't play at their own site
 * Pods: each protected seed, best first, takes the closest first/second-round site with room.
 */

import type { Sheet } from "./types";
import {
  BRACKET_ORDER, OPENING_SITES, PODS, POD_SITES, REGIONALS, STATE_LL, milesBetween,
  type RegionSite, type Site,
} from "./format";

export interface Slot {
  /** 1 team, or 2 for an Opening Round pair (better team first) */
  teams: string[];
  line: number;
  /** 1..64, position on the S-curve */
  slot: number;
  playin: boolean;
  kind: "auto" | "al" | null;
}

/** Overall seed list (best first) -> 64 bracket slots. Port of model.seed_lines. */
export function seedLines(order: string[], autos: Set<string>, playAuto: number, playAl: number): Slot[] {
  const aq = playAuto ? order.filter((t) => autos.has(t)).slice(-playAuto) : [];
  const al = playAl ? order.filter((t) => !autos.has(t)).slice(-playAl) : [];
  const partner = new Map<string, string>();
  for (const grp of [aq, al]) {
    for (let i = 0; i + 1 < grp.length; i += 2) {
      partner.set(grp[i]!, grp[i + 1]!);
      partner.set(grp[i + 1]!, grp[i]!);
    }
  }
  const seen = new Set<string>();
  const slots: Slot[] = [];
  for (const t of order) {
    if (seen.has(t)) continue;
    const p = partner.get(t);
    const pair = p ? [t, p] : [t];
    pair.forEach((x) => seen.add(x));
    const i = slots.length;
    slots.push({
      teams: pair, slot: i + 1, line: Math.floor(i / 4) + 1, playin: pair.length > 1,
      kind: pair.length > 1 ? (autos.has(t) ? "auto" : "al") : null,
    });
  }
  return slots;
}

/** team id -> seed line, from a slot list */
export function seedMap(slots: Slot[]): Map<string, number> {
  const m = new Map<string, number>();
  for (const s of slots) for (const t of s.teams) m.set(t, s.line);
  return m;
}

// --------------------------------------------------------------------------- regions

export interface RegionOut {
  name: string;
  site: RegionSite | null;
  /** slot occupying each seed line (index 0 = 1 seed) */
  byLine: Slot[];
  /** pod sites, index matches PODS */
  pods: (Site | null)[];
}

export interface OpeningGame { key: string; slot: Slot; region: number; site: Site | null; date: string | null }

export interface Bracket {
  regions: RegionOut[];
  /** Final Four pairings: [[a, b], [c, d]] region indexes */
  semis: [number, number][];
  opening: OpeningGame[];
  issues: string[];
  /** team id -> region index */
  regionOf: Map<string, number>;
}

export interface BracketCtx {
  byId: Map<string, Sheet>;
  regionNames: string[];
  geo: boolean;
  /** state per team id (for geography) */
  stateOf: (id: string) => string | null;
  /** user moves: slot number -> region index */
  overrides?: Record<number, number>;
  /** user choice of region for the 1 seeds: overall rank (0-3) -> region name */
  oneSeeds?: Record<number, string>;
  /** which of FF_PAIRINGS (default 0) */
  ff?: number;
}

const posOf = (line: number) => BRACKET_ORDER.indexOf(line);

/**
 * The three possible Final Four pairings. Each is [left half, right half] of the printed bracket
 * (the right half is drawn right to left). The committee picks one; the default puts South and West together.
 */
export const FF_PAIRINGS: string[][][] = [
  [["East", "Midwest"], ["South", "West"]],
  [["East", "South"], ["Midwest", "West"]],
  [["East", "West"], ["Midwest", "South"]],
];

/** Schools that can't play on Sunday (BYU): Thu/Sat pods and a Thu/Sat regional only. */
export const NO_SUNDAY = new Set(["252"]);
const sundayRegion = (site: RegionSite | null) => !!site && site.days.includes("Sun");

/** Round in which two lines in the same region would first meet (1 = first round ... 4 = regional final). */
export function meetRound(lineA: number, lineB: number): number {
  const a = posOf(lineA), b = posOf(lineB);
  for (let r = 1; r <= 4; r++) if (a >> r === b >> r) return r;
  return 4;
}

const PERMS: number[][] = (() => {
  const out: number[][] = [];
  const rec = (cur: number[], rest: number[]) => {
    if (!rest.length) out.push(cur);
    rest.forEach((x, i) => rec([...cur, x], [...rest.slice(0, i), ...rest.slice(i + 1)]));
  };
  rec([], [0, 1, 2, 3]);
  return out;
})();

export function buildBracket(slots: Slot[], ctx: BracketCtx): Bracket {
  const { byId, geo } = ctx;
  const conf = (id: string) => byId.get(id)?.conf ?? "";
  const ll = (id: string): [number, number] | null => {
    const st = ctx.stateOf(id);
    return st && STATE_LL[st] ? STATE_LL[st] : null;
  };
  const slotLL = (s: Slot) => ll(s.teams[0]!);

  // Regions: with geography, the best 1 seed takes the closest regional, and so on.
  const regionSites: (RegionSite | null)[] = [null, null, null, null];
  const names = [...ctx.regionNames];
  const top = slots.slice(0, 4);
  const halves = FF_PAIRINGS[ctx.ff ?? 0] ?? FF_PAIRINGS[0]!;
  const halfOf = (name: string) => halves.findIndex((h) => h.includes(name));
  const chosen = new Map<number, string>();
  for (const [k, v] of Object.entries(ctx.oneSeeds ?? {})) {
    if ([...chosen.values()].includes(v) || !names.includes(v)) continue;
    chosen.set(Number(k), v);
  }
  if (geo) {
    const left = REGIONALS.filter((r) => ![...chosen.values()].includes(r.region));
    let firstHalf = chosen.has(0) ? halfOf(chosen.get(0)!) : -1;
    top.forEach((s, i) => {
      let pick: RegionSite;
      if (chosen.has(i)) {
        pick = REGIONALS.find((r) => r.region === chosen.get(i))!;
      } else {
        // #1 and #2 overall in opposite halves of the bracket; #1 meets #4 and #2 meets #3 in the semis.
        const wantHalf = i === 0 || firstHalf < 0 ? -1 : i === 3 ? firstHalf : 1 - firstHalf;
        const inHalf = (r: RegionSite) => wantHalf < 0 || halfOf(r.region) === wantHalf;
        const p = slotLL(s);
        const ok = left.filter((r) => inHalf(r) && !s.teams.some((t) => r.hosts.includes(t)) && !(s.teams.some((t) => NO_SUNDAY.has(t)) && sundayRegion(r)));
        const pool = ok.length ? ok : left.filter(inHalf).length ? left.filter(inHalf) : left;
        pick = p ? pool.reduce((a, b) => (milesBetween(p, [a.lat, a.lon]) <= milesBetween(p, [b.lat, b.lon]) ? a : b)) : pool[0]!;
        left.splice(left.indexOf(pick), 1);
      }
      if (i === 0) firstHalf = halfOf(pick.region);
      regionSites[i] = pick;
      names[i] = pick.region;
    });
  } else if (chosen.size) {
    const rest = names.filter((n) => ![...chosen.values()].includes(n));
    for (let i = 0; i < 4; i++) names[i] = chosen.get(i) ?? rest.shift()!;
  }
  // region index i = the region of the i-th best 1 seed ("rank")
  const regions: RegionOut[] = names.map((name, i) => ({ name, site: regionSites[i] ?? null, byLine: [], pods: [null, null, null, null] }));
  const regionOf = new Map<string, number>();

  const issues: string[] = [];
  const placed: { slot: Slot; region: number }[] = [];

  for (let line = 1; line <= 16; line++) {
    const onLine = slots.filter((s) => s.line === line);
    let best: number[] = [0, 1, 2, 3];
    let bestCost = Infinity;
    for (const perm of PERMS) {
      let cost = 0;
      let ok = true;
      onLine.forEach((s, k) => {
        const r = perm[k]!;
        const forced = ctx.overrides?.[s.slot];
        if (forced !== undefined && line > 1 && forced !== r) ok = false;
        if (line === 1 && r !== k) cost += 1e6;
        const target = line % 2 === 1 ? k : 3 - k;
        cost += Math.abs(r - target) * (line <= 4 ? 3 : 2);
        for (const p of placed) {
          if (p.region !== r) continue;
          for (const t of s.teams) {
            for (const u of p.slot.teams) {
              if (!conf(t) || conf(t) !== conf(u) || conf(t) === "Ind") continue;
              const m = meetRound(line, p.slot.line);
              cost += m === 1 ? 1000 : m === 2 ? 120 : m === 3 ? 30 : 6;
              if (line <= 4 && p.slot.line <= 4) cost += 40;
            }
          }
        }
        const site = regions[r]!.site;
        if (geo && site && line <= 4) {
          const p = slotLL(s);
          if (p) cost += (milesBetween(p, [site.lat, site.lon]) / 1000) * 1.5;
        }
        if (site && s.teams.some((t) => site.hosts.includes(t))) cost += 500;
        if (s.teams.some((t) => NO_SUNDAY.has(t)) && sundayRegion(site ?? REGIONALS.find((x) => x.region === regions[r]!.name) ?? null)) cost += 5000;
      });
      if (ok && cost < bestCost) { bestCost = cost; best = perm; }
    }
    onLine.forEach((s, k) => {
      const r = best[k] ?? k;
      regions[r]!.byLine[line - 1] = s;
      placed.push({ slot: s, region: r });
      s.teams.forEach((t) => regionOf.set(t, r));
    });
  }

  // Conference conflicts left over (reported, not hidden).
  for (let r = 0; r < 4; r++) {
    const ss = regions[r]!.byLine.filter(Boolean);
    const reg = regions[r]!;
    for (let i = 0; i < ss.length; i++) {
      for (let j = i + 1; j < ss.length; j++) {
        const si = ss[i]!, sj = ss[j]!;
        for (const t of si.teams) for (const u of sj.teams) {
          if (!conf(t) || conf(t) !== conf(u)) continue;
          const m = meetRound(si.line, sj.line);
          if (m <= 2) {
            issues.push(`${byId.get(t)?.name} and ${byId.get(u)?.name} (${conf(t)}) could meet in the ${m === 1 ? "First" : "Second"} Round (${reg.name}).`);
          } else if (si.line <= 4 && sj.line <= 4) {
            issues.push(`${byId.get(t)?.name} and ${byId.get(u)?.name} (${conf(t)}) are both top-4 seeds in the ${reg.name}.`);
          }
        }
      }
    }
  }

  // Pods: protected seeds, best first, take the closest open site.
  if (geo) {
    const used = new Map<string, number>();
    const protectedSlots = slots.filter((s) => s.line <= 4);
    for (const s of protectedSlots) {
      const reg = regions[regionOf.get(s.teams[0]!)!]!;
      const podIdx = PODS.findIndex((p) => p[0] === s.line);
      const podTeams = PODS[podIdx]!.flatMap((ln) => reg.byLine[ln - 1]?.teams ?? []);
      const p = slotLL(s);
      const noSun = podTeams.some((t) => NO_SUNDAY.has(t));
      const open = POD_SITES.filter((x) => (used.get(x.key) ?? 0) < 2 && !podTeams.some((t) => x.hosts.includes(t)) && !(noSun && x.days.includes("Sun")));
      const pool = open.length ? open : POD_SITES.filter((x) => (used.get(x.key) ?? 0) < 2);
      const pick = p ? pool.reduce((a, b) => (milesBetween(p, [a.lat, a.lon]) <= milesBetween(p, [b.lat, b.lon]) ? a : b)) : pool[0]!;
      used.set(pick.key, (used.get(pick.key) ?? 0) + 1);
      reg.pods[podIdx] = pick;
    }
  }

  // Sunday rule check (reported, not hidden).
  for (const id of NO_SUNDAY) {
    const r = regionOf.get(id);
    if (r === undefined) continue;
    const reg = regions[r]!;
    const line = slots.find((s) => s.teams.includes(id))?.line ?? 0;
    const pod = reg.pods[PODS.findIndex((p) => p.includes(line))];
    const regSite = reg.site ?? REGIONALS.find((x) => x.region === reg.name) ?? null;
    if (sundayRegion(regSite) || pod?.days.includes("Sun")) issues.push(`${byId.get(id)?.name} can't play on Sunday but is in a Sunday ${pod?.days.includes("Sun") ? "pod" : "regional"} (${reg.name}).`);
  }

  // Opening Round games: Tuesday feeds Thursday pods, Wednesday feeds Friday pods.
  const opening: OpeningGame[] = [];
  const load = new Map<string, number>();
  for (const s of slots.filter((x) => x.playin)) {
    const r = regionOf.get(s.teams[0]!)!;
    let site: Site | null = null;
    let date: string | null = null;
    if (geo) {
      const pts = s.teams.map(ll).filter(Boolean) as [number, number][];
      const c: [number, number] | null = pts.length ? [pts.reduce((a, b) => a + b[0], 0) / pts.length, pts.reduce((a, b) => a + b[1], 0) / pts.length] : null;
      const pod = regions[r]!.pods[PODS.findIndex((p) => p.includes(s.line))];
      const dayIdx = pod?.days.startsWith("Thu") ? 0 : 1;
      const sorted = [...OPENING_SITES].sort((a, b) => (c ? milesBetween(c, [a.lat, a.lon]) - milesBetween(c, [b.lat, b.lon]) : 0));
      const st = sorted.find((x) => (load.get(x.key) ?? 0) < 6) ?? sorted[0]!;
      site = st;
      load.set(st.key, (load.get(st.key) ?? 0) + 1);
      date = st.dates[dayIdx]!;
    }
    opening.push({ key: `OR-${s.slot}`, slot: s, region: r, site, date });
  }

  // Final Four pairings follow the bracket halves when the region names allow it.
  const idxOf = (n: string) => regions.findIndex((r) => r.name === n);
  const byName = halves.map((h) => h.map(idxOf));
  const semis: [number, number][] = byName.every((h) => h.every((x) => x >= 0))
    ? byName.map((h) => [Math.min(h[0]!, h[1]!), Math.max(h[0]!, h[1]!)] as [number, number])
    : [[0, 3], [1, 2]];
  if (semis.some(([a, c]) => (a === 0 && c === 1))) issues.push("The top two overall seeds could meet in the Final Four (the committee keeps them apart).");
  return { regions, semis, opening, issues, regionOf };
}

// --------------------------------------------------------------------------- games + picks

export type Picks = Record<string, string>;

/** Game ids: OR-{slot}, R{region}-{round}-{i} (round 1..4), FF-0, FF-1, CH. */
export function regionGameId(r: number, round: number, i: number) { return `R${r}-${round}-${i}`; }

/** The team (or unresolved pair) that fills a seed position in round 1. */
export function slotEntrant(b: Bracket, slot: Slot | undefined, picks: Picks): string[] {
  if (!slot) return [];
  if (!slot.playin) return slot.teams;
  const w = picks[`OR-${slot.slot}`];
  return w && slot.teams.includes(w) ? [w] : slot.teams;
}

/** Entrants of a game: each side is a list (one team, or the two teams still in an Opening Round game). */
export function gameSides(b: Bracket, id: string, picks: Picks): [string[], string[]] {
  if (id.startsWith("OR-")) {
    const g = b.opening.find((o) => o.key === id)!;
    return [[g.slot.teams[0]!], [g.slot.teams[1]!]];
  }
  const winnerOf = (gid: string): string[] => {
    const w = picks[gid];
    return w ? [w] : [];
  };
  if (id === "CH") return [winnerOf("FF-0"), winnerOf("FF-1")];
  if (id.startsWith("FF-")) {
    const [a, c] = b.semis[Number(id.slice(3))]!;
    return [winnerOf(regionGameId(a, 4, 0)), winnerOf(regionGameId(c, 4, 0))];
  }
  const [, rs, ks, is] = id.match(/^R(\d)-(\d)-(\d+)$/)!;
  const r = Number(rs), k = Number(ks), i = Number(is);
  if (k === 1) {
    const lineA = BRACKET_ORDER[2 * i]!, lineB = BRACKET_ORDER[2 * i + 1]!;
    const reg = b.regions[r]!;
    return [slotEntrant(b, reg.byLine[lineA - 1], picks), slotEntrant(b, reg.byLine[lineB - 1], picks)];
  }
  return [winnerOf(regionGameId(r, k - 1, 2 * i)), winnerOf(regionGameId(r, k - 1, 2 * i + 1))];
}

/** Every game id in play order. */
export function allGameIds(b: Bracket): string[] {
  const ids = b.opening.map((o) => o.key);
  for (let k = 1; k <= 4; k++) for (let r = 0; r < 4; r++) for (let i = 0; i < 8 >> (k - 1); i++) ids.push(regionGameId(r, k, i));
  return [...ids, "FF-0", "FF-1", "CH"];
}

/** Drop picks that are no longer possible (after a pick upstream changed). */
export function prunePicks(b: Bracket, picks: Picks): Picks {
  const out: Picks = {};
  for (const id of allGameIds(b)) {
    const w = picks[id];
    if (!w) continue;
    const [a, c] = gameSides(b, id, out);
    if (a.includes(w) || c.includes(w)) out[id] = w;
  }
  return out;
}

/** Number of tournament wins each pick implies (round-of-64 win = 1 ... title = 6). */
export function pickedWins(picks: Picks): Map<string, number> {
  const m = new Map<string, number>();
  for (const [id, t] of Object.entries(picks)) {
    if (id.startsWith("OR-")) continue;
    const round = id === "CH" ? 6 : id.startsWith("FF-") ? 5 : Number(id.split("-")[1]);
    m.set(t, Math.max(m.get(t) ?? 0, round));
  }
  return m;
}

// --------------------------------------------------------------------------- win probability

export function erf(x: number) {
  const s = Math.sign(x);
  x = Math.abs(x);
  const t = 1 / (1 + 0.3275911 * x);
  const y = 1 - ((((1.061405429 * t - 1.453152027) * t + 1.421413741) * t - 0.284496736) * t + 0.254829592) * t * Math.exp(-x * x);
  return s * y;
}
export const normCdf = (z: number) => 0.5 * (1 + erf(z / Math.SQRT2));

/** Neutral-site margin (points) of a over b, and a's win probability. `edge` = a's venue edge in points. */
export function matchup(a: Sheet, b: Sheet, sd: number, edge = 0) {
  const margin = ((a.adjem - b.adjem) * (a.adjt + b.adjt)) / 200 + edge;
  return { margin, p: normCdf(margin / sd) };
}
