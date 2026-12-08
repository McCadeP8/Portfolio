/**
 * Season-timeline helpers shared by every "as of week X" view.
 *
 * Midseason rule: conference championship games don't exist yet (their matchups aren't set until
 * the regular season ends), so any view that looks at the season before the final completed week
 * drops them entirely: from results, from the remaining schedule, and from champion logic (a
 * conference's champion midseason is simply its top-ranked team).
 */
import type { Game, SeasonData } from "./types";

export function lastRegularWeek(data: SeasonData): number {
  return Math.max(...data.games.filter((g) => g.type === "regular" && !isTitleGame(g, data)).map((g) => g.week ?? 0));
}

/** Postseason games sort after the regular season. */
export function weekOf(g: Game, lastRegular: number): number {
  return g.type === "postseason" ? lastRegular + 1 : g.week ?? 0;
}

const confCache = new WeakMap<SeasonData, Map<string, string>>();
/** A conference title game: a "Championship" game between two members of the same conference. */
export function isTitleGame(g: Game, data: SeasonData): boolean {
  if (!g.note || !/championship/i.test(g.note)) return false;
  let conf = confCache.get(data);
  if (!conf) { conf = new Map(data.teams.map((t) => [t.id, t.conf])); confCache.set(data, conf); }
  const c = conf.get(g.home);
  return !!c && c !== "Ind" && c === conf.get(g.away);
}

/** Weeks that have at least one completed game, in order. */
export function playedWeeks(data: SeasonData): number[] {
  const last = lastRegularWeek(data);
  return [...new Set(data.games.filter((g) => g.done).map((g) => weekOf(g, last)))].sort((a, b) => a - b);
}

/** The latest week with a completed game: "now". */
export function currentWeek(data: SeasonData): number {
  return playedWeeks(data).at(-1) ?? 0;
}

export const weekLabel = (w: number, data: SeasonData) => (w > lastRegularWeek(data) ? "Bowls" : `Week ${w}`);

/**
 * The season as it looked after week `week`: later games become unplayed (scores hidden) and,
 * midseason, conference title games are removed. At the current week the data is returned as is.
 */
export function throughWeek(data: SeasonData, week: number): SeasonData {
  if (week >= currentWeek(data)) return data;
  const last = lastRegularWeek(data);
  return {
    ...data,
    games: data.games
      .filter((g) => !isTitleGame(g, data))
      .map((g) => (weekOf(g, last) <= week ? g : { ...g, done: false, hs: null, as: null })),
  };
}
