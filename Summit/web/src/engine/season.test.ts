import { readFileSync } from "node:fs";
import { describe, expect, it } from "vitest";
import { currentWeek, isTitleGame, throughWeek } from "./season";
import { rateSeason } from "./rating";
import { customRank, DEFAULT_CUSTOM } from "./custom";
import { conferenceChampions } from "./playoff";
import type { SeasonData } from "./types";

const data: SeasonData = JSON.parse(readFileSync("public/data/cfb_2026.json", "utf8"));

describe("season timeline", () => {
  it("finds the 10 conference title games", () => {
    expect(data.games.filter((g) => isTitleGame(g, data))).toHaveLength(10);
    expect(currentWeek(data)).toBe(13);
  });
  it("midseason drops title games and hides later scores", () => {
    const w8 = throughWeek(data, 8);
    expect(w8.games.some((g) => isTitleGame(g, data))).toBe(false);
    expect(w8.games.every((g) => g.done ? (g.week ?? 0) <= 8 : g.hs == null)).toBe(true);
    const champs = conferenceChampions(w8, rateSeason(w8).teams);
    expect(champs.every((c) => c.status === "leader")).toBe(true);
  });
  it("the current week keeps the title games on the schedule", () => {
    expect(throughWeek(data, 13)).toBe(data);
  });
  it("future-schedule SOS changes midseason SOS, and no title-game opponents leak in", () => {
    const w6 = throughWeek(data, 6);
    const off = rateSeason(w6);
    const a = customRank(w6, off, { ...DEFAULT_CUSTOM, sosFuture: false });
    const b = customRank(w6, off, { ...DEFAULT_CUSTOM, sosFuture: true });
    const sos = (rows: typeof a) => rows.map((r) => r.raw.wSos).join();
    expect(sos(a)).not.toBe(sos(b));
    const left = w6.games.filter((g) => !g.done);
    expect(left.some((g) => /championship/i.test(g.note ?? "") && g.week === 14)).toBe(false);
  });
});
