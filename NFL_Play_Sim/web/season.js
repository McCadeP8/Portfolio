// Season engine: plays a schedule week by week with the game engine.
// Pure logic (no DOM): the viewer and the headless runners both use it.
//
// Two ways to decide who plays:
//   opts.avail     replay a real season's availability ({game_id: {team: {qb, active: [ids]}}}),
//                  used by the calibration to test the engine apart from injuries
//   default        depth charts + simulated injuries carried from week to week (G.injuries)
import { createGame, rng } from "./engine.js";

export function createSeason(P, G, schedule, seed = 1, opts = {}) {
  const weeks = [...new Set(schedule.games.map((g) => g.week))].sort((a, b) => a - b);
  const results = {};
  const R = rng(seed * 7919 + 17);
  const INJ = opts.injuries === false || opts.avail ? null : (opts.injuries ?? G.injuries ?? null);
  // out[team] = Map(id -> {games: team games still to miss, name, pos, since: week})
  const out = Object.fromEntries(Object.keys(G.teams).map((t) => [t, new Map()]));
  const log = [];                                   // every injury: {week, team, id, name, pos, games}
  let gameSeed = seed * 100003;

  const sampleMiss = (pos, h0) => {
    const h = h0 ?? INJ.miss[pos] ?? INJ.miss.WR;
    let u = R(), c = 0;
    for (let i = 0; i < h.p.length; i++) { c += h.p[i]; if (u < c) return h.v[i]; }
    return h.v[h.v.length - 1];
  };

  function availFor(g, team) {
    if (opts.avail) {
      const a = opts.avail[g.id]?.[team];
      return a ? { qb: a.qb, active: new Set(a.active) } : {};
    }
    return { out: new Set(out[team].keys()) };
  }

  function playGame(g) {
    const game = createGame(P, G, g.home, g.away, gameSeed++, {
      avail: { home: availFor(g, g.home), away: availFor(g, g.away) }, injuries: INJ });
    let ev, plays = 0;
    while ((ev = game.next())) { plays++; if (ev.final) break; }

    if (INJ) {
      // players already out tick down a game; new injuries start their clocks
      for (const team of [g.home, g.away]) {
        for (const [id, x] of out[team]) { if (--x.games <= 0) out[team].delete(id); }
      }
      for (const inj of game.injured) {
        const miss = sampleMiss(inj.pos);
        log.push({ week: g.week, team: inj.team, id: inj.id, name: inj.name, pos: inj.pos, games: miss, left: inj.left, why: "injury" });
        if (miss > 0) out[inj.team].set(inj.id, { games: miss, name: inj.name, pos: inj.pos, since: g.week, why: "injury" });
      }
      // QB benchings: a starter who had a bad day can lose the job (fit/fit_injuries.py)
      const B = INJ.qb_bench;
      if (B) for (const team of [g.home, g.away]) {
        const qb = Object.values(game.fantasy).filter((b) => b.team === team && b.pos === "QB")
          .sort((a, b) => b.line.passYd - a.line.passYd)[0];
        if (!qb || out[team].has(qb.id) || G.teams[team].qbs.filter((q) => q.current).length < 2) continue;
        if (R() < (qb.pts < B.bad_pts ? B.after_bad : B.after_ok)) {
          const miss = sampleMiss("QB", B.miss);
          log.push({ week: g.week, team, id: qb.id, name: qb.name, pos: "QB", games: miss, left: false, why: "benched" });
          out[team].set(qb.id, { games: miss, name: qb.name, pos: "QB", since: g.week, why: "benched" });
        }
      }
    }
    const res = { id: g.id, week: g.week, home: g.home, away: g.away, score: { ...game.state.score },
      plays, fantasy: game.fantasy, injured: game.injured };
    results[g.id] = res;
    return res;
  }

  function playWeek(week) {
    return schedule.games.filter((g) => g.week === week).map(playGame);
  }

  // injury report for a team going into its next game
  const report = (team) => [...out[team].entries()].map(([id, x]) => ({ id, ...x }));

  return { weeks, results, playGame, playWeek, report, log, out };
}
