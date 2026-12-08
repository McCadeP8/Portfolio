/**
 * The Climb: week-by-week elevation for every team.
 *
 * After week W, we re-run the full rating using only games played through week W. To make the
 * weeks comparable, every week is placed on the SAME fixed scale: today's best team = 100 and
 * today's worst = 0. Early in the season ratings are naturally small (one game says little), so
 * everyone starts bunched at base camp (the elevation of an average team, week 0) and spreads out
 * as results pile up: wins climb, losses slide. Elevation never goes below 0 (no underground).
 */
import type { Game, SeasonData } from "./types";
import { rateSeason, type Record3 } from "./rating";
import { lastRegularWeek, throughWeek, weekOf } from "./season";

type Result = ReturnType<typeof rateSeason>;

export const SUMMIT_FT = 14000; // elevation 100 = a fourteener

export interface WeekGame {
  game: Game;
  oppId: string;
  win: boolean;
  pf: number;
  pa: number;
  site: "H" | "A" | "N";
}

export interface ClimbWeek {
  week: number; // 0 = preseason base camp
  label: string;
  elev: Map<string, number>; // 0–100 on the fixed (current) scale
  rank: Map<string, number>; // FBS rank that week (0 in week 0)
  games: Map<string, WeekGame[]>; // games each team played in this week
  rec: Map<string, Record3>; // record through this week
}

export function weeklyClimb(data: SeasonData, current: Result): ClimbWeek[] {
  const lastRegular = lastRegularWeek(data);
  const played = data.games.filter((g) => g.done && g.hs != null && g.as != null);
  const weeks = [...new Set(played.map((g) => weekOf(g, lastRegular)))].sort((a, b) => a - b);

  // Fixed scale from the current ratings.
  const fbs = current.teams;
  const lo = Math.min(...fbs.map((t) => t.rating));
  const span = Math.max(...fbs.map((t) => t.rating)) - lo || 1;
  const toElev = (rating: number) => Math.max(0, ((rating - lo) / span) * 100);

  const ids = data.teams.map((t) => t.id);
  const out: ClimbWeek[] = [{
    week: 0, label: "Preseason (base camp)",
    elev: new Map(ids.map((id) => [id, toElev(0)])),
    rank: new Map(ids.map((id) => [id, 0])),
    games: new Map(),
    rec: new Map(ids.map((id) => [id, { w: 0, l: 0 }])),
  }];

  for (const w of weeks) {
    // midseason weeks drop conference title games entirely (see season.ts)
    const r = rateSeason(throughWeek(data, w));
    const games = new Map<string, WeekGame[]>();
    for (const g of played) {
      if (weekOf(g, lastRegular) !== w) continue;
      for (const side of ["home", "away"] as const) {
        const me = side === "home" ? g.home : g.away;
        const opp = side === "home" ? g.away : g.home;
        const pf = side === "home" ? g.hs! : g.as!;
        const pa = side === "home" ? g.as! : g.hs!;
        const site = g.neutral ? "N" : side === "home" ? "H" : "A";
        games.set(me, [...(games.get(me) ?? []), { game: g, oppId: opp, win: pf > pa, pf, pa, site }]);
      }
    }
    out.push({
      week: w,
      label: w > lastRegular ? "Bowls" : `Week ${w}`,
      elev: new Map(r.all.map((t) => [t.team.id, toElev(t.rating)])),
      rank: new Map(r.all.map((t) => [t.team.id, t.rank])),
      games,
      rec: new Map(r.all.map((t) => [t.team.id, t.overall])),
    });
  }
  return out;
}

/** Share of games where the winner's elevation rose and the loser's fell that week. */
export function directionStats(climb: ClimbWeek[]) {
  let agree = 0, total = 0;
  for (let i = 1; i < climb.length; i++) {
    const prev = climb[i - 1]!, cur = climb[i]!;
    for (const [id, gs] of cur.games) {
      if (id === "FCS" || gs.length !== 1) continue;
      const d = cur.elev.get(id)! - prev.elev.get(id)!;
      total++;
      if ((gs[0]!.win && d > 0) || (!gs[0]!.win && d < 0)) agree++;
    }
  }
  return { agree, total };
}
