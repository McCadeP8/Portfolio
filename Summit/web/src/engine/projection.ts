/** "What if" results for upcoming games, and plain-English notes on what they change. */
import type { Game, SeasonData } from "./types";
import { rateSeason } from "./rating";
import { buildBracket } from "./playoff";

type Result = ReturnType<typeof rateSeason>;

export function upcomingGames(data: SeasonData): Game[] {
  return data.games.filter((g) => !g.done && g.home !== "TBD" && g.away !== "TBD")
    .sort((a, b) => a.date.localeCompare(b.date));
}

/** Default margin (home perspective): the Vegas spread if there is one, else the rating gap. */
export function defaultMargin(g: Game, result: Result): number {
  if (g.spread != null) return Math.round(-g.spread) || 1;
  const h = result.byId.get(g.home)!, a = result.byId.get(g.away)!;
  return h.rating >= a.rating ? 7 : -7;
}

/** Copy of the season with the given games marked final at the given margins. */
export function withResults(data: SeasonData, margins: Record<string, number>): SeasonData {
  return {
    ...data,
    games: data.games.map((g) => {
      const m = margins[g.id];
      if (m == null || m === 0) return g;
      const base = 24;
      return { ...g, done: true, hs: base + Math.max(m, 0), as: base + Math.max(-m, 0) };
    }),
  };
}

export interface Note { kind: "result" | "top" | "cfp" | "move" | "poll"; text: string }

export function compare(dataBefore: SeasonData, before: Result, dataAfter: SeasonData, after: Result): Note[] {
  const notes: Note[] = [];
  const name = (id: string) => after.byId.get(id)!.team.name;

  if (before.teams[0]!.team.id !== after.teams[0]!.team.id)
    notes.push({ kind: "top", text: `${after.teams[0]!.team.name} takes over #1 from ${before.teams[0]!.team.name}.` });

  // Playoff field
  const bb = buildBracket(dataBefore, before.teams);
  const ba = buildBracket(dataAfter, after.teams);
  const seedOf = (b: typeof bb, id: string) => b.seeds.find((s) => s.team.team.id === id)?.seed;
  const ids = new Set([...bb.seeds, ...ba.seeds].map((s) => s.team.team.id));
  const cfp: Note[] = [];
  for (const id of ids) {
    const s0 = seedOf(bb, id), s1 = seedOf(ba, id);
    if (s0 && !s1) cfp.push({ kind: "cfp", text: `${name(id)} drops out of the playoff (was the #${s0} seed).` });
    else if (!s0 && s1) {
      const champ = ba.seeds.find((s) => s.team.team.id === id)!;
      cfp.push({ kind: "cfp", text: `${name(id)} moves into the playoff as the #${s1} seed${champ.autoBid ? " on a conference auto-bid" : ""}.` });
    } else if (s0 && s1 && s0 !== s1) {
      const bye = s1 <= 4 && s0 > 4 ? " and earns a first-round bye" : s0 <= 4 && s1 > 4 ? " and loses its bye" : "";
      cfp.push({ kind: "cfp", text: `${name(id)} goes from the #${s0} seed to #${s1}${bye}.` });
    }
  }
  cfp.sort((a, b) => a.text.localeCompare(b.text));
  notes.push(...cfp);

  // Conference champions decided
  for (const c of ba.champions) {
    const prev = bb.champions.find((x) => x.conf === c.conf);
    if (c.status === "won" && prev && prev.team.team.id !== c.team.team.id)
      notes.push({ kind: "cfp", text: `${c.team.team.name} wins the ${c.conf} title (we had projected ${prev.team.team.name}).` });
  }

  // Ranking moves (top 30 before or after)
  const moves = after.teams
    .map((t) => ({ t, from: before.byId.get(t.team.id)!.rank, to: t.rank }))
    .filter((m) => (m.from <= 30 || m.to <= 30) && Math.abs(m.from - m.to) >= 2)
    .sort((a, b) => Math.abs(b.from - b.to) - Math.abs(a.from - a.to))
    .slice(0, 10);
  for (const m of moves) {
    const verb = m.to < m.from ? "climbs" : "falls";
    notes.push({ kind: "move", text: `${m.t.team.name} ${verb} from #${m.from} to #${m.to}.` });
  }

  // Top 25 entries / exits
  for (const t of after.teams.slice(0, 25))
    if (before.byId.get(t.team.id)!.rank > 25) notes.push({ kind: "poll", text: `${t.team.name} enters the top 25 at #${t.rank}.` });
  for (const t of before.teams.slice(0, 25))
    if (after.byId.get(t.team.id)!.rank > 25) notes.push({ kind: "poll", text: `${t.team.name} falls out of the top 25 (to #${after.byId.get(t.team.id)!.rank}).` });

  return notes;
}
