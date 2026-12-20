import { useEffect, useMemo, useState } from "react";
import type { Ctx } from "../CfbApp";
import { bracketOdds, matchup, realWinners, shapeFor, sides, type GameId, type Picks } from "../playoff";
import type { LiveGame, LiveTeam, StakeSplit, Universe } from "../types";
import { Form, PointsDist, ScheduleView, StatDuel, rankMap, type DuelRow, type Filter, type SchedGame, type SideInfo, type Stake } from "../../schedule/Schedule";
import { TeamModal } from "./SheetsTab";

const f1 = (x: number) => x.toFixed(1);
const p0 = (x: number) => `${Math.round(100 * x)}%`;
const signed = (x: number, d = 1) => (x >= 0 ? "+" : "−") + Math.abs(x).toFixed(d);
const isCfp = (g: LiveGame) => /College Football Playoff|National Championship/i.test(g.note ?? "");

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

  /** Playoff games: which bracket game each one is, plus title odds with and without the result. */
  const playoff = useMemo(() => {
    const out = new Map<string, Record<string, Stake[]>>();
    const field = live.selected && u.actual ? u.actual.field : null;
    if (!field) return out;
    const sh = shapeFor(u.fmt);
    const results = realWinners(sh, field, u.sites);
    const nextOf = (g: GameId) => sh.ids.find((x) => sh.feed[x]?.includes(g));
    const name = (id: string | null) => (id ? byId.get(id)?.name ?? "TBD" : "TBD");
    for (const lg of live.games.filter(isCfp)) {
      const before: Picks = { ...results };
      // the bracket game these two teams meet in (drop its own result to see what was at stake)
      const gid = sh.ids.find((x) => {
        const pre = { ...before }; delete pre[x];
        const s = sides(sh, field, x, pre);
        return (s.a === lg.h && s.b === lg.a) || (s.a === lg.a && s.b === lg.h);
      });
      if (!gid) continue;
      delete before[gid];
      for (const later of sh.ids) if ((sh.round[later] ?? 0) > (sh.round[gid] ?? 0)) delete before[later];
      const base = bracketOdds(sh, field, u.byId, u.sd, u.hca, before, 4000);
      const per: Record<string, Stake[]> = {};
      for (const t of [lg.h, lg.a]) {
        const withWin = bracketOdds(sh, field, u.byId, u.sd, u.hca, { ...before, [gid]: t }, 4000);
        const nx = nextOf(gid);
        const s = nx ? sides(sh, field, nx, { ...before, [gid]: t }) : null;
        const opp = s ? (s.a === t ? s.b : s.a) : null;
        const R = sh.rounds.length, r = sh.round[gid] ?? 1;
        per[t] = [
          { label: "Next", kind: "text", now: null, w: null, l: null,
            wText: nx ? `${sh.rounds[r]?.name ?? "next round"} vs ${opp ? name(opp) : `the winner of the other side`}` : "National champions",
            lText: "season over" },
          { label: "National title", kind: "pct", now: base.get(t)?.title ?? null, w: withWin.get(t)?.title ?? null, l: 0 },
          ...(r < R - 1 ? [{ label: "Reach the final", kind: "pct" as const, now: base.get(t)?.final ?? null, w: withWin.get(t)?.final ?? null, l: 0 }] : []),
        ];
      }
      out.set(lg.id, per);
    }
    return out;
  }, [live, u, byId]);

  function side(id: string, name: string): SideInfo {
    const t = byId.get(id);
    if (!t) return { id, name, espn: id, conf: "FCS", rank: null, rankLabel: "", rec: "" };
    return { id, name: t.name, espn: t.id, logo: t.logo, conf: t.conf, rank: t.cfp ?? null, rankLabel: "CFP ranking", rec: `${t.ow}-${t.ol}`, color: t.color, alt: t.alt };
  }

  function stakesFor(t: LiveTeam | undefined, g: LiveGame, s: StakeSplit | undefined, won: boolean | null): Stake[] {
    if (!t) return [];
    const pl = playoff.get(g.id)?.[t.id];
    if (pl) return pl;
    if (g.post) {
      // bowl games: the record each result leaves (before the game if it's already final)
      const w = t.ow - (won === true ? 1 : 0), l = t.ol - (won === false ? 1 : 0);
      return [{ label: "Finish", kind: "text", now: null, w: null, l: null, wText: `${w + 1}-${l}`, lText: `${w}-${l + 1}` }];
    }
    if (!s) return [];
    const v = (k: "field" | "bye" | "seed" | "champ") => [s.w ? s.w[k] ?? null : null, s.l ? s.l[k] ?? null : null] as const;
    const out: Stake[] = [];
    const [fw, fl] = v("field");
    if (Math.max(t.proj.field, fw ?? 0, fl ?? 0) >= 0.01) {
      out.push({ label: "CFP bid", kind: "pct", now: t.proj.field, w: fw, l: fl });
      const [bw, bl] = v("bye");
      out.push({ label: "First-round bye", kind: "pct", now: t.proj.bye, w: bw, l: bl });
      const [sw, sl] = v("seed");
      const seeds = t.proj.seeds, inF = seeds.reduce((a, b) => a + b, 0);
      if (sw != null || sl != null) out.push({ label: "Avg seed", kind: "seed", now: inF ? seeds.reduce((a, p, i) => a + p * (i + 1), 0) / inF : null, w: sw, l: sl });
    }
    const [cw, cl] = v("champ");
    if (g.c || (cw ?? 0) > 0.01) out.push({ label: "Conference title", kind: "pct", now: t.proj.title ?? null, w: cw, l: cl });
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
      total = (H.adjo + A.adjd - avgO) + (A.adjo + H.adjd - avgO);
    }
    const hw = g.done && g.hs != null && g.as != null ? g.hs > g.as : null;
    const tags: string[] = [];
    if (isCfp(g)) tags.push("CFP");
    else if (g.post) tags.push("Bowl");
    if (H?.cfp && A?.cfp) tags.push("Ranked clash");
    return {
      id: g.id, date: g.d, home: side(g.h, g.hn), away: side(g.a, g.an), neutral: g.n,
      site: null, note: g.note, confGame: g.c, done: g.done, hs: g.hs, as: g.as, pHome, spread, total,
      stakes: { h: stakesFor(H, g, st?.h, hw), a: stakesFor(A, g, st?.a, hw == null ? null : !hw) }, tags,
      lines: live.box?.games[g.id]?.lines, periods: 4,
    };
  }

  const games = useMemo(() => live.games.map(toGame).filter((g): g is SchedGame => g != null), [live, playoff]); // eslint-disable-line react-hooks/exhaustive-deps

  const confs = useMemo(() => [...new Set(live.teams.map((t) => t.conf))].sort(), [live]);
  const filters: Filter[] = [
    { id: "all", label: "FBS vs FBS games", test: (g) => g.home.conf !== "FCS" && g.away.conf !== "FCS" },
    { id: "every", label: "Every game (incl. FCS)", test: () => true },
    { id: "cfp", label: "College Football Playoff", test: (g) => g.tags.includes("CFP") },
    { id: "post", label: "All postseason", test: (g) => g.tags.includes("CFP") || g.tags.includes("Bowl") },
    { id: "ranked", label: "CFP-ranked teams", test: (g) => g.home.rank != null || g.away.rank != null },
    ...confs.map((c) => ({ id: `c:${c}`, label: c, test: (g: SchedGame) => g.home.conf === c || g.away.conf === c })),
  ];

  return (
    <div>
      <ScheduleView
        games={games} filters={filters} detail={(g) => <Detail g={g} live={live} u={u} byId={byId} />} onTeam={(id) => byId.has(id) && setOpen(id)}
        intro={<>Every game by day. Each team's line shows what the result does to its season: in the playoff, its title odds; in a bowl, the final record;
          before Selection Day, its CFP odds in the {live.sims ? live.sims.toLocaleString() : ""} season simulations where it wins (W) and where it loses (L).
          Click a game for the full preview, or the recap once it's final.</>}
      />
      {open && <TeamModal u={u} id={open} ctx={ctx} season="live" onClose={() => setOpen(null)} onTeam={setOpen} />}
    </div>
  );
}

type Arr = (number | null)[];
const mmss = (x: number) => `${Math.floor(x / 60)}:${String(Math.round(x % 60)).padStart(2, "0")}`;

function Detail({ g, live, u, byId }: { g: SchedGame; live: Ctx["live"]; u: Universe; byId: Map<string, LiveTeam> }) {
  const [scope, setScope] = useState<"all" | "conf">("all");
  const H = byId.get(g.home.id), A = byId.get(g.away.id);
  const box = live.box?.games[g.id];
  const lastFive = (id: string) => u.log(id).filter((x) => x.done && x.date < g.date).slice(-5)
    .map((x) => ({ win: x.win, label: `${x.date.slice(5, 10).replace("-", "/")} ${x.loc === "A" ? "at" : "vs"} ${x.oppName} ${x.pf}-${x.pa}` }));

  const notes: string[] = [];
  if (H && A) {
    if (g.done && g.pHome != null && g.hs != null && g.as != null) {
      const hw = g.hs > g.as, p = hw ? g.pHome : 1 - g.pHome;
      notes.push(`${hw ? H.name : A.name} won by ${Math.abs(g.hs - g.as)}. The power ratings gave them a ${Math.round(100 * p)}% chance${p < 0.35 ? ": an upset" : p > 0.8 ? ": the expected result" : ""}.`);
    } else if (g.pHome != null && g.spread != null) {
      const fav = g.spread >= 0 ? H : A;
      notes.push(`${fav.name} is favored by ${Math.abs(g.spread).toFixed(1)} (${p0(Math.max(g.pHome, 1 - g.pHome))} to win).`);
    }
    for (const t of [A, H]) if (t.cfp) notes.push(`${t.name} sits No. ${t.cfp} in the CFP rankings${t.actual ? ` and is the No. ${t.actual.seed} seed` : ""}.`);
    if (g.confGame) notes.push("Conference game: it counts in the conference standings.");
  }

  const pool = (t: LiveTeam) => (scope === "all" ? live.teams : live.teams.filter((x) => x.conf === t.conf));
  const stat = (label: string, get: (t: LiveTeam) => number | null, fmt: (x: number) => string, low = false): DuelRow => {
    if (!A || !H) return { label, a: null, b: null, fmt };
    return { label, a: get(A), b: get(H), fmt, low, aRank: rankMap(pool(A), get, low).get(A.id) ?? null, bRank: rankMap(pool(H), get, low).get(H.id) ?? null };
  };
  const head = (label: string): DuelRow => ({ label, a: null, b: null, fmt: String, head: true });
  const preview: DuelRow[] = [
    head("Ratings"),
    stat("Power rating", (t) => t.power, (x) => signed(x)),
    stat("Adj. offense (pts)", (t) => t.adjo, f1),
    stat("Adj. defense (pts)", (t) => t.adjd, f1, true),
    head("Offense"),
    stat("Yards per play", (t) => t.ypp, (x) => x.toFixed(2)),
    stat("Pass yards / att", (t) => t.ypa, f1),
    stat("Rush yards / carry", (t) => t.ypr, f1),
    stat("Third-down rate", (t) => t.third, p0),
    { ...stat("Pass rate", (t) => t.pass_rate, p0), neutral: true },
    head("Defense"),
    stat("Opp. yards per play", (t) => t.d_ypp, (x) => x.toFixed(2), true),
    stat("Opp. pass yards / att", (t) => t.d_ypa, f1, true),
    stat("Opp. rush yards / carry", (t) => t.d_ypr, f1, true),
    stat("Opp. third-down rate", (t) => t.d_third, p0, true),
    head("Ball security & résumé"),
    stat("Turnover margin / game", (t) => t.tomargin, (x) => signed(x, 2)),
    stat("Penalties / game", (t) => t.pen, f1, true),
    { ...stat("Wins vs top 25", (t) => t.t25w, String), aText: A ? `${A.t25w}-${A.t25l}` : undefined, bText: H ? `${H.t25w}-${H.t25l}` : undefined },
    stat("Strength of record", (t) => t.sor_rank, (x) => `#${x}`, true),
    stat("Schedule strength", (t) => t.sos_rank, (x) => `#${x}`, true),
  ];

  let boxRows: DuelRow[] | null = null;
  if (g.done && box && live.box) {
    const c = live.box.cols;
    const at = (arr: Arr, k: string) => arr[c.indexOf(k)] ?? null;
    const bs = (me: Arr, pts: number | null) => {
      const n = (k: string) => at(me, k) ?? 0;
      const plays = n("patt") + n("ratt");
      return {
        yds: n("yds"), pass: n("pass"), rush: n("rush"), fd: n("fd"), plays,
        ypp: plays ? n("yds") / plays : null, ypa: n("patt") ? n("pass") / n("patt") : null, ypc: n("ratt") ? n("rush") / n("ratt") : null,
        c3: n("c3"), a3: n("a3"), third: n("a3") ? n("c3") / n("a3") : null, to: n("to"), pen: n("pen"), peny: n("peny"), top: at(me, "top"),
        ptsPerPlay: pts != null && plays ? pts / plays : null, passShare: plays ? n("patt") / plays : null,
      };
    };
    const ba = bs(box.a, g.as), bh = bs(box.h, g.hs);
    const row = (label: string, k: keyof typeof ba, fmt: (x: number) => string, low = false): DuelRow => ({ label, a: ba[k], b: bh[k], fmt, low });
    boxRows = [
      head("Yardage"),
      row("Total yards", "yds", String), row("Passing yards", "pass", String), row("Rushing yards", "rush", String),
      { ...row("Plays", "plays", String), neutral: true },
      head("Efficiency"),
      row("Yards per play", "ypp", (x) => x.toFixed(2)), row("Yards per pass att", "ypa", f1), row("Yards per carry", "ypc", f1),
      row("Points per play", "ptsPerPlay", (x) => x.toFixed(2)), row("First downs", "fd", String),
      { label: "Third downs", a: ba.third, b: bh.third, fmt: p0, aText: `${ba.c3}-${ba.a3}${ba.third == null ? "" : ` (${p0(ba.third)})`}`, bText: `${bh.c3}-${bh.a3}${bh.third == null ? "" : ` (${p0(bh.third)})`}` },
      { ...row("Pass play share", "passShare", p0), neutral: true },
      head("Ball security & clock"),
      row("Turnovers", "to", String, true),
      { label: "Penalties", a: ba.peny, b: bh.peny, fmt: String, low: true, aText: `${ba.pen}-${ba.peny}`, bText: `${bh.pen}-${bh.peny}` },
      { ...row("Possession", "top", mmss), neutral: true },
    ];
  }

  return (
    <div className="gm-grid mt">
      <div className="panel">
        <h3>{boxRows ? "Team stats" : "Matchup"}</h3>
        {boxRows ? <StatDuel rows={boxRows} />
          : A && H ? (
            <>
              <div className="rank-toggle small">
                <span className="muted">Ranks:</span>
                <button className={`chip ${scope === "all" ? "on" : ""}`} onClick={() => setScope("all")}>All {live.teams.length} FBS teams</button>
                <button className={`chip ${scope === "conf" ? "on" : ""}`} onClick={() => setScope("conf")}>Within own conference</button>
              </div>
              <StatDuel rows={preview} rankOf={scope === "all" ? [`of ${live.teams.length}`, `of ${live.teams.length}`] : [`in the ${A.conf}`, `in the ${H.conf}`]} />
            </>
          ) : <p className="muted small">One of these teams is outside FBS, so there's no rating for it.</p>}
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
                    <td className="num small">vs top 25 {t.t25w}-{t.t25l} · {t.cw}-{t.cl} conf</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
          <p className="muted small mt">Win odds and the projected score come from the power ratings{g.neutral ? "" : `, with ${live.hca.toFixed(1)} points for home field`}.
            {g.done ? " For finished games they use tonight's ratings, which already include this result." : ""}
            {g.tags.includes("CFP") ? " Playoff odds play out the rest of the real bracket 4,000 times." : ""}</p>
        </div>
        {g.total != null && g.spread != null && (
          <div className="panel">
            <h3>Projected points</h3>
            <PointsDist away={g.away} home={g.home} aMean={(g.total - g.spread) / 2} hMean={(g.total + g.spread) / 2} sd={live.sd / Math.SQRT2}
              aActual={g.done ? g.as : null} hActual={g.done ? g.hs : null} />
          </div>
        )}
      </div>
    </div>
  );
}
