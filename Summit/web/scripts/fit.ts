/**
 * Fit RatingParams so the model reproduces a hand ranking.
 *     npx tsx scripts/fit.ts
 * Loss: pairwise hinge on the target order (each target team should beat the next by ≥ 1 point
 * on the 0–100 scale), plus a hinge pushing every non-target team below the last target team.
 */
import { readFileSync } from "node:fs";
import { DEFAULT_PARAMS, rateSeason, type RatingParams } from "../src/engine/rating";
import type { SeasonData } from "../src/engine/types";

// Revised 2026-12-01: model order accepted except Alabama drops to #14.
const TARGET = ["Utah", "Georgia", "Notre Dame", "Texas", "Miami", "Wake Forest", "Texas Tech",
  "Tennessee", "BYU", "Indiana", "Iowa", "UCLA", "USC", "Alabama"];

type Key = "winBonus" | "marginWeight" | "qualityWin" | "qualityCenter" | "qualityWidth" |
  "roadWin" | "lossPenalty" | "badLoss" | "lossCurve" | "powerWeight" | "homeEdge" | "marginScale";
const RANGES: Record<Key, [number, number]> = {
  winBonus: [0, 40], marginWeight: [0.5, 15], qualityWin: [0, 30], qualityCenter: [30, 98],
  qualityWidth: [1, 25], roadWin: [0, 1], lossPenalty: [0, 20], badLoss: [0, 40],
  lossCurve: [0.5, 5], powerWeight: [0.2, 1.5], homeEdge: [0.5, 5], marginScale: [3, 25],
};
const KEYS = Object.keys(RANGES) as Key[];

const data = JSON.parse(readFileSync("public/data/cfb_2026.json", "utf8")) as SeasonData;
const ids = TARGET.map((name) => {
  const t = data.teams.find((x) => x.fbs && x.name === name);
  if (!t) throw new Error(`no team named ${name}`);
  return t.id;
});
const DELTA = 1;

function loss(p: RatingParams): number {
  const res = rateSeason(data, p);
  const s = ids.map((id) => res.byId.get(id)!.score);
  let L = 0;
  for (let i = 0; i < s.length; i++)
    for (let j = i + 1; j < s.length; j++) L += Math.max(0, s[j]! - s[i]! + DELTA * (j - i));
  const floor = s[s.length - 1]!;
  for (const t of res.teams) if (!ids.includes(t.team.id)) L += 3 * Math.max(0, t.score - floor + DELTA);
  return L;
}

const clamp = (k: Key, v: number) => Math.min(RANGES[k][1], Math.max(RANGES[k][0], v));
const rand = (k: Key) => RANGES[k][0] + Math.random() * (RANGES[k][1] - RANGES[k][0]);

// random restarts, then local search (shrinking steps) from the 8 best starts
const starts: { p: RatingParams; l: number }[] = [];
for (let r = 0; r < 400; r++) {
  const p = { ...DEFAULT_PARAMS };
  for (const k of KEYS) p[k] = rand(k);
  starts.push({ p, l: loss(p) });
}
starts.push({ p: { ...DEFAULT_PARAMS }, l: loss(DEFAULT_PARAMS) }); // current weights as a start too
starts.sort((a, b) => a.l - b.l);
let best = starts[0]!.p;
let bestL = starts[0]!.l;
for (const s of starts.slice(0, 8)) {
  let cur = { ...s.p };
  let curL = s.l;
  let step = 0.25;
  for (let it = 0; it < 2500 && curL > 0; it++) {
    const p = { ...cur };
    const k = KEYS[Math.floor(Math.random() * KEYS.length)]!;
    p[k] = clamp(k, p[k] + (Math.random() * 2 - 1) * step * (RANGES[k][1] - RANGES[k][0]));
    const l = loss(p);
    if (l < curL) { cur = p; curL = l; }
    if (it % 400 === 399) step *= 0.6;
  }
  console.log("  start done, loss", curL.toFixed(2));
  if (curL < bestL) { best = cur; bestL = curL; }
}

const res = rateSeason(data, best);
console.log("loss", bestL.toFixed(2));
console.log(JSON.stringify(Object.fromEntries(KEYS.map((k) => [k, +best[k].toFixed(2)])), null, 2));
for (const t of res.teams.slice(0, 20)) {
  const want = ids.indexOf(t.team.id);
  console.log(`${String(t.rank).padStart(3)} ${t.team.name.padEnd(14)} ${t.overall.w}-${t.overall.l}` +
    `  score ${t.score.toFixed(1).padStart(5)}  power ${t.power.toFixed(1).padStart(5)}  resume ${t.resume.toFixed(1).padStart(5)}` +
    `  ${want >= 0 ? (want + 1 === t.rank ? "✓" : `want #${want + 1}`) : ""}`);
}
