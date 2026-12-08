import { readFileSync } from "node:fs";
import { describe, expect, it } from "vitest";
import { rateSeason } from "./rating";
import { PRESETS, customRank, gradeMargin, spearman, DEFAULT_CUSTOM } from "./custom";
import type { SeasonData } from "./types";

const data: SeasonData = JSON.parse(readFileSync("public/data/cfb_2026.json", "utf8"));
const official = rateSeason(data);

describe("custom rankings", () => {
  it("caps and curves margins", () => {
    const s = { ...DEFAULT_CUSTOM, marginCap: 21, winBonus: 0, marginCurve: 0 };
    expect(gradeMargin(50, s)).toBe(21);
    expect(gradeMargin(-7, s)).toBe(-7);
  });
  it("every preset ranks 138 FBS teams on a 100–0 scale", () => {
    for (const p of PRESETS) {
      const rows = customRank(data, official, p.s);
      expect(rows).toHaveLength(138);
      expect(rows[0]!.team.score).toBeCloseTo(100);
      expect(rows.at(-1)!.team.score).toBeCloseTo(0);
      console.log(p.label.padEnd(16), spearman(rows).toFixed(2), rows.slice(0, 6).map((r) => r.team.team.name).join(", "));
    }
  });
  it("win % alone puts unbeaten teams first", () => {
    const rows = customRank(data, official, { ...DEFAULT_CUSTOM, wPower: 0, wQuality: 0, wBadLoss: 0, wSos: 0, wUnbeaten: 0, wWinPct: 10 });
    expect(rows[0]!.official.overall.l).toBe(0);
  });
});
