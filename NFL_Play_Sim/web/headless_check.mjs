// Quick headless sanity check: simulate N games and print league-level averages.
// Usage: node web/headless_check.mjs [games] [--log]
import { readFileSync } from "node:fs";
import { createGame } from "./engine.js";

const P = JSON.parse(readFileSync(new URL("../params/params.json", import.meta.url)));
const G = JSON.parse(readFileSync(new URL("../params/game.json", import.meta.url)));
const N = +(process.argv[2] ?? 500);
const LOG = process.argv.includes("--log");
const teams = Object.keys(G.teams);

const tot = { events: 0, scrim: 0, pass: 0, pts: 0, punts: 0, fga: 0, go4: 0, fourth: 0, ot: 0, ties: 0, to: 0, kneel: 0, spike: 0, tds: 0 };
const pos = {};
for (let g = 0; g < N; g++) {
  const h = teams[g % 32], a = teams[(g * 7 + 3) % 32 === g % 32 ? (g + 1) % 32 : (g * 7 + 3) % 32];
  const game = createGame(P, G, h, a, 1000 + g);
  let ev, n = 0;
  while ((ev = game.next())) {
    n++;
    if (LOG && g === 0) console.log(`Q${ev.before.qtr} ${String(Math.floor(ev.before.clock / 60)).padStart(2)}:${String(ev.before.clock % 60).padStart(2, "0")} ${ev.offense} ${ev.before.down ? ev.before.down + "&" + ev.before.togo + " @" + ev.before.yl : ""}  ${ev.text}${ev.timeout ? ` [TO ${ev.timeout}]` : ""}${ev.note ? ` [${ev.note}]` : ""}${ev.endOf ? ` || ${ev.endOf}` : ""}  ${ev.after.score.away}-${ev.after.score.home}`);
    if (["run", "pass", "inc", "sack", "int"].includes(ev.kind)) { tot.scrim++; if (ev.kind !== "run") tot.pass++; }
    if (ev.kind === "punt") tot.punts++;
    if (ev.kind === "fg") tot.fga++;
    if (ev.kind === "kneel") tot.kneel++;
    if (ev.kind === "spike") tot.spike++;
    if (ev.before.down === 4 && ev.kind !== "pat" && ev.kind !== "kickoff") { tot.fourth++; if (ev.decision === "go") tot.go4++; }
    if (ev.timeout) tot.to++;
    if (ev.td) tot.tds++;
    if (n > 400) throw new Error(`runaway game ${h}-${a}`);
  }
  const s = game.state;
  tot.events += n; tot.pts += s.score.home + s.score.away;
  if (s.ot) tot.ot++;
  if (s.score.home === s.score.away) tot.ties++;
  for (const f of Object.values(game.fantasy)) {
    const k = f.pos === "WR/TE" ? "WR/TE" : f.pos;
    (pos[k] ??= []).push(f.pts);
  }
}
const per = (x) => (x / N).toFixed(1);
console.log(`games ${N}`);
console.log(`events/game ${per(tot.events)}  scrimmage plays/game ${per(tot.scrim)}  pass rate ${(tot.pass / tot.scrim).toFixed(3)}`);
console.log(`points/team ${(tot.pts / N / 2).toFixed(1)}  TDs/game ${per(tot.tds)}  punts/game ${per(tot.punts)}  FGA/game ${per(tot.fga)}`);
console.log(`4th-down go rate ${(tot.go4 / tot.fourth).toFixed(3)}  timeouts/game ${per(tot.to)}  kneels/game ${per(tot.kneel)}  spikes/game ${per(tot.spike)}`);
console.log(`OT rate ${(tot.ot / N).toFixed(3)}  ties ${tot.ties}`);
console.log(`at 5s/play: ${((tot.events / N) * 5 / 60).toFixed(1)} minutes per game`);
for (const [k, v] of Object.entries(pos)) {
  v.sort((a, b) => b - a);
  console.log(`${k.padEnd(6)} player-games ${v.length}  top-10% avg ${(v.slice(0, Math.ceil(v.length / 10)).reduce((a, b) => a + b, 0) / Math.ceil(v.length / 10)).toFixed(1)}`);
}
