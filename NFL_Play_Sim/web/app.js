// Multi-game viewer: 1-10 games at once. Each game is a GameTile (scorebug, play call bar, drive-chart field);
// one shared clock advances every unfinished game by one play per tick.
import { createGame } from "./engine.js";
import { absX, drawField, KIND_COLORS, el, logo } from "./field.js";

const ORD = ["", "1st", "2nd", "3rd", "4th"];
const QTR = ["", "1ST", "2ND", "3RD", "4TH", "OT"];
const $ = (id) => document.getElementById(id);
const fmtClock = (c) => `${Math.floor(c / 60)}:${String(c % 60).padStart(2, "0")}`;
const FIELD_RATIO = 1200 / 533;

let P, G, T;
let tiles = [], count = 1, timer = null, paused = false, speed = 5000, running = false;

// ------------------------------------------------------------------ play labels
const isGoodFg = (ev) => ev.kind === "fg" && /is GOOD/.test(ev.text);
function classOf(ev) {
  if (ev.td || isGoodFg(ev) || /SAFETY|is GOOD/.test(ev.text)) return "td";
  if (/FUMBLE|INTERCEPTED|turnover on downs/.test(ev.text)) return "neg";
  return { run: "run", pass: "pass", inc: "inc", sack: "neg", int: "neg", kneel: "inc", spike: "inc" }[ev.kind] ?? "kick";
}
function tagOf(ev) {
  if (ev.td) return "Touchdown";
  if (/SAFETY/.test(ev.text)) return "Safety";
  if (/INTERCEPTED/.test(ev.text)) return "Interception";
  if (/FUMBLE/.test(ev.text)) return "Fumble";
  if (/turnover on downs/.test(ev.text)) return "Turnover on downs";
  if (ev.kind === "fg") return isGoodFg(ev) ? "Field goal" : "No good";
  if (ev.kind === "pat") return /two-point/.test(ev.text) ? "2-pt try" : "Extra point";
  if (ev.kind === "run" || ev.kind === "pass" || ev.kind === "sack") return `${ev.kind === "pass" ? "Pass" : ev.kind === "sack" ? "Sack" : "Run"} ${ev.yards > 0 ? "+" : ""}${ev.yards}`;
  return { inc: "Incomplete", kneel: "Kneel", spike: "Spike", punt: "Punt", kickoff: "Kickoff" }[ev.kind] ?? "";
}

// ------------------------------------------------------------------ one game tile
class GameTile {
  constructor(parent, home, away, meta = null) {
    this.home = home; this.away = away; this.meta = meta;
    const root = document.createElement("article");
    root.className = "tile";
    root.style.setProperty("--home", T[home].color); root.style.setProperty("--home2", T[home].color2);
    root.style.setProperty("--away", T[away].color); root.style.setProperty("--away2", T[away].color2);
    const side = (s, c) => `
      <div class="side ${s}">
        <img class="logo" src="${logo(c)}" alt="">
        <div class="who"><div class="nick">${c}</div><div class="tos"><i></i><i></i><i></i></div></div>
        <div class="score">0</div>
      </div>`;
    root.innerHTML = `
      <section class="bug">${side("away", away)}${side("home", home)}
        <div class="time"><span class="qtr">${meta ? meta.day : "1ST"}</span><span class="clock">${meta ? meta.time : "15:00"}</span></div>
        <div class="situ"><span class="dd">KICKOFF</span></div>
      </section>
      <section class="call"><span class="tag"></span><span class="text">${T[away].nick} at ${T[home].nick}${meta ? ` · ${meta.stadium}${meta.neutral ? " (neutral site)" : ""}` : ""}</span></section>
      <div class="fieldwrap"><svg viewBox="0 0 1200 533" preserveAspectRatio="xMidYMid meet" role="img" aria-label="${T[away].nick} at ${T[home].nick} drive chart"></svg></div>`;
    parent.appendChild(root);
    this.root = root;
    this.q = (sel) => root.querySelector(sel);
    this.L = drawField(this.q("svg"), T, home);
    this.lane = 0; this.curDrive = -1; this.anim = null; this.flashTimer = null; this.game = null;
  }

  start(seed) {
    this.game = createGame(P, G, this.home, this.away, seed, { injuries: G.injuries });
    this.L.ball.setAttribute("opacity", 1);
    this.placeBall(absX(this.game.state.kicker, 65), false);
    this.renderBug();
  }
  get final() { return !this.game || this.game.state.final; }

  step(animate) {
    if (this.final) return null;
    const ev = this.game.next();
    if (!ev) return null;
    this.drawPlay(ev, animate);
    this.renderBug();
    const extra = [ev.injury ?? "", ev.timeout ? `Timeout, ${T[ev.timeout].nick}` : "", ev.note ? ev.note[0].toUpperCase() + ev.note.slice(1) : ""].filter(Boolean).join(" · ");
    this.setCall(ev.text.replace(/ — /g, " · ") + (extra ? `  ·  ${extra}` : ""), tagOf(ev), classOf(ev));
    if (ev.td) this.flash("TOUCHDOWN", "flash-td");
    else if (isGoodFg(ev)) this.flash("FIELD GOAL", "flash-fg");
    else if (/INTERCEPTED|FUMBLE/.test(ev.text)) this.flash("TURNOVER", "flash-neg");
    else if (ev.timeout) this.flash(`TIMEOUT ${ev.timeout}`, "flash-to");
    return ev;
  }
  skipToEnd() {
    let ev, last;
    while (!this.final && (ev = this.game.next())) { last = ev; this.drawPlay(ev, false); }
    if (last) this.setCall(last.text.replace(/ — /g, " · "), tagOf(last), classOf(last));
    clearTimeout(this.flashTimer); this.q(".situ").className = "situ";
    this.renderBug();
  }

  setCall(text, tag = "", cls = "") {
    this.q(".call .text").textContent = text;
    const t = this.q(".tag");
    t.textContent = tag; t.className = `tag ${tag ? "on" : ""} ${cls}`;
    this.q(".call").className = `call ${cls === "td" ? "td" : ""}`;
  }
  flash(text, cls) {
    clearTimeout(this.flashTimer);
    const s = this.q(".situ");
    s.className = `situ ${cls}`; this.q(".dd").textContent = text;
    this.flashTimer = setTimeout(() => { s.className = "situ"; this.renderBug(); }, Math.min(2600, Math.max(speed - 600, 400)));
  }

  drawPlay(ev, animate) {
    const b = ev.before, a = ev.after, L = this.L;
    if (b.driveId !== this.curDrive) { L.drive.innerHTML = ""; this.lane = 0; this.curDrive = b.driveId; }
    const y = 112 + (this.lane % 9) * 36; this.lane++;
    let x0, x1;
    const kind = ev.kind;
    if (kind === "kickoff") { x0 = absX(ev.side, 65); x1 = a.phase === "play" ? absX(a.poss, a.yl) : x0; }
    else if (kind === "pat") { x0 = x1 = absX(ev.side, 15); }
    else if (kind === "punt" || (kind === "fg" && !isGoodFg(ev))) { x0 = absX(b.poss, b.yl); x1 = a.phase === "play" ? absX(a.poss, a.yl) : x0; }
    else if (kind === "fg") { x0 = absX(b.poss, b.yl); x1 = absX(b.poss, 0); }
    else { x0 = absX(b.poss, b.yl); x1 = absX(b.poss, b.yl - (ev.yards ?? 0)); }
    const cls = classOf(ev), color = KIND_COLORS[cls];
    if (kind === "inc" || kind === "spike" || kind === "pat" || Math.abs(x1 - x0) < 4) {
      el("circle", { cx: x0, cy: y, r: 6, fill: color, opacity: .95 }, L.drive);
    } else {
      el("line", { x1: x0, y1: y, x2: x1, y2: y, stroke: color, "stroke-width": 7, "stroke-linecap": "round",
        "marker-end": `url(#ah-${cls})`, opacity: .95 }, L.drive);
    }
    if (["run", "pass", "sack"].includes(kind)) {
      el("text", { x: Math.max(x0, x1) + 14, y: y + 5, fill: "#fff", "font-size": 15, "font-weight": 700, stroke: "#0006", "stroke-width": 3, "paint-order": "stroke" }, L.drive)
        .textContent = `${ev.yards > 0 ? "+" : ""}${ev.yards}`;
    }
    let bx = x1;
    if (a.phase === "play") bx = absX(a.poss, a.yl);
    else if (a.phase === "kickoff") bx = absX(this.game.state.kicker, 65);
    else if (a.phase === "pat") bx = absX(a.poss, 2);
    this.placeBall(bx, animate, ["pass", "punt", "kickoff", "fg"].includes(kind));
    if (a.phase === "play" && !ev.final) {
      const los = absX(a.poss, a.yl), fd = absX(a.poss, Math.max(a.yl - a.togo, 0));
      L.los.setAttribute("x1", los); L.los.setAttribute("x2", los); L.los.setAttribute("opacity", .9);
      L.fd.setAttribute("x1", fd); L.fd.setAttribute("x2", fd); L.fd.setAttribute("opacity", a.togo >= a.yl ? 0 : .9);
    } else { L.los.setAttribute("opacity", 0); L.fd.setAttribute("opacity", 0); }
  }

  placeBall(x, animate, arc = false) {
    cancelAnimationFrame(this.anim);
    const ball = this.L.ball, x0 = +ball.getAttribute("cx");
    if (!animate) { ball.setAttribute("cx", x); ball.setAttribute("cy", 266); return; }
    const t0 = performance.now(), dur = 900;
    const stepFn = (now) => {
      const t = Math.min(1, (now - t0) / dur), e = t < .5 ? 2 * t * t : 1 - (-2 * t + 2) ** 2 / 2;
      ball.setAttribute("cx", x0 + (x - x0) * e);
      ball.setAttribute("cy", 266 - (arc ? Math.sin(Math.PI * t) * 110 : 0));
      if (t < 1) this.anim = requestAnimationFrame(stepFn);
    };
    this.anim = requestAnimationFrame(stepFn);
  }

  renderBug() {
    const s = this.game.state;
    for (const side of ["away", "home"]) {
      const box = this.q(`.side.${side}`);
      box.querySelector(".score").textContent = s.score[side];
      box.querySelector(".tos").innerHTML = [0, 1, 2].map((i) => `<i class="${i < s.to[side] ? "" : "used"}"></i>`).join("");
      box.classList.toggle("poss", !s.final && s.phase === "play" && s.poss === side);
    }
    this.root.classList.toggle("done", s.final);
    if (this.q(".situ").className !== "situ") return;      // a flash banner is showing
    if (s.final) {
      this.q(".qtr").textContent = s.ot ? "OVERTIME" : ""; this.q(".clock").textContent = "FINAL";
      this.q(".dd").textContent = s.score.home === s.score.away ? "TIE"
        : `${T[s.score.home > s.score.away ? this.home : this.away].nick.toUpperCase()} WIN`;
      return;
    }
    this.q(".qtr").textContent = QTR[Math.min(s.qtr, 5)];
    this.q(".clock").textContent = fmtClock(s.clock);
    this.q(".dd").textContent = s.phase === "kickoff" ? "KICKOFF" : s.phase === "pat" ? "PAT / 2-PT"
      : `${ORD[s.down]} & ${s.togo >= s.yl ? "Goal" : s.togo}  ·  ${this.game.describeSpot(s.poss, s.yl)}`;
  }
}

// ------------------------------------------------------------------ layout: biggest tiles that fit the screen
function layout() {
  const wrap = $("games");
  wrap.classList.toggle("multi", count > 1);
  document.body.classList.toggle("multi", count > 1);
  wrap.style.maxWidth = "";
  if (count === 1) { wrap.style.removeProperty("--tw"); return; }
  const gap = 12, W = wrap.clientWidth - 2;              // 2px slack so rounding never wraps a row
  const H = Math.max(window.innerHeight - wrap.getBoundingClientRect().top - 16, 320);
  const tile = wrap.querySelector(".tile");
  const chrome = tile ? tile.offsetHeight - tile.querySelector(".fieldwrap").offsetHeight : 110;
  let best = null;
  for (let c = 1; c <= count; c++) {
    const rows = Math.ceil(count / c);
    const wByWidth = (W - (c - 1) * gap) / c;
    const wByHeight = ((H - (rows - 1) * gap) / rows - chrome) * FIELD_RATIO;
    const w = Math.min(wByWidth, wByHeight);
    const empty = (c * rows - count) / c;                  // ragged last rows look lopsided: prefer even grids
    const score = w * (1 - 0.5 * empty);
    if (!best || score > best.score) best = { c, w, score };
  }
  const tw = Math.floor(Math.max(best.w, 230));
  wrap.style.setProperty("--tw", `${tw}px`);
  wrap.style.maxWidth = `${best.c * tw + (best.c - 1) * gap + 1}px`;   // exactly best.c tiles per row
}

// ------------------------------------------------------------------ slates: custom (random / picked) or a real schedule week
let mode = "custom";                 // "custom" | "week"
let S = null;                        // schedule json
let week = null;                     // { num, windows, wi, results: {id: {...}}, banked: [fantasy rows], auto }
let pairs = [];

function shuffle(a) {
  for (let i = a.length - 1; i > 0; i--) { const j = Math.floor(Math.random() * (i + 1)); [a[i], a[j]] = [a[j], a[i]]; }
  return a;
}
function matchups() {
  if (count === 1) return [{ home: $("home").value, away: $("away").value }];
  const t = shuffle(Object.keys(G.teams));
  return Array.from({ length: count }, (_, i) => ({ home: t[2 * i], away: t[2 * i + 1] }));
}

const toMin = (t) => +t.slice(0, 2) * 60 + +t.slice(3, 5);
const fmtTime = (t) => { const h = +t.slice(0, 2), m = t.slice(3, 5); return `${(h + 11) % 12 + 1}:${m} ${h >= 12 ? "PM" : "AM"}`; };
const fmtDate = (d, opts = { weekday: "short", month: "short", day: "numeric" }) => new Date(`${d}T12:00:00`).toLocaleDateString("en-US", opts);
function windowName(w) {
  const g = w.games[0], h = +g.time_et.slice(0, 2), d = g.weekday;
  if (h < 12) return `${d} morning`;
  if (d === "Sunday") return h < 16 ? "Sunday early" : h < 19 ? "Sunday late" : "Sunday Night";
  if (h >= 19) return `${d} Night`;
  return `${d} ${h < 16 ? "afternoon" : "late"}`;
}
// Games kicking off on the same day within 30 minutes of each other play as one window (4:05 + 4:25, etc.)
function buildWindows(num) {
  const wins = [];
  for (const g of S.games.filter((x) => x.week === num)) {
    const w = wins.find((w) => w.date === g.date && Math.abs(w.start - toMin(g.time_et)) <= 30);
    if (w) w.games.push(g); else wins.push({ date: g.date, start: toMin(g.time_et), games: [g] });
  }
  for (const w of wins) {
    w.name = windowName(w);
    const times = [...new Set(w.games.map((g) => fmtTime(g.time_et)))];
    w.label = `${fmtDate(w.date)} · ${times.join(" / ")} ET`;
  }
  return wins;
}
const metaOf = (g) => ({ day: g.weekday.slice(0, 3).toUpperCase(), time: fmtTime(g.time_et).replace(" ", "\u202f"), stadium: g.stadium, neutral: g.neutral });

function loadWeek(num) {
  const windows = buildWindows(num);
  week = { num, windows, wi: 0, results: {}, banked: [], auto: false };
  loadWindow(0);
}
function loadWindow(i) {
  week.wi = i;
  pairs = week.windows[i].games.map((g) => ({ home: g.home, away: g.away, game: g }));
  count = pairs.length;
  buildSlate(false);
  renderWindows();
  layout();                                                // the window strip changes the height left for tiles
}

function buildSlate(reshuffle = true) {
  clearTimeout(timer);
  running = false;
  const wrap = $("games");
  wrap.innerHTML = "";
  if (mode === "custom" && (reshuffle || !pairs.length)) pairs = matchups();
  if (mode === "custom" && count === 1 && pairs[0].home === pairs[0].away) { tiles = []; wrap.innerHTML = `<p class="note">Pick two different teams.</p>`; return; }
  tiles = pairs.map((p) => new GameTile(wrap, p.home, p.away, p.game ? metaOf(p.game) : null));
  tiles.forEach((t, i) => { t.sched = pairs[i].game ?? null; });
  layout();
  requestAnimationFrame(layout);                           // re-measure once fonts and logos settle
  renderFantasy();
  renderResults();
  $("pause").disabled = true; $("skip").disabled = true;
  $("start").textContent = "Kick off";
}
function start() {
  if (!tiles.length || running || tiles.some((t) => t.game)) buildSlate(false);   // restart replays the same matchups
  if (!tiles.length) return;
  const base = Date.now() & 0x7fffffff;
  tiles.forEach((t, i) => t.start(base + i * 7919));
  running = true; paused = false;
  if (week) {
    week.auto = true;
    const w = week.windows[week.wi];
    $("status").textContent = `Live: ${w.name} · ${w.label} · window ${week.wi + 1} of ${week.windows.length}`;
  }
  $("pause").disabled = false; $("pause").textContent = "Pause"; $("skip").disabled = false; $("start").textContent = "Restart";
  renderFantasy();
  renderWindows();
  timer = setTimeout(tick, Math.min(speed, 1500));
}
function schedule() { clearTimeout(timer); timer = setTimeout(tick, speed); }
function tick() {
  if (!running || paused) return;
  const animate = speed >= 700;
  for (const t of tiles) t.step(animate);
  renderFantasy();
  if (tiles.every((t) => t.final)) done(); else schedule();
}
function skip() {
  clearTimeout(timer);
  for (const t of tiles) t.skipToEnd();
  done();
}
function done() {
  clearTimeout(timer); running = false;
  $("pause").disabled = true; $("skip").disabled = true;
  if (mode === "week" && week) {
    for (const t of tiles) if (t.game && t.sched) bank(t.sched, t.game);
    renderResults();
    renderWindows();
    const next = week.wi + 1;
    if (next < week.windows.length && week.auto) {
      $("start").textContent = "Restart";
      $("status").textContent = `Next up: ${week.windows[next].name} · ${week.windows[next].label}`;
      timer = setTimeout(() => { loadWindow(next); start(); }, Math.min(3500, Math.max(speed, 1200)));
    } else if (next >= week.windows.length) $("status").textContent = `Week ${week.num} complete`;
  }
  renderFantasy();
}
// record a finished game: score and fantasy lines
function bank(g, game) {
  if (week.results[g.id]) return;
  const s = game.state;
  week.results[g.id] = { away: s.score.away, home: s.score.home, ot: !!s.ot };
  week.banked.push(...Object.values(game.fantasy).map((f) => ({ ...f, line: { ...f.line } })));
}
// simulate every game of the week that has no result yet, instantly (current window included)
function simWeek() {
  if (!week) return;
  clearTimeout(timer); week.auto = false;
  for (const t of tiles) { if (!t.game) t.start((Date.now() & 0x7fffffff) + Math.floor(Math.random() * 1e6)); t.skipToEnd(); }
  running = false;
  for (const t of tiles) if (t.sched) bank(t.sched, t.game);
  for (const w of week.windows) {                          // every unplayed game, including windows skipped past
    for (const g of w.games) {
      if (week.results[g.id]) continue;
      const game = createGame(P, G, g.home, g.away, (Date.now() & 0x7fffffff) + Math.floor(Math.random() * 1e9), { injuries: G.injuries });
      while (game.next());
      bank(g, game);
    }
  }
  $("pause").disabled = true; $("skip").disabled = true;
  $("status").textContent = `Week ${week.num} complete`;
  renderResults(); renderWindows(); renderFantasy();
}

function windowState(i) {
  const w = week.windows[i];
  if (w.games.every((g) => week.results[g.id])) return "final";
  if (i === week.wi && running) return "live";
  return "upcoming";
}
function renderWindows() {
  const box = $("windows");
  if (mode !== "week" || !week) { box.hidden = true; return; }
  box.hidden = false;
  box.innerHTML = week.windows.map((w, i) => {
    const st = windowState(i);
    return `<button class="win ${st} ${i === week.wi ? "cur" : ""}" data-i="${i}">
      <span class="wname">${w.name}</span><span class="wlabel">${w.label}</span>
      <span class="wcount">${w.games.length} game${w.games.length > 1 ? "s" : ""}${st === "final" ? " · final" : st === "live" ? " · live" : ""}</span></button>`;
  }).join("");
  for (const b of box.querySelectorAll("button")) b.onclick = () => {
    if (running) return;
    clearTimeout(timer); week.auto = false;
    loadWindow(+b.dataset.i);
    $("status").textContent = "";
  };
  if (!running && !$("status").textContent) $("status").textContent = `${week.windows[week.wi].name} · ${week.windows[week.wi].label}`;
}
function renderResults() {
  const box = $("results");
  if (mode !== "week" || !week) { box.hidden = true; return; }
  box.hidden = false;
  const done = Object.keys(week.results).length, total = week.windows.reduce((s, w) => s + w.games.length, 0);
  box.innerHTML = `<h2>Week ${week.num} scoreboard <small>${done} of ${total} final · actual 2026 result shown where played</small></h2><div class="rgrid">` +
    week.windows.map((w) => `<div class="rwin"><div class="rhead">${w.name} <span>${w.label}</span></div>` +
      w.games.map((g) => {
        const r = week.results[g.id];
        const cell = (side) => `<span class="rteam ${r && r[side] > r[side === "home" ? "away" : "home"] ? "won" : ""}"><img src="${logo(g[side])}" alt="">${g[side]}<b>${r ? r[side] : ""}</b></span>`;
        const act = g.actual ? `<span class="ract">actual ${g.actual.away}–${g.actual.home}</span>` : "";
        return `<div class="rgame">${cell("away")}<span class="rat">@</span>${cell("home")}${r?.ot ? '<span class="rot">OT</span>' : ""}${act}</div>`;
      }).join("") + "</div>").join("") + "</div>";
}

// ------------------------------------------------------------------ fantasy
function lineText(f) {
  const l = f.line, parts = [];
  if (l.passYd || (f.pos === "QB" && (l.passTd || l.int))) parts.push(`${l.passYd} pass yd${l.passTd ? `, ${l.passTd} TD` : ""}${l.int ? `, ${l.int} INT` : ""}`);
  if (l.rush) parts.push(`${l.rush} car, ${l.rushYd} yd`);
  if (l.tgt) parts.push(`${l.rec}/${l.tgt} rec, ${l.recYd} yd`);
  if (l.td && f.pos !== "QB") parts.push(`${l.td} TD`);
  if (l.fum) parts.push(`${l.fum} FL`);
  return parts.join(" · ");
}
const prevPts = {};
function row(f, withTeam) {
  const k = `${f.team}:${f.name}`, fl = prevPts[k] !== undefined && prevPts[k] !== f.pts;
  prevPts[k] = f.pts;
  return `<tr class="${fl ? "flash" : ""}">${withTeam ? `<td class="tm"><img src="${logo(f.team)}" alt="${f.team}"></td>` : ""}<td class="pos">${f.pos}</td><td>${f.name}</td><td class="line">${lineText(f)}</td><td class="pts">${f.pts.toFixed(1)}</td></tr>`;
}
function renderFantasy() {
  const box = $("fantasy");
  const live = tiles.filter((t) => t.game);
  if (mode === "week" && week) {
    const liveRows = live.filter((t) => !week.results[t.sched?.id]).flatMap((t) => Object.values(t.game.fantasy));
    const all = [...week.banked, ...liveRows].sort((a, b) => b.pts - a.pts);
    $("fTitle").textContent = `Week ${week.num} fantasy leaders`;
    if (!all.length) { box.className = "fantasy"; box.innerHTML = `<p class="note">Kick off to start scoring.</p>`; return; }
    const n = 20, top = all.slice(0, n);
    box.className = "fantasy two";
    box.innerHTML = [top.slice(0, n / 2), top.slice(n / 2)].map((part) => `<table>${part.map((f) => row(f, true)).join("")}</table>`).join("");
    return;
  }
  if (!live.length) { box.className = "fantasy"; box.innerHTML = `<p class="note">Kick off to start scoring.</p>`; return; }
  if (count === 1) {
    const g = live[0].game;
    $("fTitle").textContent = "Fantasy scoreboard";
    box.className = "fantasy two";
    box.innerHTML = ["away", "home"].map((side) => {
      const c = g.code[side], all = Object.values(g.fantasy).filter((f) => f.side === side);
      const tot = all.reduce((s, f) => s + f.pts, 0);
      return `<div><div class="fhead" style="background:${T[c].color}"><img src="${logo(c)}" alt=""><span>${T[c].nick}</span><span class="tot">${tot.toFixed(1)}</span></div>` +
        `<table>${all.sort((a, b) => b.pts - a.pts).slice(0, 9).map((f) => row(f, false)).join("")}</table></div>`;
    }).join("");
    return;
  }
  $("fTitle").textContent = `Fantasy leaders · ${count} games`;
  const all = live.flatMap((t) => Object.values(t.game.fantasy)).sort((a, b) => b.pts - a.pts);
  const n = 16, top = all.slice(0, n);
  box.className = "fantasy two";
  box.innerHTML = [top.slice(0, n / 2), top.slice(n / 2)].map((part) => `<table>${part.map((f) => row(f, true)).join("")}</table>`).join("");
}

// ------------------------------------------------------------------ setup
async function init() {
  [P, G, T, S] = await Promise.all(["../params/params.json", "../params/game.json", "../params/teams.json", "../params/schedule_2026.json"]
    .map((u) => fetch(u).then((r) => r.json())));
  const weeks = [...new Set(S.games.map((g) => g.week))];
  const upcoming = S.games.find((g) => !g.actual)?.week ?? 1;
  $("mode").innerHTML = `<option value="custom">Custom slate</option>` + weeks.map((w) => {
    const gs = S.games.filter((g) => g.week === w), d0 = gs[0].date, d1 = gs[gs.length - 1].date;
    const md = { month: "short", day: "numeric" };
    const span = d0 === d1 ? fmtDate(d0, md) : `${fmtDate(d0, md)}–${fmtDate(d1, md)}`;
    return `<option value="${w}">${S.season} Week ${w} · ${span}${w === upcoming ? " (next)" : ""}</option>`;
  }).join("");
  $("mode").onchange = () => {
    const v = $("mode").value;
    clearTimeout(timer); running = false;
    $("status").textContent = "";
    if (v === "custom") {
      mode = "custom"; week = null;
      count = +$("count").querySelector(".on").dataset.n;
      $("customCtl").hidden = false; $("simWeek").hidden = true;
      $("pick").hidden = count > 1; $("reshuffle").hidden = count === 1;
      renderWindows(); buildSlate();
    } else {
      mode = "week";
      $("customCtl").hidden = true; $("simWeek").hidden = false;
      loadWeek(+v);
    }
  };
  $("simWeek").onclick = simWeek;
  const codes = Object.keys(G.teams).sort((a, b) => T[a].name.localeCompare(T[b].name));
  for (const sel of [$("away"), $("home")]) sel.innerHTML = codes.map((c) => `<option value="${c}">${T[c].name}</option>`).join("");
  $("away").value = "BUF"; $("home").value = "KC";
  $("count").innerHTML = Array.from({ length: 10 }, (_, i) => `<button data-n="${i + 1}" class="${i === 0 ? "on" : ""}">${i + 1}</button>`).join("");
  for (const b of $("count").querySelectorAll("button")) b.onclick = () => {
    $("count").querySelectorAll("button").forEach((x) => x.classList.toggle("on", x === b));
    count = +b.dataset.n;
    pairs = [];
    $("pick").hidden = count > 1; $("reshuffle").hidden = count === 1;
    buildSlate();
  };
  $("reshuffle").onclick = () => buildSlate();
  $("start").onclick = start;
  $("pause").onclick = () => { paused = !paused; $("pause").textContent = paused ? "Resume" : "Pause"; if (!paused) schedule(); };
  $("skip").onclick = skip;
  for (const b of document.querySelectorAll(".speed button")) b.onclick = () => {
    document.querySelectorAll(".speed button").forEach((x) => x.classList.toggle("on", x === b));
    speed = +b.dataset.ms;
    if (running && !paused) schedule();
  };
  for (const sel of [$("away"), $("home")]) sel.onchange = () => { if (!running) buildSlate(); };
  $("pause").addEventListener("click", () => { if (week) week.auto = !paused; });
  let rt; window.addEventListener("resize", () => { clearTimeout(rt); rt = setTimeout(layout, 120); });
  buildSlate();
}

init();
