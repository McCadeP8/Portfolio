// Simulate a full regular season N times, headless, and write every player's weekly fantasy line.
// Usage: node sim/run_season.mjs [seasons=50] [--schedule 2025] [--avail] [--no-injuries] [--out data/sim/sim_2025.csv]
//   --avail        replay the real season's availability (data/sim/avail_<year>.json) instead of simulating injuries
// Output columns: sim, week, game_id, team, opp, id, name, pos, pts, att, cmp, passYd, passTd, int, rush, rushYd, rec, tgt, recYd, td, fum, inj
import { readFileSync, writeFileSync, mkdirSync } from "node:fs";
import { dirname } from "node:path";
import { createSeason } from "../web/season.js";

const arg = (k, d) => { const i = process.argv.indexOf(k); return i > 0 ? process.argv[i + 1] : d; };
const N = +(process.argv[2] && !process.argv[2].startsWith("--") ? process.argv[2] : 50);
const year = arg("--schedule", "2025");
const useAvail = process.argv.includes("--avail");
const out = arg("--out", `data/sim/sim_${year}${useAvail ? "_avail" : ""}.csv`);
const avail = useAvail ? JSON.parse(readFileSync(`data/sim/avail_${year}.json`)) : null;
const opts = { avail, injuries: process.argv.includes("--no-injuries") ? false : undefined };
const load = (f) => JSON.parse(readFileSync(new URL(`../params/${f}`, import.meta.url)));
const P = load("params.json"), G = load("game.json"), S = load(`schedule_${year}.json`);

const cols = ["att", "cmp", "passYd", "passTd", "int", "rush", "rushYd", "rec", "tgt", "recYd", "td", "fum"];
const games_ = ["sim,week,game_id,home,away,home_pts,away_pts"];
const injRows = ["sim,week,team,id,name,pos,games,left"];
const rows = ["sim,week,game_id,team,opp,id,name,pos,pts," + cols.join(",") + ",inj"];
const t0 = Date.now();
let games = 0, pts = 0, plays = 0;
for (let n = 0; n < N; n++) {
  const season = createSeason(P, G, S, 1000 + n, opts);
  for (const wk of season.weeks) {
    for (const res of season.playWeek(wk)) {
      games++; pts += res.score.home + res.score.away; plays += res.plays;
      games_.push([n, wk, res.id, res.home, res.away, res.score.home, res.score.away].join(","));
      for (const b of Object.values(res.fantasy)) {
        const opp = b.side === "home" ? res.away : res.home;
        rows.push([n, wk, res.id, b.team, opp, b.id ?? "", `"${b.name}"`, b.pos, b.pts.toFixed(2),
          ...cols.map((c) => b.line[c]), b.injured ? 1 : 0].join(","));
      }
    }
  }
  for (const x of season.log) injRows.push([n, x.week, x.team, x.id, `"${x.name}"`, x.pos, x.games, x.left ? 1 : 0].join(","));
}
mkdirSync(dirname(out), { recursive: true });
writeFileSync(out, rows.join("\n"));
writeFileSync(out.replace(".csv", "_games.csv"), games_.join("\n"));
writeFileSync(out.replace(".csv", "_injuries.csv"), injRows.join("\n"));
console.log(`${N} seasons, ${games} games in ${((Date.now() - t0) / 1000).toFixed(1)}s: ` +
  `${(pts / games / 2).toFixed(1)} pts/team, ${(plays / games).toFixed(1)} events/game -> ${out}`);
