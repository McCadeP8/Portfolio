import { useEffect, useMemo, useState } from "react";
import type { Ctx } from "../CbbApp";
import { matchup } from "../bracket";
import type { ConfFormat, LiveTeam, Universe } from "../types";
import { DistChart, Logo, RankChip, TeamTag, pct, rec } from "../ui";
import { TeamModal } from "./SheetsTab";

/** "Round 1", ..., "Quarterfinals", "Semifinals", "Final". */
export function confRoundNames(n: number): string[] {
  const tail = ["Final", "Semifinals", "Quarterfinals"];
  return Array.from({ length: n }, (_, i) => {
    const fromEnd = n - 1 - i;
    return fromEnd < tail.length ? tail[fromEnd]! : `Round ${i + 1}`;
  });
}

type Dist = Map<string, number>;

/**
 * Who reaches each bracket slot, given a seeding: exact propagation through the fixed bracket with
 * neutral-floor odds (higher seed at home in campus rounds). For reseeded formats this is the chalk
 * bracket; the round-by-round odds in the table come from the full simulation either way.
 */
function propagate(f: ConfFormat, seedTeam: (s: number) => LiveTeam | undefined, u: Universe, seedOf: Map<string, number>) {
  const out: { a: Dist; b: Dist; la: number; lb: number; win: Dist; campus: boolean }[][] = [];
  let winners = new Map<number, Dist>(); // slot label -> distribution of the team holding it
  f.rounds.forEach((rd, r) => {
    const entering = new Set(rd.enter);
    const src = (lab: number): Dist => {
      if (entering.has(lab)) { const t = seedTeam(lab); return new Map(t ? [[t.id, 1]] : []); }
      return winners.get(lab) ?? new Map();
    };
    const games = rd.games.map(([la, lb]) => {
      const a = src(la), b = src(lb);
      const campus = r < f.campus;
      const win: Dist = new Map();
      for (const [x, px] of a) for (const [y, py] of b) {
        const tx = u.byId.get(x)!, ty = u.byId.get(y)!;
        const edge = campus ? ((seedOf.get(x) ?? 99) < (seedOf.get(y) ?? 99) ? u.hca : -u.hca) : 0;
        const p = matchup(tx, ty, u.sd, edge).p;
        win.set(x, (win.get(x) ?? 0) + px * py * p);
        win.set(y, (win.get(y) ?? 0) + px * py * (1 - p));
      }
      return { a, b, la, lb, win, campus };
    });
    // slots that sat this round out (a bye after a reseed) carry over
    const next = new Map<number, Dist>([...winners].filter(([lab]) => !rd.games.some(([a, b]) => a === lab || b === lab)));
    games.forEach((g) => next.set(Math.min(g.la, g.lb), g.win));
    winners = next;
    out.push(games);
  });
  return out;
}

/**
 * Tree layout: walk back from the final so each game sits level with the games that feed it.
 * Games with no feeder take the next row in bracket order; any other game sits at the average of its feeders.
 */
export function bracketLayout(f: ConfFormat): { y: number[][]; rows: number } {
  const y: number[][] = f.rounds.map((rd) => rd.games.map(() => 0));
  let next = 0;
  const place = (r: number, i: number): number => {
    const [la, lb] = f.rounds[r]!.games[i]!;
    const feeders: number[] = [];
    for (const lab of [la, lb]) {
      if (r === 0 || f.rounds[r]!.enter.includes(lab)) continue;
      // the latest earlier game that left this slot (a slot can skip a round on a bye)
      for (let q = r - 1; q >= 0; q--) {
        const j = f.rounds[q]!.games.findIndex(([a, b]) => Math.min(a, b) === lab);
        if (j >= 0) { feeders.push(place(q, j)); break; }
      }
    }
    const v = feeders.length ? feeders.reduce((a, b) => a + b, 0) / feeders.length : next++;
    y[r]![i] = v;
    return v;
  };
  place(f.rounds.length - 1, 0);
  return { y, rows: Math.max(next, 1) };
}

const ROW = 64;

const top = (d: Dist): [string, number] | null => {
  let best: [string, number] | null = null;
  for (const [k, v] of d) if (!best || v > best[1]) best = [k, v];
  return best;
};

export function ConferencesTab({ ctx }: { ctx: Ctx }) {
  const u = ctx.universe("live")!;
  const live = ctx.live;
  const confs = useMemo(() => Object.keys(live.conferences).sort((a, b) => a.localeCompare(b)), [live]);
  const members = useMemo(() => {
    const m = new Map<string, LiveTeam[]>();
    for (const t of live.teams) m.set(t.conf, [...(m.get(t.conf) ?? []), t]);
    return m;
  }, [live]);
  const expBids = (c: string) => (members.get(c) ?? []).reduce((a, t) => a + t.proj.bid, 0);
  const initial = new URLSearchParams(window.location.hash.split("?")[1] ?? "").get("c");
  const [conf, setConf] = useState<string>(initial && live.conferences[initial] ? initial : [...confs].sort((a, b) => expBids(b) - expBids(a))[0]!);
  const [open, setOpen] = useState<string | null>(null);
  const [view, setView] = useState<"standings" | "outlook">("standings");
  useEffect(() => { ctx.go("conferences", `c=${encodeURIComponent(conf)}`); }, [conf]); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => {
    const on = () => {
      const c = new URLSearchParams(window.location.hash.split("?")[1] ?? "").get("c");
      if (c && live.conferences[c]) setConf(c);
    };
    window.addEventListener("hashchange", on);
    return () => window.removeEventListener("hashchange", on);
  }, [live]);

  const f = live.conferences[conf]!;
  const teams = members.get(conf) ?? [];
  const roundNames = confRoundNames(f.rounds.length);
  const confGames = useMemo(() => {
    const ids = new Set(teams.map((t) => t.id));
    return live.games.filter((g) => g.c && ids.has(g.h) && ids.has(g.a));
  }, [live, teams]);
  const left = (id: string) => confGames.filter((g) => !g.done && (g.h === id || g.a === id));
  const nextGame = (id: string) => left(id).sort((a, b) => a.d.localeCompare(b.d))[0];

  const pctOf = (t: LiveTeam) => (t.cw + t.cl ? t.cw / (t.cw + t.cl) : 0.5);
  const standings = [...teams].sort((a, b) => pctOf(b) - pctOf(a) || b.cw - a.cw || a.net - b.net);
  const projected = [...teams].sort((a, b) => a.co.avgSeed - b.co.avgSeed);
  const seedOf = new Map(projected.map((t, i) => [t.id, i + 1]));
  const bracket = useMemo(() => propagate(f, (s) => projected[s - 1], u, seedOf), [f, conf, live]); // eslint-disable-line react-hooks/exhaustive-deps
  const layout = useMemo(() => bracketLayout(f), [f]);
  const champ = [...teams].sort((a, b) => (b.co.reach.at(-1) ?? 0) - (a.co.reach.at(-1) ?? 0));
  const winProbLeft = (id: string) => left(id).reduce((a, g) => {
    const me = u.byId.get(id)!, o = u.byId.get(g.h === id ? g.a : g.h)!;
    const edge = g.n ? 0 : g.h === id ? u.hca : -u.hca;
    return a + matchup(me, o, u.sd, edge).p;
  }, 0);

  const heat = (p: number) => `rgba(111, 177, 252, ${Math.min(0.9, p * 1.2).toFixed(2)})`;

  return (
    <div>
      <div className="controls">
        <h2>Conference outlook</h2>
        <select value={conf} onChange={(e) => setConf(e.target.value)}>
          {confs.map((c) => <option key={c} value={c}>{c}</option>)}
        </select>
      </div>
      <div className="conf-chips">
        {confs.map((c) => (
          <button key={c} className={`chip ${c === conf ? "on" : ""}`} onClick={() => setConf(c)}>
            {c} <span className="muted">{expBids(c).toFixed(1)}</span>
          </button>
        ))}
      </div>
      <p className="hint">Chip numbers are expected NCAA bids. Projections play the rest of the conference schedule {live.sims.toLocaleString()} times
        (ratings move with each simulated result), seed the conference tournament off the final standings and play it on the conference's real bracket.</p>

      <div className="conf-head panel">
        <div>
          <div className="conf-name">{conf}</div>
          <div className="muted small">{teams.length} teams · {f.n === teams.length ? "all qualify" : `top ${f.n} qualify`} · {f.site}{f.campus ? ` · first ${f.campus === 1 ? "round" : `${f.campus} rounds`} on campus` : ""}{f.reseed ? " · reseeded each round" : ""}</div>
          {f.note && <div className="muted small">{f.note}</div>}
          {f.est && <div className="small warn-text">2027 format not announced yet: estimated from the 2026 bracket and the new membership.</div>}
        </div>
        <div className="conf-kpis">
          <div><span className="muted">Expected bids</span><b>{expBids(conf).toFixed(1)}</b></div>
          <div><span className="muted">Favorite</span><b className="kpi-team"><Logo t={champ[0]} size={20} />{champ[0]?.name} {pct(champ[0]?.co.reach.at(-1))}</b></div>
          <div><span className="muted">Reg-season favorite</span><b className="kpi-team"><Logo t={projected[0]} size={20} />{projected[0]?.name} {pct(projected[0]?.co.top)}</b></div>
        </div>
      </div>

      <div className="controls mt">
        <span className="toggle">
          <button className={view === "standings" ? "on" : ""} onClick={() => setView("standings")}>Standings</button>
          <button className={view === "outlook" ? "on" : ""} onClick={() => setView("outlook")}>Projected standings</button>
        </span>
      </div>

      {view === "standings" ? (
        <div className="table-wrap">
          <table className="rankings conf-table">
            <thead>
              <tr>
                <th>#</th><th className="left">Team</th><th>Conf</th><th>Overall</th><th>NET</th><th>Efficiency</th>
                <th>Q1</th><th>Conf games left</th><th>Expected wins left</th><th className="left">Next conference game</th><th>NCAA bid</th>
              </tr>
            </thead>
            <tbody>
              {standings.map((t, i) => {
                const g = nextGame(t.id);
                const opp = g ? u.byId.get(g.h === t.id ? g.a : g.h) : undefined;
                return (
                  <tr key={t.id} className="team-row" onClick={() => setOpen(t.id)}>
                    <td className="num">{i + 1}</td>
                    <td className="team-cell"><TeamTag t={t} size={20} /></td>
                    <td className="num"><b>{rec(t.cw, t.cl)}</b></td>
                    <td className="num">{rec(t.ow, t.ol)}</td>
                    <td className="num"><RankChip r={t.net} /></td>
                    <td className="num">{t.adjem >= 0 ? "+" : ""}{t.adjem.toFixed(1)} <RankChip r={t.em_rank} /></td>
                    <td className="num">{rec(t.q1w, t.q1l)}</td>
                    <td className="num">{left(t.id).length}</td>
                    <td className="num">{winProbLeft(t.id).toFixed(1)}</td>
                    <td className="left small">{g && opp ? <>{g.d.slice(5, 10).replace("-", "/")} {g.h === t.id ? "vs" : "at"} {opp.name}</> : <span className="muted">—</span>}</td>
                    <td className="num">{pct(t.proj.bid)}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      ) : (
        <div className="table-wrap">
          <table className="rankings conf-table">
            <thead>
              <tr>
                <th>Proj</th><th className="left">Team</th><th>Now</th><th>Proj conf</th><th>Reg-season title<br /><span className="muted small">incl. ties</span></th>
                <th>Avg seed</th><th className="left">Tournament seed odds</th>
                {roundNames.map((r, i) => <th key={r}>{i === 0 ? "Qualify" : r.replace("finals", "")}</th>)}<th>Champion</th><th>NCAA bid</th>
              </tr>
            </thead>
            <tbody>
              {projected.map((t, i) => (
                <tr key={t.id} className={`team-row ${i === f.n ? "line-break" : ""}`} onClick={() => setOpen(t.id)}>
                  <td className="num">{i + 1}</td>
                  <td className="team-cell"><TeamTag t={t} size={20} /></td>
                  <td className="num">{rec(t.cw, t.cl)}</td>
                  <td className="num"><b>{t.co.pw.toFixed(1)}-{t.co.pl.toFixed(1)}</b></td>
                  <td className="num">{pct(t.co.first)}</td>
                  <td className="num">{t.co.avgSeed.toFixed(1)}</td>
                  <td className="left">
                    <span className="seed-heat" title={t.co.seeds.map((p, k) => `${k + 1}: ${pct(p)}`).join(" · ")}>
                      {t.co.seeds.map((p, k) => <i key={k} className={k + 1 > f.n ? "dnq" : ""} style={{ background: heat(p) }}>{p >= 0.005 ? Math.round(p * 100) : ""}</i>)}
                    </span>
                  </td>
                  {roundNames.map((_, r) => <td key={r} className="num">{pct(t.co.reach[r])}</td>)}
                  <td className="num"><b>{pct(t.co.reach.at(-1))}</b></td>
                  <td className="num">{pct(t.proj.bid)}</td>
                </tr>
              ))}
            </tbody>
          </table>
          <p className="muted small">Seed odds cells run 1 to {teams.length} (numbers are %; blank means under 1%); dimmed cells miss the tournament. The line under seed {f.n} marks the cut.</p>
        </div>
      )}

      <div className="panel mt">
        <h3>Bracket outlook <span className="muted small">· seeded by projected finish · each game shows the likeliest matchup and the head-to-head odds if those two met (hover for each team's chance to be there)</span></h3>
        <div className="conf-bracket" style={{ gridTemplateColumns: `repeat(${f.rounds.length + 1}, minmax(170px, 1fr))` }}>
          {bracket.map((games, r) => (
            <div key={r} className="cb-col">
              <div className="rcol-head">{roundNames[r]}{games[0]?.campus ? " · campus" : ""}{f.rounds[r]?.reseed ? " · reseeded" : ""}</div>
              <div className="cb-games" style={{ height: layout.rows * ROW }}>
                {games.map((g, i) => {
                  // head-to-head odds between the two likeliest teams in this game
                  const ta = top(g.a), tb = top(g.b);
                  const A = ta ? u.byId.get(ta[0]) : undefined, B = tb ? u.byId.get(tb[0]) : undefined;
                  let pA: number | null = null;
                  if (A && B) {
                    const edge = g.campus ? ((seedOf.get(A.id) ?? 99) < (seedOf.get(B.id) ?? 99) ? u.hca : -u.hca) : 0;
                    pA = matchup(A, B, u.sd, edge).p;
                  }
                  return (
                  <div key={i} className="bgame" style={{ top: layout.y[r]![i]! * ROW }}>
                    {[[g.la, g.a], [g.lb, g.b]].map(([lab, d], side) => {
                      const tp = top(d as Dist);
                      const t = tp ? u.byId.get(tp[0]) : undefined;
                      const entering = f.rounds[r]!.enter.includes(lab as number);
                      return (
                        <div key={lab as number} className="bslot" onClick={() => t && setOpen(t.id)}>
                          <span className="bseed">{entering ? (lab as number) : seedOf.get(tp?.[0] ?? "")}</span>
                          <Logo t={t} size={18} />
                          <span className="bname">{t?.name ?? "—"}</span>
                          {tp && pA != null && <span className="bprob" title={`${pct(tp[1])} to be in this slot · ${pct(g.win.get(tp[0]) ?? 0)} to get here and win`}>{pct(side === 0 ? pA : 1 - pA)}</span>}
                        </div>
                      );
                    })}
                  </div>
                  );
                })}
              </div>
            </div>
          ))}
          <div className="cb-col">
            <div className="rcol-head">Champion</div>
            <div className="cb-games" style={{ height: layout.rows * ROW }}>
              {(() => {
                const last = bracket.at(-1)?.[0];
                const tp = last ? top(last.win) : null;
                const t = tp ? u.byId.get(tp[0]) : undefined;
                return (
                  <div className="cb-champ" style={{ top: Math.max(0, (layout.y.at(-1)?.[0] ?? 0) * ROW - 30) }} onClick={() => t && setOpen(t.id)}>
                    <Logo t={t} size={44} />
                    <div className="champ-name">{t?.name}</div>
                    <div className="muted small">{pct(tp?.[1])} with this seeding</div>
                  </div>
                );
              })()}
            </div>
          </div>
        </div>
        <p className="muted small">Percentages: entering teams show their chance to win that game; later slots show the chance the likeliest team gets there, given this seeding.
          {f.reseed ? " This tournament reseeds after each round, so the later rounds here assume chalk." : ""}</p>
      </div>

      <div className="panel mt">
        <h3>Who wins the {conf} tournament</h3>
        <DistChart values={champ.slice(0, 10).map((t) => t.co.reach.at(-1) ?? 0)} labels={champ.slice(0, 10).map((t) => t.abbr || t.name)} height={200} />
      </div>

      {open && <TeamModal u={u} id={open} ctx={ctx} onClose={() => setOpen(null)} onTeam={setOpen} />}
    </div>
  );
}
