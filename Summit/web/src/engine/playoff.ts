/**
 * 12-team College Football Playoff from a set of ratings.
 *
 * Field: the 5 highest-ranked conference champions + the 7 highest-ranked other teams.
 * Seeding: 1–12 straight by ranking (2025+ format); seeds 1–4 get first-round byes.
 * Conference champion: winner of the conference title game if played; if it's still to come,
 * the higher-rated finalist (projected); with no title game, the conference's top-ranked team.
 */
import type { SeasonData } from "./types";
import type { TeamRating } from "./rating";

export interface Champion {
  conf: string;
  team: TeamRating;
  status: "won" | "projected" | "leader";
  titleGame?: { opp: TeamRating; date: string; note: string | null };
}

export interface Seed {
  seed: number;
  team: TeamRating;
  autoBid: boolean; // in as one of the 5 conference champions
  champion: boolean; // a conference champion (may still be in as an at-large)
}

export interface Bracket {
  seeds: Seed[];
  champions: Champion[];
  firstOut: TeamRating[]; // next 4 teams out
}

export function conferenceChampions(data: SeasonData, teams: TeamRating[]): Champion[] {
  const byId = new Map(teams.map((t) => [t.team.id, t]));
  const confs = [...new Set(teams.map((t) => t.team.conf))].filter((c) => c !== "Ind");
  return confs.map((conf) => {
    const title = data.games.find((g) => {
      const h = byId.get(g.home), a = byId.get(g.away);
      return !!g.note && /championship/i.test(g.note) && h?.team.conf === conf && a?.team.conf === conf;
    });
    if (title) {
      const h = byId.get(title.home)!, a = byId.get(title.away)!;
      if (title.done && title.hs != null && title.as != null) {
        const won = title.hs > title.as;
        return { conf, team: won ? h : a, status: "won" as const,
                 titleGame: { opp: won ? a : h, date: title.date, note: title.note } };
      }
      const fav = h.rating >= a.rating ? h : a;
      return { conf, team: fav, status: "projected" as const,
               titleGame: { opp: fav === h ? a : h, date: title.date, note: title.note } };
    }
    const leader = teams.filter((t) => t.team.conf === conf).sort((x, y) => x.rank - y.rank)[0]!;
    return { conf, team: leader, status: "leader" as const };
  }).sort((a, b) => a.team.rank - b.team.rank);
}

export function buildBracket(data: SeasonData, teams: TeamRating[]): Bracket {
  const champions = conferenceChampions(data, teams);
  const champIds = new Set(champions.map((c) => c.team.team.id));
  const autoIds = new Set(champions.slice(0, 5).map((c) => c.team.team.id));
  const atLarge = teams.filter((t) => !autoIds.has(t.team.id)).sort((a, b) => a.rank - b.rank);
  const field = [...champions.slice(0, 5).map((c) => c.team), ...atLarge.slice(0, 7)]
    .sort((a, b) => a.rank - b.rank);
  const seeds = field.map((team, i) => {
    const champion = champIds.has(team.team.id);
    // "Auto-bid" = a champion who's only in because of the bid (not a top-12 team on merit).
    const autoBid = autoIds.has(team.team.id) && team.rank > 12;
    return { seed: i + 1, team, autoBid, champion };
  });
  return { seeds, champions, firstOut: atLarge.slice(7, 11) };
}

/** 2026-27 sites (from ESPN's schedule). Which seed plays where is the committee's call. */
export const BOWLS = {
  fiesta: { name: "Fiesta Bowl", city: "Glendale, AZ", date: "Dec 31", colors: ["#E35205", "#00778B"] },
  cotton: { name: "Cotton Bowl", city: "Arlington, TX", date: "Jan 1", colors: ["#0C2340", "#C8102E"] },
  rose: { name: "Rose Bowl", city: "Pasadena, CA", date: "Jan 1", colors: ["#B5121B", "#1B5E20"] },
  peach: { name: "Peach Bowl", city: "Atlanta, GA", date: "Jan 1", colors: ["#F28C6B", "#B5121B"] },
  orange: { name: "Orange Bowl", city: "Miami Gardens, FL", date: "Jan 15", colors: ["#F47A20", "#00843D"] },
  sugar: { name: "Sugar Bowl", city: "New Orleans, LA", date: "Jan 16", colors: ["#1E3A8A", "#B9975B"] },
  title: { name: "National Championship", city: "Las Vegas, NV", date: "Jan 26", colors: ["#111111", "#C9A227"] },
} as const;
export type BowlKey = keyof typeof BOWLS;

/** Quarterfinal host by bye seed (placeholder assignment), and semifinal pairings. */
export const QF_BOWL: Record<number, BowlKey> = { 1: "rose", 2: "cotton", 3: "peach", 4: "fiesta" };
export const SEMIS: { bowl: BowlKey; seeds: [number, number] }[] = [
  { bowl: "orange", seeds: [1, 4] },
  { bowl: "sugar", seeds: [2, 3] },
];
