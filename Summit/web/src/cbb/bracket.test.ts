import { describe, expect, it } from "vitest";
import { allGameIds, buildBracket, gameSides, meetRound, pickedWins, prunePicks, seedLines } from "./bracket";
import type { Sheet } from "./types";

const ids = Array.from({ length: 76 }, (_, i) => `t${i + 1}`);
// 32 champions: the top 10 plus the bottom 22 of the list
const autos = new Set([...ids.slice(0, 10), ...ids.slice(54)]);
const confs = ["A", "B", "C", "D", "E", "F", "G", "H"];
const sheet = (id: string, i: number): Sheet => ({
  id, name: id, conf: confs[i % 8]!, logo: null, adjo: 110 - i * 0.3, adjd: 95 + i * 0.3, adjem: 15 - i * 0.6, adjt: 68,
  em_rank: i + 1, snet: 0, net: i + 1, w: 20, l: 10, cw: 10, cl: 5, q1w: 0, q1l: 0, q2w: 0, q2l: 0, q3w: 0, q3l: 0, q4w: 0, q4l: 0,
  q1aw: 0, q1al: 0, rnw: 0, rnl: 0, wab: 0, wab_rank: i + 1, sor_rank: i + 1, sos: 0, sos_rank: 1, ncsos: 0, ncsos_rank: 1, badl: 0,
  conf_em: 0, efg: null, tovr: null, orbr: null, ftr: null, par3: null, d_efg: null, d_tovr: null, d_orbr: null, d_ftr: null, d_par3: null,
  sel: 0, seed: 0, z: [],
});
const byId = new Map(ids.map((id, i) => [id, sheet(id, i)]));

describe("76-team seed lines", () => {
  const slots = seedLines(ids, autos, 12, 12);
  it("fills exactly 64 slots, four per line", () => {
    expect(slots).toHaveLength(64);
    for (let l = 1; l <= 16; l++) expect(slots.filter((s) => s.line === l)).toHaveLength(4);
  });
  it("pairs the 12 lowest champions and 12 lowest at-larges into 12 Opening Round games", () => {
    const pairs = slots.filter((s) => s.playin);
    expect(pairs).toHaveLength(12);
    expect(pairs.filter((s) => s.kind === "auto")).toHaveLength(6);
    for (const p of pairs) expect(autos.has(p.teams[0]!)).toBe(autos.has(p.teams[1]!));
    expect(pairs.flatMap((p) => p.teams)).toHaveLength(24);
  });
  it("a 68-team field has 4 First Four games", () => {
    const s68 = seedLines(ids.slice(0, 68), new Set([...ids.slice(0, 10), ...ids.slice(46, 68)]), 4, 4);
    expect(s68.filter((s) => s.playin)).toHaveLength(4);
    expect(s68).toHaveLength(64);
  });
});

describe("bracketing", () => {
  const slots = seedLines(ids, autos, 12, 12);
  const b = buildBracket(slots, { byId, regionNames: ["East", "West", "South", "Midwest"], geo: true, stateOf: () => "KS" });
  it("places every team in exactly one region", () => {
    expect(b.regionOf.size).toBe(76);
    for (const r of b.regions) expect(r.byLine.filter(Boolean)).toHaveLength(16);
  });
  it("assigns all 16 pods to sites, at most two per site", () => {
    const pods = b.regions.flatMap((r) => r.pods);
    expect(pods.every(Boolean)).toBe(true);
    const counts = new Map<string, number>();
    pods.forEach((p) => counts.set(p!.key, (counts.get(p!.key) ?? 0) + 1));
    expect(Math.max(...counts.values())).toBeLessThanOrEqual(2);
  });
  it("splits the Opening Round across Dayton and Wichita", () => {
    expect(b.opening).toHaveLength(12);
    expect(b.opening.every((g) => g.site && g.date)).toBe(true);
  });
  it("knows when two seeds meet", () => {
    expect(meetRound(1, 16)).toBe(1);
    expect(meetRound(1, 8)).toBe(2);
    expect(meetRound(1, 4)).toBe(3);
    expect(meetRound(1, 2)).toBe(4);
  });
  it("advances picks and drops ones made impossible", () => {
    const first = allGameIds(b).find((g) => g.startsWith("R0-1-"))!;
    const [a] = gameSides(b, first, {});
    const picks = prunePicks(b, { [first]: a![0]!, "R0-2-0": a![0]! });
    expect(pickedWins(picks).get(a![0]!)).toBe(2);
    const changed = prunePicks(b, { ...picks, [first]: gameSides(b, first, {})[1]![0]! });
    expect(changed["R0-2-0"]).toBeUndefined();
  });
});
