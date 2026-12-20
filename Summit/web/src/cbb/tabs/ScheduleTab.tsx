import { useEffect, useMemo, useState } from "react";
import type { Universe } from "../types";
import type { Ctx } from "../CbbApp";
import { matchup } from "../bracket";
import { quadOf } from "../data";
import type { LiveGame, LiveTeam, StakeSplit } from "../types";
import { Form, PointsDist, ScheduleView, StatDuel, rankMap, sideColors, ordinalN, type DuelRow, type Filter, type SchedGame, type SideInfo, type Stake } from "../../schedule/Schedule";
import { TeamModal } from "./SheetsTab";

const p1 = (x: number) => `${(100 * x).toFixed(1)}%`;
const f1 = (x: number) => x.toFixed(1);
const loc = (neutral: boolean, home: boolean): "H" | "A" | "N" => (neutral ? "N" : home ? "H" : "A");

export function ScheduleTab({ ctx }: { ctx: Ctx }) {
  const { live } = ctx;
  const u = ctx.universe("live")!;
  const [open, setOpen] = useState<string | null>(null);
  useEffect(() => {
    const on = () => { if (new URLSearchParams(window.location.hash.split("?")[1] ?? "").get("g")) setOpen(null); };
    window.addEventListener("hashchange", on);
    return () => window.removeEventListener("hashchange", on);
  }, []);
  const byId = useMemo(() => new Map(live.teams.map((t) => [t.id, t])), [live]);
  const avgO = useMemo(() => live.teams.reduce((a, t) => a + t.adjo, 0) / live.teams.length, [live]);

  const games = useMemo(() => live.games.map((g) => toGame(g)).filter((g): g is SchedGame => g != null), [live]); // eslint-disable-line react-hooks/exhaustive-deps

  function side(id: string, name: string): SideInfo {
    const t = byId.get(id);
    if (!t) return { id, name, espn: id, conf: "Non-D-I", rank: null, rankLabel: "", rec: "" };
    return { id, name: t.name, espn: t.id, logo: t.logo, conf: t.conf, rank: t.net, rankLabel: "NET ranking", rec: `${t.w}-${t.l}`, color: t.color, alt: t.alt };
  }

  function stakesFor(t: LiveTeam | undefined, s: StakeSplit | undefined, conf: boolean): Stake[] {
    if (!t || !s) return [];
    const v = (k: "bid" | "first" | "seed" | "champ") => [s.w ? s.w[k] ?? null : null, s.l ? s.l[k] ?? null : null] as const;
    const out: Stake[] = [];
    const [bw, bl] = v("bid");
    const inPlay = Math.max(t.proj.bid, bw ?? 0, bl ?? 0) >= 0.01;
    if (inPlay) {
      out.push({ label: "NCAA bid", kind: "pct", now: t.proj.bid, w: bw, l: bl });
      const [sw, sl] = v("seed");
      if (t.proj.avgSeed != null && (sw != null || sl != null)) out.push({ label: "Avg seed", kind: "seed", now: t.proj.avgSeed, w: sw, l: sl });
    }
    if (conf) {
      const [fw, fl] = v("first");
      out.push({ label: "Reg-season title", kind: "pct", now: t.co.first, w: fw, l: fl });
    }
    const [cw, cl] = v("champ");
    if (cw != null || cl != null) out.push({ label: "Conf tourney title", kind: "pct", now: t.co.reach.at(-1) ?? null, w: cw, l: cl });
    return out;
  }

  function toGame(g: LiveGame): SchedGame | null {
    const H = byId.get(g.h), A = byId.get(g.a);
    if (!H && !A) return null;
    const st = live.stakes?.[g.id];
    let pHome: number | null = null, spread: number | null = null, total: number | null = null;
    if (H && A) {
      const m = matchup(H, A, live.sd, g.n ? 0 : live.hca);
      pHome = m.p; spread = m.margin;
      const poss = (H.adjt + A.adjt) / 2;
      total = ((H.adjo + A.adjd - avgO) + (A.adjo + H.adjd - avgO)) * poss / 100;
    }
    const tags: string[] = [];
    if (H && A && H.net <= 25 && A.net <= 25) tags.push("Top 25");
    else if (H && A && ((quadOf(A.net, loc(g.n, true)) === 1 && H.proj.bid > 0.2) || (quadOf(H.net, loc(g.n, false)) === 1 && A.proj.bid > 0.2))) tags.push("Q1");
    if ([H, A].some((t) => t && t.proj.bid > 0.15 && t.proj.bid < 0.85)) tags.push("Bubble");
    return {
      id: g.id, date: g.d, home: side(g.h, g.hn), away: side(g.a, g.an), neutral: g.n,
      site: g.city ? `${g.city}${g.st ? `, ${g.st}` : ""}` : null, note: g.note, confGame: g.c,
      done: g.done, hs: g.hs, as: g.as, pHome, spread, total,
      stakes: { h: stakesFor(H, st?.h, g.c), a: stakesFor(A, st?.a, g.c) }, tags,
      lines: live.box?.games[g.id]?.lines, periods: 2,
    };
  }

  const confs = useMemo(() => [...new Set(live.teams.map((t) => t.conf))].sort(), [live]);
  const filters: Filter[] = [
    { id: "all", label: "D-I vs D-I games", test: (g) => g.home.conf !== "Non-D-I" && g.away.conf !== "Non-D-I" },
    { id: "every", label: "Every game (incl. non-D-I)", test: () => true },
    { id: "top25", label: "Top-25 teams (NET)", test: (g) => (g.home.rank ?? 999) <= 25 || (g.away.rank ?? 999) <= 25 },
    { id: "bubble", label: "Bubble teams", test: (g) => g.tags.includes("Bubble") },
    { id: "conf", label: "Conference games", test: (g) => g.confGame },
    ...confs.map((c) => ({ id: `c:${c}`, label: c, test: (g: SchedGame) => g.home.conf === c || g.away.conf === c })),
  ];

  const detail = (g: SchedGame) => <Detail g={g} live={live} u={u} byId={byId} />;

  return (
    <div>
      <ScheduleView
        games={games} filters={filters} detail={detail} onTeam={(id) => byId.has(id) && setOpen(id)}
        intro={<>Every D-I game by day. Each team's line shows the projection that moves most on this result, from {live.sims.toLocaleString()} season simulations:
          its odds in the sims where it wins (W) and where it loses (L). Click a game for the full preview, or the recap once it's final.</>}
      />
      {open && <TeamModal u={u} id={open} ctx={ctx} onClose={() => setOpen(null)} onTeam={setOpen} />}
    </div>
  );
}

type Arr = (number | null)[];

/** Team box score numbers, raw and calculated. */
function boxStats(c: string[], me: Arr, opp: Arr, pts: number | null) {
  const at = (arr: Arr, k: string) => arr[c.indexOf(k)] ?? null;
  const n = (k: string) => at(me, k) ?? 0, o = (k: string) => at(opp, k) ?? 0;
  const poss = (x: (k: string) => number) => x("fga") - x("orb") + x("tov") + 0.475 * x("fta");
  const P = (poss(n) + poss(o)) / 2;
  const div = (a: number, b: number) => (b > 0 ? a / b : null);
  return {
    fgm: n("fgm"), fga: n("fga"), f3m: n("fg3m"), f3a: n("fg3a"), ftm: n("ftm"), fta: n("fta"),
    fg: div(n("fgm"), n("fga")), f3: div(n("fg3m"), n("fg3a")), ft: div(n("ftm"), n("fta")),
    efg: div(n("fgm") + 0.5 * n("fg3m"), n("fga")),
    ts: pts == null ? null : div(pts, 2 * (n("fga") + 0.44 * n("fta"))),
    poss: P, ortg: pts == null ? null : div(100 * pts, P),
    orbPct: div(n("orb"), n("orb") + o("drb")), drbPct: div(n("drb"), n("drb") + o("orb")),
    tovPct: div(n("tov"), P), ftr: div(n("fta"), n("fga")), astRate: div(n("ast"), n("fgm")),
    par3: div(n("fg3a"), n("fga")),
    reb: n("orb") + n("drb"), orb: n("orb"), ast: n("ast"), tov: n("tov"), stl: n("stl"), blk: n("blk"), pf: n("pf"),
  };
}

const pc = (x: number) => `${(100 * x).toFixed(1)}%`;
const made = (m: number, a: number, p: number | null) => `${m}-${a}${p == null ? "" : ` (${(100 * p).toFixed(0)}%)`}`;

function Detail({ g, live, u, byId }: { g: SchedGame; live: Ctx["live"]; u: Universe; byId: Map<string, LiveTeam> }) {
  const [scope, setScope] = useState<"all" | "conf">("all");
  const H = byId.get(g.home.id), A = byId.get(g.away.id);
  const box = live.box?.games[g.id];
  const log = (id: string) => u.log(id).filter((x) => x.done && x.date < g.date);
  const lastFive = (id: string) => log(id).slice(-5)
    .map((x) => ({ win: x.win, label: `${x.date.slice(5, 10).replace("-", "/")} ${x.loc === "A" ? "at" : "vs"} ${x.oppName} ${x.pf}-${x.pa}` }));


  const notes: string[] = [];
  if (H && A) {
    for (const [me, opp, home] of [[A, H, false], [H, A, true]] as const) {
      const q = quadOf(opp.net, loc(g.neutral, home));
      const res = g.done && g.hs != null && g.as != null ? ((g.hs > g.as) === home ? "win" : "loss") : null;
      notes.push(res
        ? `${me.name}: a Quad ${q} ${res}${q >= 3 && res === "loss" ? ", a bad loss on the team sheet" : q === 1 && res === "win" ? ", the kind the committee rewards" : ""}.`
        : `${me.name}: a Quad ${q} game (${opp.name} is No. ${opp.net} in the NET).${q === 1 ? " A win here is résumé gold." : q >= 3 ? " A loss would count as a bad loss." : ""}`);
    }
    if (g.done && g.pHome != null && g.hs != null && g.as != null) {
      const hw = g.hs > g.as;
      const p = hw ? g.pHome : 1 - g.pHome;
      notes.push(`The ratings gave ${hw ? H.name : A.name} a ${Math.round(100 * p)}% chance${p < 0.35 ? ": an upset" : p > 0.8 ? ": the expected result" : ""}.`);
    }
  }

  // preview stats with ranks (all D-I, or within each team's own conference)
  const pool = (t: LiveTeam) => (scope === "all" ? live.teams : live.teams.filter((x) => x.conf === t.conf));
  const stat = (label: string, get: (t: LiveTeam) => number | null, fmt: (x: number) => string, low = false): DuelRow => {
    if (!A || !H) return { label, a: null, b: null, fmt };
    const ra = rankMap(pool(A), get, low), rh = rankMap(pool(H), get, low);
    return { label, a: get(A), b: get(H), fmt, low, aRank: ra.get(A.id) ?? null, bRank: rh.get(H.id) ?? null };
  };
  const sgn1 = (x: number) => (x >= 0 ? "+" : "") + f1(x);
  const preview: DuelRow[] = [
    { label: "Ratings", a: null, b: null, fmt: String, head: true },
    stat("NET", (t) => t.net, String, true),
    stat("Adj. efficiency margin", (t) => t.adjem, sgn1),
    stat("Adj. offense", (t) => t.adjo, f1),
    stat("Adj. defense", (t) => t.adjd, f1, true),
    { ...stat("Tempo", (t) => t.adjt, f1), neutral: true },
    { label: "Offense", a: null, b: null, fmt: String, head: true },
    stat("eFG%", (t) => t.efg, p1),
    stat("Turnover rate", (t) => t.tovr, p1, true),
    stat("Off. rebound rate", (t) => t.orbr, p1),
    stat("FT rate", (t) => t.ftr, p1),
    { ...stat("3-point attempt rate", (t) => t.par3, p1), neutral: true },
    { label: "Defense", a: null, b: null, fmt: String, head: true },
    stat("Opp. eFG%", (t) => t.d_efg, p1, true),
    stat("Forced turnover rate", (t) => t.d_tovr, p1),
    stat("Opp. off. rebound rate", (t) => t.d_orbr, p1, true),
    stat("Opp. FT rate", (t) => t.d_ftr, p1, true),
    { label: "Résumé", a: null, b: null, fmt: String, head: true },
    { ...stat("Q1 wins", (t) => t.q1w, String), aText: A ? `${A.q1w}-${A.q1l}` : undefined, bText: H ? `${H.q1w}-${H.q1l}` : undefined },
    stat("Wins above bubble", (t) => t.wab, (x) => (x >= 0 ? "+" : "") + x.toFixed(2)),
    stat("Strength of record", (t) => t.sor_rank, (x) => `#${x}`, true),
    stat("Schedule strength", (t) => t.sos_rank, (x) => `#${x}`, true),
  ];

  let boxRows: DuelRow[] | null = null;
  if (g.done && box && live.box) {
    const ba = boxStats(live.box.cols, box.a, box.h, g.as), bh = boxStats(live.box.cols, box.h, box.a, g.hs);
    const row = (label: string, k: keyof typeof ba, fmt: (x: number) => string, low = false): DuelRow =>
      ({ label, a: ba[k] as number | null, b: bh[k] as number | null, fmt, low });
    boxRows = [
      { label: "Shooting", a: null, b: null, fmt: String, head: true },
      { label: "Field goals", a: ba.fg, b: bh.fg, fmt: pc, aText: made(ba.fgm, ba.fga, ba.fg), bText: made(bh.fgm, bh.fga, bh.fg) },
      { label: "3-pointers", a: ba.f3, b: bh.f3, fmt: pc, aText: made(ba.f3m, ba.f3a, ba.f3), bText: made(bh.f3m, bh.f3a, bh.f3) },
      { label: "Free throws", a: ba.ft, b: bh.ft, fmt: pc, aText: made(ba.ftm, ba.fta, ba.ft), bText: made(bh.ftm, bh.fta, bh.ft) },
      row("Effective FG%", "efg", pc),
      row("True shooting %", "ts", pc),
      { ...row("3-point attempt rate", "par3", pc), neutral: true },
      { label: "Four factors", a: null, b: null, fmt: String, head: true },
      { label: "Possessions", a: ba.poss, b: bh.poss, fmt: (x) => x.toFixed(0), neutral: true },
      row("Points per 100 possessions", "ortg", f1),
      row("Turnover rate", "tovPct", pc, true),
      row("Off. rebound %", "orbPct", pc),
      row("Def. rebound %", "drbPct", pc),
      row("FT rate (FTA/FGA)", "ftr", pc),
      { label: "Counting stats", a: null, b: null, fmt: String, head: true },
      row("Rebounds", "reb", String), row("Offensive rebounds", "orb", String), row("Assists", "ast", String),
      row("Assisted FG %", "astRate", pc), row("Turnovers", "tov", String, true), row("Steals", "stl", String),
      row("Blocks", "blk", String), row("Fouls", "pf", String, true),
    ];
  }

  const confName = (t: LiveTeam | undefined) => (t ? `in the ${t.conf}` : "");
  return (
    <div className="gm-grid mt">
      <div className="panel">
        <h3>{boxRows ? "Box score" : "Matchup"}</h3>
        {boxRows ? <StatDuel rows={boxRows} />
          : A && H ? (
            <>
              <div className="rank-toggle small">
                <span className="muted">Ranks:</span>
                <button className={`chip ${scope === "all" ? "on" : ""}`} onClick={() => setScope("all")}>All {live.teams.length} D-I teams</button>
                <button className={`chip ${scope === "conf" ? "on" : ""}`} onClick={() => setScope("conf")}>Within own conference</button>
              </div>
              <StatDuel rows={preview}
                rankOf={scope === "all" ? [`of ${live.teams.length}`, `of ${live.teams.length}`] : [confName(A), confName(H)]} />
            </>
          ) : <p className="muted small">One of these teams is outside Division I, so there's no rating for it.</p>}
      </div>
      <div className="gm-col">
        <div className="panel">
          <h3>{g.done ? "Recap" : "Preview"}</h3>
          <ul className="gm-notes">{notes.map((n) => <li key={n}>{n}</li>)}</ul>
          {(A || H) && (
            <table className="stake-table mt">
              <tbody>
                {[A, H].map((t) => t && (
                  <tr key={t.id}>
                    <td className="left"><b>{t.name}</b></td>
                    <td className="left">Last 5 <Form games={lastFive(t.id)} /></td>
                    <td className="num small">Q1 {t.q1w}-{t.q1l} · {t.cw}-{t.cl} conf</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
          <p className="muted small mt">Win odds and the projected score come from each team's adjusted efficiency and tempo{g.neutral ? "" : `, with ${live.hca.toFixed(1)} points for home court`}.
            {g.done ? " For finished games they use tonight's ratings, which already include this result." : ""}</p>
        </div>
        {g.total != null && g.spread != null && (
          <div className="panel">
            <h3>Projected points</h3>
            <PointsDist away={g.away} home={g.home} aMean={(g.total - g.spread) / 2} hMean={(g.total + g.spread) / 2} sd={live.sd / Math.SQRT2}
              aActual={g.done ? g.as : null} hActual={g.done ? g.hs : null} />
          </div>
        )}
        {g.done && box && live.box ? <ScoringMix g={g} cols={live.box.cols} h={box.h} a={box.a} />
          : A && H ? <FactorEdges g={g} A={A} H={H} teams={live.teams} /> : null}
      </div>
    </div>
  );
}

/** Recap: where each team's points came from (2s, 3s, free throws). */
function ScoringMix({ g, cols, h, a }: { g: SchedGame; cols: string[]; h: Arr; a: Arr }) {
  const [ca, ch] = sideColors(g.away, g.home);
  const parts = (r: Arr) => {
    const n = (k: string) => r[cols.indexOf(k)] ?? 0;
    return [["2-pointers", 2 * (n("fgm") - n("fg3m"))], ["3-pointers", 3 * n("fg3m")], ["Free throws", n("ftm")]] as const;
  };
  const rows = [[g.away, parts(a), ca], [g.home, parts(h), ch]] as const;
  const max = Math.max(...rows.map(([, ps]) => ps.reduce((s, [, v]) => s + v, 0)), 1);
  const op = [1, 0.62, 0.32];
  return (
    <div className="panel">
      <h3>Where the points came from</h3>
      {rows.map(([t, ps, c]) => {
        const tot = ps.reduce((s, [, v]) => s + v, 0);
        return (
          <div key={t.id} className="mix-row">
            <div className="mix-name small"><b>{t.name}</b> <span className="muted">{tot}</span></div>
            <div className="mix-bar">
              {ps.map(([k, v], i) => v > 0 && (
                <div key={k} className="mix-seg" title={`${k}: ${v} pts`} style={{ width: `${(100 * v) / max}%`, background: c, opacity: op[i] }}>
                  {v >= 6 && <span>{v}</span>}
                </div>
              ))}
            </div>
          </div>
        );
      })}
      <div className="mix-key small muted">{["2-pointers", "3-pointers", "Free throws"].map((k, i) => <span key={k}><i style={{ opacity: op[i] }} />{k}</span>)}</div>
    </div>
  );
}

/** Preview: each offense against the other defense on the four factors (national ranks). */
function FactorEdges({ g, A, H, teams }: { g: SchedGame; A: LiveTeam; H: LiveTeam; teams: LiveTeam[] }) {
  const [ca, ch] = sideColors(g.away, g.home);
  const F: [string, (t: LiveTeam) => number | null, boolean, (t: LiveTeam) => number | null, boolean][] = [
    ["Shooting", (t) => t.efg, false, (t) => t.d_efg, true],
    ["Turnovers", (t) => t.tovr, true, (t) => t.d_tovr, false],
    ["Off. rebounding", (t) => t.orbr, false, (t) => t.d_orbr, true],
    ["Getting to the line", (t) => t.ftr, false, (t) => t.d_ftr, true],
  ];
  const cell = (off: LiveTeam, def: LiveTeam, oc: string, dc: string, f: (typeof F)[number]) => {
    const ro = rankMap(teams, f[1], f[2]).get(off.id) ?? 0, rd = rankMap(teams, f[3], f[4]).get(def.id) ?? 0;
    const offEdge = ro < rd;
    return (
      <td className="edge-cell">
        <span style={{ color: offEdge ? oc : undefined, fontWeight: offEdge ? 700 : 400 }}>{ordinalN(ro)}</span>
        <span className="muted"> vs </span>
        <span style={{ color: !offEdge ? dc : undefined, fontWeight: !offEdge ? 700 : 400 }}>{ordinalN(rd)}</span>
      </td>
    );
  };
  return (
    <div className="panel">
      <h3>Four factors matchup</h3>
      <table className="stake-table edges">
        <thead><tr><th className="left" /><th>{A.name} O vs {H.name} D</th><th>{H.name} O vs {A.name} D</th></tr></thead>
        <tbody>
          {F.map((f) => <tr key={f[0]}><td className="left">{f[0]}</td>{cell(A, H, ca, ch, f)}{cell(H, A, ch, ca, f)}</tr>)}
        </tbody>
      </table>
      <p className="muted small">National ranks of {teams.length}. The better rank in each pairing is in that team's color.</p>
    </div>
  );
}
