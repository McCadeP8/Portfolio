// Simulate the real 2026 schedule headless: every week, grouped into kickoff windows like the viewer does.
// Usage: node web/headless_week.mjs [week]   (no week = all 18, prints a summary; with a week, prints its windows)
import { readFileSync } from "node:fs";
import { createGame } from "./engine.js";

const load = (f) => JSON.parse(readFileSync(new URL(`../params/${f}`, import.meta.url)));
const P = load("params.json"), G = load("game.json"), S = load("schedule_2026.json");
const only = process.argv[2] ? +process.argv[2] : null;
const toMin = (t) => +t.slice(0, 2) * 60 + +t.slice(3, 5);

let games = 0, pts = 0, ot = 0, ties = 0, maxEvents = 0, seed = 1;
for (const wk of [...new Set(S.games.map((g) => g.week))]) {
  if (only && wk !== only) continue;
  const wins = [];
  for (const g of S.games.filter((x) => x.week === wk)) {
    const w = wins.find((w) => w.date === g.date && Math.abs(w.start - toMin(g.time_et)) <= 30);
    if (w) w.games.push(g); else wins.push({ date: g.date, start: toMin(g.time_et), games: [g] });
  }
  if (only) console.log(`Week ${wk}: ${wins.length} windows`);
  for (const w of wins) {
    const lines = [];
    for (const g of w.games) {
      if (!G.teams[g.home] || !G.teams[g.away]) throw new Error(`unknown team in ${g.id}`);
      const game = createGame(P, G, g.home, g.away, seed++);
      let n = 0;
      while (game.next()) if (++n > 450) throw new Error(`runaway game ${g.id}`);
      const s = game.state;
      if (!s.final) throw new Error(`game did not finish ${g.id}`);
      games++; pts += s.score.home + s.score.away; maxEvents = Math.max(maxEvents, n);
      if (s.ot) ot++;
      if (s.score.home === s.score.away) ties++;
      lines.push(`  ${g.time_et} ${g.away.padEnd(3)} ${String(s.score.away).padStart(2)} @ ${g.home.padEnd(3)} ${String(s.score.home).padStart(2)}${s.ot ? " OT" : ""}  (${n} plays)`);
    }
    if (only) console.log(`${w.games[0].weekday} ${w.date} · ${w.games.length} game(s)\n${lines.join("\n")}`);
  }
}
console.log(`${games} games simulated · ${(pts / games / 2).toFixed(1)} pts/team · OT ${ot} · ties ${ties} · longest game ${maxEvents} plays`);
