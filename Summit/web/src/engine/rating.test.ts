import { readFileSync } from "node:fs";
import { describe, expect, it } from "vitest";
import { DEFAULT_PARAMS, gameValue, rateSeason } from "./rating";
import type { SeasonData } from "./types";

describe("gameValue", () => {
  it("rewards wins, with diminishing margin", () => {
    const v7 = gameValue(7, DEFAULT_PARAMS);
    const v14 = gameValue(14, DEFAULT_PARAMS);
    expect(v7).toBeGreaterThan(DEFAULT_PARAMS.winBonus);
    expect(v14).toBeGreaterThan(v7);
    expect(v14).toBeLessThan(2 * v7);
    expect(gameValue(-7, DEFAULT_PARAMS)).toBe(-v7);
  });
});

describe("venue", () => {
  const teams = ["A", "B"].map((id) => ({ id, name: id, full: id, abbr: id, mascot: null, logoDark: null, confId: "X", conf: "X",
    confName: "X", div: null, logo: null, fbs: true }));
  const game = (home: string, away: string, neutral: boolean) => ({ id: "1", date: "2026-09-01",
    week: 1, type: "regular" as const, done: true, neutral, conf: false, home, away,
    homeName: home, awayName: away, hs: home === "A" ? 21 : 14, as: home === "A" ? 14 : 21,
    note: null, spread: null, total: null });
  const ratingOfA = (home: string, neutral: boolean) =>
    rateSeason({ season: 2026, updated: "", teams, games: [game(home, home === "A" ? "B" : "A", neutral)] })
      .byId.get("A")!.rating;

  it("road win > neutral win > home win", () => {
    const road = ratingOfA("B", false);
    const neutral = ratingOfA("A", true);
    const home = ratingOfA("A", false);
    expect(road).toBeGreaterThan(neutral);
    expect(neutral).toBeGreaterThan(home);
  });
});

describe("2026 season", () => {
  const data = JSON.parse(readFileSync("public/data/cfb_2026.json", "utf8")) as SeasonData;
  const res = rateSeason(data);

  it("rates 138 FBS teams and 10 conferences", () => {
    expect(res.teams).toHaveLength(138);
    expect(res.conferences).toHaveLength(10);
  });

  it("scales best to 100 and worst to 0", () => {
    expect(res.teams[0]!.score).toBeCloseTo(100);
    expect(res.teams[137]!.score).toBeCloseTo(0);
  });

  it("tier records add up to overall records", () => {
    for (const t of res.teams) {
      expect(t.tiers.reduce((a, x) => a + x.w, 0)).toBe(t.overall.w);
      expect(t.tiers.reduce((a, x) => a + x.l, 0)).toBe(t.overall.l);
    }
  });

  it("prints a sanity table", () => {
    for (const t of res.teams.slice(0, 25)) {
      console.log(`${String(t.rank).padStart(3)} ${t.team.name.padEnd(18)} ${t.team.conf.padEnd(8)} ` +
        `${t.overall.w}-${t.overall.l}  ${t.score.toFixed(1).padStart(6)}  sos ${t.sos.toFixed(1)}`);
    }
    console.log("FCS bucket", res.byId.get("FCS")!.score.toFixed(1));
    for (const c of res.conferences) {
      console.log(`${c.rank}. ${c.conf.padEnd(8)} ${c.score.toFixed(1).padStart(6)}  nonconf ${c.nonConf.w}-${c.nonConf.l}  vsFCS ${c.vsFcs.w}-${c.vsFcs.l}`);
    }
  });
});
