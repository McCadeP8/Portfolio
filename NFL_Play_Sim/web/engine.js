// NFL play-level game engine. One call to next() = one snap (or kickoff / PAT).
// P = params/params.json (play call, 4th down), G = params/game.json (outcomes, rosters).
// Everything is from the offense's point of view: yl = yards to the opponent's goal line.

// ------------------------------------------------------------------ rng + sampling
export function rng(seed) {
  let a = seed >>> 0;
  return () => {
    a = (a + 0x6d2b79f5) >>> 0;
    let t = a;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}
const sampleHist = (R, h) => {
  let u = R(), c = 0;
  for (let i = 0; i < h.p.length; i++) { c += h.p[i]; if (u < c) return h.v[i]; }
  return h.v[h.v.length - 1];
};
const pick = (R, items) => {
  let u = R() * items.reduce((s, x) => s + x.share, 0);
  for (const x of items) { u -= x.share; if (u <= 0) return x; }
  return items[items.length - 1];
};
const sigmoid = (z) => 1 / (1 + Math.exp(-z));
const clamp = (x, lo, hi) => Math.max(lo, Math.min(hi, x));
const lin = (m, f) => m.intercept + Object.entries(m.coef).reduce((s, [k, c]) => s + c * f[k], 0);

// ------------------------------------------------------------------ features (mirror fit/features.py)
function situation(s) {
  const off = s.poss, def = other(off);
  const gsr = s.qtr <= 4 ? (4 - s.qtr) * 900 + s.clock : s.clock;
  const hsr = s.qtr <= 2 ? (2 - s.qtr) * 900 + s.clock : s.qtr <= 4 ? (4 - s.qtr) * 900 + s.clock : s.clock;
  return { down: s.down, ydstogo: s.togo, yardline_100: s.yl, score_differential: s.score[off] - s.score[def],
    game_seconds_remaining: gsr, half_seconds_remaining: hsr,
    posteam_timeouts_remaining: s.to[off], defteam_timeouts_remaining: s.to[def], is_home: off === "home" ? 1 : 0 };
}
function base(x) {
  const sd = clamp(x.score_differential, -28, 28) / 7, t = x.game_seconds_remaining / 3600;
  return { sd, t, late: (1 - t) ** 2, h: x.half_seconds_remaining };
}
function playcallF(x) {
  const b = base(x), ytg = Math.log1p(clamp(x.ydstogo, 1, 30)), yl = x.yardline_100 / 100;
  const two = b.h <= 120 ? 1 : 0;
  return { down2: +(x.down === 2), down3: +(x.down === 3), down4: +(x.down === 4), log_ytg: ytg,
    down3_log_ytg: (x.down >= 3) * ytg, yl, yl2: yl * yl, goal_to_go: +(x.yardline_100 <= x.ydstogo),
    sd: b.sd, sd_late: b.sd * b.late, two_min: two, two_min_sd: two * b.sd, t: b.t };
}
function fourthF(x) {
  const b = base(x), yl = x.yardline_100 / 100, fg = x.yardline_100 + 17, sdr = x.score_differential;
  return { log_ytg: Math.log1p(clamp(x.ydstogo, 1, 30)), yl, yl2: yl * yl, fg_range: +(fg <= 58),
    fg_dist_over_40: Math.max(fg - 40, 0) / 10, sd: b.sd,
    trail_late: (b.sd < 0) * b.late * Math.min(-b.sd, 3), lead_late: (b.sd > 0) * b.late,
    need_td_late: +(sdr < -3 && sdr >= -8) * b.late, two_min: +(b.h <= 120), t: b.t };
}
const other = (side) => (side === "home" ? "away" : "home");
const ORD = ["", "1st", "2nd", "3rd", "4th"];

// ------------------------------------------------------------------ fantasy (PPR)
const FP = { passYd: 0.04, passTd: 4, int: -2, yd: 0.1, td: 6, rec: 1, fum: -2, two: 2 };
function fgPts(d) { return d >= 50 ? 5 : d >= 40 ? 4 : 3; }

// ------------------------------------------------------------------ game
export function createGame(P, G, homeCode, awayCode, seed = Date.now()) {
  const R = rng(seed);
  const O = G.outcomes, S = G.special, C = G.clock;
  const teams = { home: G.teams[homeCode], away: G.teams[awayCode] };
  const code = { home: homeCode, away: awayCode };
  const passOff = { home: P.playcall.team_offsets["2025"][homeCode] ?? 0, away: P.playcall.team_offsets["2025"][awayCode] ?? 0 };
  const goOff = { home: P.fourth_down.team_offsets["2025"][homeCode] ?? 0, away: P.fourth_down.team_offsets["2025"][awayCode] ?? 0 };
  const GO_TREND = 0.15; // coaches keep getting more aggressive on 4th down

  const receiveFirst = R() < 0.5 ? "home" : "away";
  const s = {
    qtr: 1, clock: 900, poss: receiveFirst, yl: 65, down: 0, togo: 0,
    score: { home: 0, away: 0 }, to: { home: 3, away: 3 }, phase: "kickoff", kicker: other(receiveFirst),
    driveId: 0, playNo: 0, warned: {}, ot: null, final: false, lastRunning: false,
  };
  const fantasy = {};
  const box = (side, pl, pos) => {
    const k = `${side}:${pl.name}`;
    fantasy[k] ??= { side, team: code[side], name: pl.name, pos, pts: 0, line: { passYd: 0, passTd: 0, int: 0, rush: 0, rushYd: 0, rec: 0, tgt: 0, recYd: 0, td: 0, fum: 0 } };
    return fantasy[k];
  };
  const add = (side, pl, pos, pts, line = {}) => {
    const b = box(side, pl, pos);
    b.pts = Math.round((b.pts + pts) * 100) / 100;
    for (const [k, v] of Object.entries(line)) b.line[k] += v;
    return pts;
  };

  // ---------------- clock
  const hsr = () => situation(s).half_seconds_remaining;
  const isHurry = (side) => {
    const diff = s.score[side] - s.score[other(side)];
    return (s.qtr === 2 && hsr() <= 120) || (s.qtr >= 4 && diff <= 0 && hsr() <= 300) || (s.qtr >= 4 && diff < -8 && hsr() <= 600);
  };
  const isMilking = (side) => s.qtr >= 4 && s.score[side] > s.score[other(side)] && hsr() <= 600;
  function runClock(running, oob = false, allowTimeout = true) {
    // OOB stops the clock only late in each half
    const oobStops = (s.qtr === 2 && s.clock <= 120) || (s.qtr >= 4 && s.clock <= 300);
    if (oob && oobStops) running = false;
    let used;
    if (!running) used = 5 + Math.floor(R() * 3);
    else if (isHurry(s.poss)) used = C.running_hurry - 4 + Math.floor(R() * 8);
    else if (isMilking(s.poss)) used = 40 + Math.floor(R() * 4);
    else used = C.running_normal - 3 + Math.floor(R() * 12) - (oob ? 10 : 0);   // tuned: ~126 scrimmage plays/game
    // timeouts: called after a clock-running play to save time (never when the warning will stop it anyway)
    let timeout = null;
    const warningComing = (s.qtr === 2 || s.qtr === 4) && !s.warned[s.qtr] && s.clock > 120 && s.clock - used <= 120;
    if (running && allowTimeout && !warningComing && s.clock - used > 0) {
      const off = s.poss, def = other(off), diff = s.score[off] - s.score[def];
      const late2 = s.qtr === 2 && s.clock <= 60 && s.yl <= 65;
      const late4 = s.qtr >= 4 && s.clock <= 130 && diff <= 0;
      const defLate = s.qtr >= 4 && s.clock <= 170 && diff > 0 && diff <= 16;
      if ((late2 || late4) && s.to[off] > 0) timeout = off;
      else if (defLate && s.to[def] > 0) timeout = def;
      if (timeout) { s.to[timeout]--; used = 6 + Math.floor(R() * 2); running = false; }
    }
    let stoppedBy = null;
    if ((s.qtr === 2 || s.qtr === 4) && !s.warned[s.qtr] && s.clock > 120 && s.clock - used <= 120) {
      s.warned[s.qtr] = true; s.clock = 120; stoppedBy = "two-minute warning"; running = false;
    } else s.clock = Math.max(0, s.clock - used);
    s.lastRunning = running;
    return { timeout, stoppedBy };
  }

  // ---------------- possession changes
  function changePoss(newYl) {
    s.poss = other(s.poss); s.yl = clamp(newYl, 1, 99); s.down = 1; s.togo = Math.min(10, s.yl);
    s.driveId++; s.phase = "play";
    if (s.ot) s.ot.poss++;
  }
  function score(side, pts) { s.score[side] += pts; }
  function checkOtEnd() {
    if (!s.ot) return;
    const diff = s.score.home - s.score.away;
    // both teams have had the ball and someone leads -> game over
    if (diff !== 0 && s.ot.poss >= 2 && (s.ot.poss > 2 || s.ot.endedPoss >= 2)) s.final = true;
  }

  // ---------------- coaching decisions
  function fourthDecision(x) {
    const f = fourthF(x), m = P.fourth_down.models, z = {};
    for (const c of P.fourth_down.classes) z[c] = lin(m[c], f);
    z.go += goOff[s.poss] + GO_TREND;
    const fgDist = s.yl + 17, diff = x.score_differential, hs = x.half_seconds_remaining;
    if (fgDist > 62) z.fg = -Infinity;
    if (s.yl <= 38) z.punt = -Infinity;
    // late-game overrides
    if (s.qtr >= 4 && hs <= 150 && diff < 0) {
      if (diff >= -3 && fgDist <= 58) return "fg";
      if (diff < -3 || fgDist > 58) return "go";
    }
    if (s.qtr >= 4 && hs <= 600 && diff < -8) z.punt -= 2;
    const mx = Math.max(...Object.values(z));
    const e = Object.fromEntries(Object.entries(z).map(([k, v]) => [k, Math.exp(v - mx)]));
    const tot = Object.values(e).reduce((a, b) => a + b, 0);
    let u = R() * tot;
    for (const [k, v] of Object.entries(e)) { u -= v; if (u <= 0) return k; }
    return "punt";
  }
  function shouldKneel(x) {
    const off = s.poss, def = other(off), lead = s.score[off] - s.score[def];
    if (lead > 0 && s.qtr >= 4 && s.clock <= 120 && s.down < 4) {
      const kneelsLeft = 4 - s.down;                      // keep 4th down for a punt
      const burn = Math.max(0, kneelsLeft - s.to[def]) * 40 + 2;
      if (s.clock <= burn) return true;
    }
    if (s.qtr === 2 && s.clock <= 30 && s.yl >= 70 && s.down < 4) return true;
    return false;
  }
  function goForTwo(side) {
    const diff = s.score[side] - s.score[other(side)];   // after the TD, before the try
    if (s.qtr >= 4 && [-2, -5, -10, 1, 5, -9, -16].includes(diff)) return true;
    if (s.qtr >= 4 && hsr() <= 60 && diff === -1) return true;
    return R() < 0.06;
  }

  // ---------------- play builders
  function describeSpot(side, yl) {
    const own = 100 - yl;
    if (yl === 50) return "50";
    return yl > 50 ? `${code[side]} ${own}` : `${code[other(side)]} ${yl}`;
  }

  function scrimmage(x, ev, forcePass = null, hailMary = false) {
    const off = s.poss, T = teams[off];
    const zp = lin(P.playcall, playcallF(x)) + passOff[off];
    const isPass = forcePass ?? (R() < sigmoid(zp));
    let yards = 0, running = true, oob = false, turnover = null, td = false;
    const qb = T.qb;
    if (isPass) {
      const sackP = qb.sack, scrP = qb.scramble;
      const u = R();
      if (!hailMary && u < sackP) {
        yards = sampleHist(R, O.sack_yards);
        ev.kind = "sack"; ev.text = `${qb.name} sacked for ${yards} yds`;
        if (R() < O.rates.sack_fumble_lost) { turnover = "fumble"; ev.text += " — FUMBLE, lost"; add(off, qb, "QB", FP.fum, { fum: 1 }); }
      } else if (!hailMary && u < sackP + scrP) {
        yards = Math.min(sampleHist(R, O.scramble_yards), s.yl);
        oob = R() < 0.35;
        ev.kind = "run"; ev.text = `${qb.name} scrambles for ${yards} yds`;
        add(off, qb, "QB", yards * FP.yd, { rush: 1, rushYd: yards });
        ev.player = qb.name;
      } else {
        const rc = pick(R, T.receivers);
        let air = hailMary ? s.yl : clamp(sampleHist(R, O.air_yards) + Math.round(rc.adot - O.rates.league_adot), -8, s.yl + 2);
        const bin = O.by_air.find((b) => air >= b.lo && air < b.hi) ?? O.by_air[O.by_air.length - 1];
        let pComp = clamp(bin.comp + qb.comp_adj + rc.catch_adj, 0.05, 0.95);
        let pInt = bin.int * qb.int_mult;
        if (hailMary) { pComp = s.yl <= 50 ? 0.1 : 0.04; pInt = 0.2; }
        const u2 = R();
        add(off, rc, rc.pos, 0, { tgt: 1 });
        ev.player = rc.name;
        if (u2 < pInt) {
          turnover = "int"; yards = air;
          ev.kind = "int"; ev.text = `${qb.name} pass deep${air > 15 ? "" : " short"} intended for ${rc.name} — INTERCEPTED`;
          add(off, qb, "QB", FP.int, { int: 1 });
        } else if (u2 < pInt + pComp) {
          const yac = Math.round(Math.max(sampleHist(R, bin.yac), -3) * (bin.lo >= 0 ? rc.yac_mult : 1));
          yards = Math.min(air + (hailMary ? 99 : yac), s.yl);
          oob = R() < O.rates.catch_oob;
          ev.kind = "pass"; ev.text = `${qb.name} pass ${air >= 15 ? "deep" : "short"} to ${rc.name} for ${yards} yds`;
          ev.air = air;
          add(off, qb, "QB", yards * FP.passYd, { passYd: yards });
          add(off, rc, rc.pos, FP.rec + yards * FP.yd, { rec: 1, recYd: yards });
          if (yards < s.yl && R() < O.rates.catch_fumble_lost) { turnover = "fumble"; ev.text += " — FUMBLE, lost"; add(off, rc, rc.pos, FP.fum, { fum: 1 }); }
        } else {
          running = false; ev.kind = "inc";
          ev.text = `${qb.name} pass ${air >= 15 ? "deep" : "short"} incomplete to ${rc.name}`;
        }
      }
    } else {
      const rb = pick(R, T.rushers);
      const h = rb.pos === "QB" ? O.qb_run_yards : O.rb_run_yards;
      let y = sampleHist(R, h);
      if (y > 0) y = Math.round(y * rb.ypc_mult);
      yards = Math.min(y, s.yl);
      oob = R() < O.rates.run_oob;
      ev.kind = "run"; ev.player = rb.name; ev.text = `${rb.name} rush for ${yards} yds`;
      add(off, rb, rb.pos, yards * FP.yd, { rush: 1, rushYd: yards });
      if (yards < s.yl && R() < O.rates.run_fumble_lost) { turnover = "fumble"; ev.text += " — FUMBLE, lost"; add(off, rb, rb.pos, FP.fum, { fum: 1 }); }
    }
    ev.yards = yards;
    if (!turnover && yards >= s.yl) td = true;
    return { yards, running, oob, turnover, td, isPass };
  }

  function touchdown(ev, side) {
    score(side, 6);
    ev.td = true; ev.text += " — TOUCHDOWN";
    const T = teams[side];
    if (ev.kind === "pass") {
      add(side, T.qb, "QB", FP.passTd, { passTd: 1 });
      const rc = T.receivers.find((r) => r.name === ev.player);
      add(side, rc, rc.pos, FP.td, { td: 1 });
    } else {
      const r = T.rushers.find((x) => x.name === ev.player) ?? T.qb;
      add(side, r, r.pos ?? "QB", FP.td, { td: 1 });
    }
    s.phase = "pat"; s.yl = 15; s.down = 0;
  }

  // ---------------- one step
  function next() {
    if (s.final) return null;
    s.playNo++;
    const before = { poss: s.poss, yl: s.yl, down: s.down, togo: s.togo, qtr: s.qtr, clock: s.clock, driveId: s.driveId };
    const ev = { n: s.playNo, before, kind: "", text: "", yards: 0, td: false, offense: code[s.poss], side: s.poss };
    const x = situation(s);

    if (s.phase === "kickoff") {
      const kick = s.kicker, rec = other(kick);
      const diff = s.score[kick] - s.score[rec];
      const onside = s.qtr >= 4 && hsr() <= 300 && diff < 0 && diff >= -16;
      ev.offense = code[kick]; ev.side = kick; ev.kind = "kickoff";
      if (onside && R() < S.onside_recover) {
        s.poss = rec; changePoss(55); ev.text = `${code[kick]} onside kick — RECOVERED by ${code[kick]}!`;
      } else if (onside) {
        s.poss = kick; changePoss(45); ev.text = `${code[kick]} onside kick, recovered by ${code[rec]}`;
      } else if (R() < S.kick_return_td) {
        s.poss = kick; changePoss(70); score(rec, 6); ev.td = true;
        ev.text = `Kickoff returned for a ${code[rec]} TOUCHDOWN!`; s.phase = "pat"; s.yl = 15;
      } else {
        const start = sampleHist(R, S.kick_start_yl100);
        s.poss = kick; changePoss(start);
        ev.text = `${code[kick]} kicks off; ${code[rec]} ball at ${describeSpot(rec, start)}`;
      }
      if (s.phase !== "pat") s.clock = Math.max(0, s.clock - (R() < 0.4 ? 0 : 5));
      return finish(ev);
    }

    if (s.phase === "pat") {
      const side = s.poss;
      ev.kind = "pat";
      if (goForTwo(side)) {
        const ok = R() < S.two_pt_success;
        if (ok) {
          score(side, 2);
          const T = teams[side];
          if (R() < 0.55) { add(side, T.qb, "QB", FP.two); const rc = pick(R, T.receivers); add(side, rc, rc.pos, FP.two); }
          else { const rb = pick(R, T.rushers); add(side, rb, rb.pos, FP.two); }
        }
        ev.text = `${code[side]} two-point try ${ok ? "is GOOD" : "fails"}`;
      } else {
        const ok = R() < S.xp_make;
        if (ok) score(side, 1);
        add(side, { name: teams[side].kicker }, "K", ok ? 1 : -1);
        ev.text = `${teams[side].kicker} extra point ${ok ? "is good" : "is NO GOOD"}`;
      }
      s.phase = "kickoff"; s.kicker = side;
      if (s.ot) { s.ot.endedPoss = Math.max(s.ot.endedPoss, s.ot.poss); checkOtEnd(); }
      return finish(ev);
    }

    // ---------------- scrimmage down
    const off = s.poss, def = other(off), diff = s.score[off] - s.score[def];
    const lastPlay = s.clock <= 6 && (s.qtr === 2 || s.qtr >= 4);
    const fgDist = s.yl + 17;
    let action = "play";
    if (shouldKneel(x)) action = "kneel";
    else if (lastPlay && fgDist <= 60 && (s.qtr === 2 || (diff >= -3 && diff <= 0))) action = "fg";
    else if (lastPlay && s.qtr >= 4 && diff < 0) action = "hail";
    else if (s.down === 4) action = fourthDecision(x);
    else if (!s.lastRunning ? false : (hsr() <= 40 && s.to[off] === 0 && (diff <= 0 || s.qtr === 2) && s.clock > 6)) action = "spike";
    ev.decision = action;

    if (action === "kneel") {
      ev.kind = "kneel"; ev.text = `${teams[off].qb.name} kneels`; ev.yards = -1;
      s.yl = Math.min(99, s.yl + 1); s.down++; s.togo++;
      const k = runClock(true);
      if (k.timeout) ev.timeout = code[k.timeout];
      if (s.down > 4) { changePoss(100 - s.yl); ev.text += " — turnover on downs"; }
      return finish(ev);
    }
    if (action === "spike") {
      ev.kind = "spike"; ev.text = `${teams[off].qb.name} spikes the ball`;
      s.down++; s.clock = Math.max(0, s.clock - 3); s.lastRunning = false;
      return finish(ev);
    }
    if (action === "punt") {
      let net = sampleHist(R, S.punt_net);
      let landing = s.yl - net, recYl;
      if (landing <= 0) recYl = (s.yl < 60 && R() < 0.55) ? 100 - (5 + Math.floor(R() * 10)) : 80;
      else recYl = 100 - landing;
      ev.kind = "punt"; ev.text = `Punt; ${code[def]} takes over at ${describeSpot(def, recYl)}`;
      runClock(false);
      endPossession(); changePoss(recYl);
      return finish(ev);
    }
    if (action === "fg") {
      const dist = s.yl + 17, ok = R() < (S.fg_make[dist] ?? 0);
      ev.kind = "fg"; ev.text = `${teams[off].kicker} ${dist}-yd field goal ${ok ? "is GOOD" : "is NO GOOD"}`;
      add(off, { name: teams[off].kicker }, "K", ok ? fgPts(dist) : -1);
      runClock(false);
      endPossession();
      if (ok) { score(off, 3); s.phase = "kickoff"; s.kicker = off; checkOtEnd(); }
      else changePoss(Math.min(80, 100 - (s.yl + 7)));
      return finish(ev);
    }

    // run or pass (normal down, 4th-down go, hail mary)
    const res = scrimmage(x, ev, action === "hail" ? true : null, action === "hail");
    if (action === "go") ev.text = `4th-down try: ${ev.text}`;
    const scoreOrTurnover = res.td || res.turnover || s.yl - res.yards >= 100;
    const willChangePoss = s.down === 4 && res.yards < s.togo;
    const clockInfo = runClock(res.running && !scoreOrTurnover && !willChangePoss, res.oob, !scoreOrTurnover && !willChangePoss);
    if (clockInfo.timeout) ev.timeout = code[clockInfo.timeout];
    if (clockInfo.stoppedBy) ev.note = clockInfo.stoppedBy;

    if (res.turnover) {
      const spot = s.yl - res.yards;
      if (res.turnover === "int" && R() < 0.035) {
        endPossession(); s.poss = def; score(def, 6); ev.td = true; ev.text += " — returned for a TOUCHDOWN";
        s.phase = "pat"; s.yl = 15; s.driveId++;
      } else {
        const ret = res.turnover === "int" ? Math.floor(R() * 15) : 0;
        endPossession();
        changePoss(spot <= 0 ? 80 : clamp(100 - spot - ret, 1, 99));   // picked in the end zone -> touchback
      }
    } else if (res.td) {
      touchdown(ev, off);
      endPossession(false);                                 // OT result is checked after the try
    } else if (s.yl - res.yards >= 100) {
      ev.text += " — SAFETY"; score(def, 2); endPossession();
      s.phase = "kickoff"; s.kicker = off; checkOtEnd();
    } else {
      s.yl -= res.yards;
      if (res.yards >= s.togo) { s.down = 1; s.togo = Math.min(10, s.yl); ev.firstDown = true; }
      else {
        s.down++; s.togo -= res.yards;
        if (s.down > 4) { ev.text += " — turnover on downs"; endPossession(); changePoss(100 - s.yl); }
      }
    }
    return finish(ev);
  }

  function endPossession(check = true) {
    if (s.ot) s.ot.endedPoss = Math.max(s.ot.endedPoss, s.ot.poss);
    if (check) checkOtEnd();
  }

  // ---------------- quarter / game transitions
  function finish(ev) {
    if (!s.final && s.clock <= 0 && s.phase !== "pat") {
      ev.endOf = s.qtr <= 4 ? `End of ${ORD[s.qtr] ?? "OT"} quarter` : "End of overtime";
      if (s.qtr === 1 || s.qtr === 3) { s.qtr++; s.clock = 900; }
      else if (s.qtr === 2) {
        s.qtr = 3; s.clock = 900; s.to = { home: 3, away: 3 }; s.lastRunning = false;
        s.phase = "kickoff"; s.kicker = receiveFirst; s.driveId++;
        ev.endOf = "Halftime";
      } else if (s.qtr === 4 && s.score.home === s.score.away) {
        s.qtr = 5; s.clock = 600; s.to = { home: 2, away: 2 }; s.lastRunning = false;
        const rec = R() < 0.5 ? "home" : "away";
        s.phase = "kickoff"; s.kicker = other(rec); s.ot = { poss: 0, endedPoss: 0 }; s.driveId++;
        ev.endOf = "End of regulation — OVERTIME";
      } else s.final = true;
    }
    ev.after = { poss: s.poss, yl: s.yl, down: s.down, togo: s.togo, qtr: s.qtr, clock: s.clock, phase: s.phase,
      score: { ...s.score }, to: { ...s.to }, driveId: s.driveId };
    ev.final = s.final;
    return ev;
  }

  return { state: s, code, teams, fantasy, next, describeSpot };
}
