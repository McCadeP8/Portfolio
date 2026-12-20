import { useMemo, useState } from "react";
import type { Ctx, SeasonKey } from "../CfbApp";
import { matchup } from "../playoff";
import type { LiveTeam, Sheet, Universe } from "../types";
import { CfpPath, Contributions, Logo, RankChip, TeamTag, f1, pct, rec, sgn, sigmoid } from "../ui";
import { SeasonPicker, TeamModal } from "./SheetsTab";

interface Metric { label: string; v: (t: Sheet) => number | null; f: (t: Sheet) => string; better: "hi" | "lo"; group: string }

export const METRICS: Metric[] = [
  { group: "Ranking", label: "Committee rank", v: (t) => t.cfp ?? 99, f: (t) => (t.cfp ? `#${t.cfp}` : "NR"), better: "lo" },
  { group: "Ranking", label: "Summit Index", v: (t) => t.idx, f: (t) => `#${t.idx}`, better: "lo" },
  { group: "Ranking", label: "Power", v: (t) => t.power, f: (t) => `${sgn(t.power)} (#${t.pow_rank})`, better: "hi" },
  { group: "Ranking", label: "WAB", v: (t) => t.wab, f: (t) => `${sgn(t.wab, 2)} (#${t.wab_rank})`, better: "hi" },
  { group: "Ranking", label: "Strength of record", v: (t) => t.sor_rank, f: (t) => `#${t.sor_rank}`, better: "lo" },
  { group: "Résumé", label: "Record", v: (t) => t.w / Math.max(t.w + t.l, 1), f: (t) => rec(t.w, t.l), better: "hi" },
  { group: "Résumé", label: "Conference title", v: (t) => t.champ, f: (t) => (t.champ ? "★ Champion" : "–"), better: "hi" },
  { group: "Résumé", label: "vs top 10", v: (t) => t.t10w, f: (t) => rec(t.t10w, t.t10l), better: "hi" },
  { group: "Résumé", label: "vs top 25", v: (t) => t.t25w, f: (t) => rec(t.t25w, t.t25l), better: "hi" },
  { group: "Résumé", label: "Quadrant 1", v: (t) => t.q1w, f: (t) => rec(t.q1w, t.q1l), better: "hi" },
  { group: "Résumé", label: "Quadrant 2", v: (t) => t.q2w, f: (t) => rec(t.q2w, t.q2l), better: "hi" },
  { group: "Résumé", label: "Q3 + Q4 losses", v: (t) => t.badl, f: (t) => `${t.badl}`, better: "lo" },
  { group: "Résumé", label: "Road / neutral", v: (t) => t.rnw - t.rnl, f: (t) => rec(t.rnw, t.rnl), better: "hi" },
  { group: "Résumé", label: "Schedule (SOS)", v: (t) => t.sos_rank, f: (t) => `#${t.sos_rank}`, better: "lo" },
  { group: "Résumé", label: "Non-con SOS", v: (t) => t.ncsos_rank, f: (t) => `#${t.ncsos_rank}`, better: "lo" },
  { group: "Résumé", label: "Conference strength", v: (t) => t.conf_pw, f: (t) => sgn(t.conf_pw), better: "hi" },
  { group: "Efficiency", label: "Adj. points scored", v: (t) => t.adjo, f: (t) => t.adjo.toFixed(1), better: "hi" },
  { group: "Efficiency", label: "Adj. points allowed", v: (t) => t.adjd, f: (t) => t.adjd.toFixed(1), better: "lo" },
  { group: "Efficiency", label: "Adj. yards/play", v: (t) => t.adj_ypp, f: (t) => f1(t.adj_ypp, 2), better: "hi" },
  { group: "Efficiency", label: "Adj. yards/play allowed", v: (t) => t.adj_dypp, f: (t) => f1(t.adj_dypp, 2), better: "lo" },
  { group: "Efficiency", label: "Turnover margin", v: (t) => t.tomargin, f: (t) => (t.tomargin == null ? "–" : sgn(t.tomargin, 2)), better: "hi" },
];

export function CompareTab({ ctx }: { ctx: Ctx }) {
  const [season, setSeason] = useState<SeasonKey>("live");
  const [histIds, setHistIds] = useState<string[]>([]);
  const [blind, setBlind] = useState(false);
  const [revealed, setRevealed] = useState(false);
  const [add, setAdd] = useState("");
  const [open, setOpen] = useState<string | null>(null);
  const u = ctx.universe(season);
  const ids = season === "live" ? ctx.compare : histIds;
  const setIds = season === "live" ? ctx.setCompare : setHistIds;
  const teams = useMemo(() => (u ? ids.map((i) => u.byId.get(i)).filter(Boolean) as Sheet[] : []), [u, ids]);
  if (!u) return <p className="meta">Loading season…</p>;
  const hide = blind && !revealed;
  const L = (i: number) => String.fromCharCode(65 + i);
  const name = (t: Sheet, i: number) => (hide ? `Team ${L(i)}` : t.name);
  const addTeam = (nm: string) => {
    const t = u.teams.find((x) => x.name.toLowerCase() === nm.toLowerCase());
    if (t && !ids.includes(t.id)) setIds([...ids, t.id].slice(-4));
    setAdd("");
  };
  const w2 = ctx.model.h2h;
  const pAhead = (a: Sheet, b: Sheet) => sigmoid(a.score - b.score + w2 * Math.sign(u.h2h(a.id, b.id)));
  const ranked = [...teams].sort((a, b) => b.score - a.score);
  const presets = presetsFor(u);
  const metrics = u.live ? METRICS : METRICS.filter((m) => !["Adj. yards/play", "Adj. yards/play allowed", "Turnover margin"].includes(m.label));

  return (
    <div>
      <div className="controls">
        <h2>Compare résumés</h2>
        <SeasonPicker value={season} onChange={(k) => { setSeason(k); setRevealed(false); }} ctx={ctx} />
        <input list="cfb-cmp" placeholder="Add a team…" value={add}
          onChange={(e) => { setAdd(e.target.value); if (u.teams.some((t) => t.name === e.target.value)) addTeam(e.target.value); }}
          onKeyDown={(e) => e.key === "Enter" && addTeam(add)} />
        <datalist id="cfb-cmp">{u.teams.map((t) => <option key={t.id} value={t.name} />)}</datalist>
        <label className="check"><input type="checkbox" checked={blind} onChange={(e) => { setBlind(e.target.checked); setRevealed(false); }} /> Blind résumés</label>
        {ids.length > 0 && <button className="btn ghost" onClick={() => setIds([])}>Clear</button>}
      </div>
      <div className="preset-row">
        <span className="muted">Quick compares:</span>
        {presets.map((p) => <button key={p.label} className="btn small" onClick={() => { setIds(p.ids); setRevealed(false); }}>{p.label}</button>)}
      </div>
      {teams.length === 0 && <p className="hint mt">Pick up to four teams above, use a quick compare, or hit <b>+</b> on the Team Résumés tab.</p>}

      {teams.length > 0 && (
        <>
          {blind && !revealed && <p className="center"><button className="btn mt" onClick={() => setRevealed(true)}>Reveal the teams</button></p>}

          <div className="table-wrap mt">
            <table className="rankings cmp-table">
              <colgroup><col className="cmp-labelcol" />{teams.map((t) => <col key={t.id} className="cmp-teamcol" />)}</colgroup>
              <thead>
                <tr>
                  <th />
                  {teams.map((t, i) => (
                    <th key={t.id} className="cmp-head">
                      <div className="cmp-card">
                        <button className="cmp-x" onClick={() => setIds(ids.filter((x) => x !== t.id))}>×</button>
                        {hide ? <div className="blind-big">{L(i)}</div> : <Logo t={t} size={48} />}
                        <div className="cmp-name">{name(t, i)}</div>
                        <div className="muted small">{hide ? "Conference hidden" : t.conf} · {rec(t.w, t.l)}</div>
                        {!hide && <div className="cmp-seed small">{u.actual ? (u.actual.seeds.has(t.id) ? `Seed ${u.actual.seeds.get(t.id)}` : "Not in the field") : ""}{t.cfp ? ` · CFP #${t.cfp}` : ""}</div>}
                        {!hide && <CfpPath path={t.path} weeks={ctx.weeks(season)} />}
                        {u.live && ctx.live.sims > 0 && <div className="cmp-seed small">Playoff {pct((t as LiveTeam).proj.field)}</div>}
                        {!hide && <button className="link small" onClick={() => setOpen(t.id)}>Full résumé →</button>}
                      </div>
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {metrics.map((m, mi) => {
                  if (hide && m.label === "Committee rank") return null;
                  const vals = teams.map((t) => m.v(t));
                  const ok = vals.filter((x): x is number => x != null);
                  const best = ok.length > 1 && new Set(ok).size > 1 ? (m.better === "hi" ? Math.max(...ok) : Math.min(...ok)) : null;
                  const first = mi === 0 || metrics[mi - 1]!.group !== m.group;
                  return (
                    <tr key={m.label} className={first ? "group-start" : ""}>
                      <td className="left cmp-metric"><span className="muted small">{first ? m.group : ""}</span> {m.label}</td>
                      {teams.map((t, i) => <td key={t.id} className={`cmp-val ${best !== null && vals[i] === best ? "best" : ""}`}>{m.f(t)}</td>)}
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>

          <div className="two-col mt">
            <div className="panel">
              <h3>The committee model's verdict</h3>
              <p className="muted small">How the Summit Committee would rank these résumés, trained on the {ctx.model.trainedOn[0]}-{ctx.model.trainedOn.at(-1)} final CFP rankings. Head-to-head results count when the teams are close.</p>
              <ol className="verdict-list">
                {ranked.map((t) => { const i = teams.indexOf(t); return <li key={t.id}><TeamTag t={t} blind={hide ? L(i) : undefined} sub={`committee score ${t.score.toFixed(2)}`} /></li>; })}
              </ol>
              {teams.length >= 2 && (
                <table className="matrix">
                  <thead><tr><th className="corner">P(row ranked ahead)</th>{teams.map((t, i) => <th key={t.id}>{hide ? L(i) : t.name}</th>)}</tr></thead>
                  <tbody>
                    {teams.map((a, i) => (
                      <tr key={a.id}>
                        <th className="row-head">{name(a, i)}</th>
                        {teams.map((b) => a === b ? <td key={b.id} className="diag">–</td> : (
                          <td key={b.id}>{pct(pAhead(a, b))}{u.h2h(a.id, b.id) !== 0 && <span className="muted small" title="Played each other"> {u.h2h(a.id, b.id) > 0 ? "beat" : "lost"}</span>}</td>
                        ))}
                      </tr>
                    ))}
                  </tbody>
                </table>
              )}
            </div>
            <div className="panel">
              <h3>{teams.length === 2 ? "What separates them" : "What drives the score"}</h3>
              {teams.length === 2
                ? <Contributions features={ctx.model.features} z={teams[0]!.z} zOther={teams[1]!.z} labels={[name(teams[0]!, 0), name(teams[1]!, 1)]}
                    extra={{ label: "Head-to-head", v: w2 * Math.sign(u.h2h(teams[0]!.id, teams[1]!.id)) }} />
                : <Contributions features={ctx.model.features} z={teams[0]!.z} />}
              <p className="muted small">Bars are model weight × how far the team sits from average on each résumé number{teams.length === 2 ? ", first team minus second" : ` (for ${name(teams[0]!, 0)})`}.</p>
            </div>
          </div>

          {teams.length >= 2 && (
            <div className="two-col mt">
              <div className="panel">
                <h3>On a neutral field</h3>
                <table className="matrix">
                  <thead><tr><th className="corner">Row wins</th>{teams.map((t, i) => <th key={t.id}>{hide ? L(i) : t.name}</th>)}</tr></thead>
                  <tbody>
                    {teams.map((a, i) => (
                      <tr key={a.id}>
                        <th className="row-head">{name(a, i)}</th>
                        {teams.map((b) => {
                          if (a === b) return <td key={b.id} className="diag">–</td>;
                          const m = matchup(a, b, u.sd);
                          return <td key={b.id}>{pct(m.p)} <span className="muted small">{sgn(m.margin)}</span></td>;
                        })}
                      </tr>
                    ))}
                  </tbody>
                </table>
                <p className="muted small">From Summit power ratings; single-game spread σ ≈ {u.sd.toFixed(1)} points.</p>
              </div>
              <CommonOpponents u={u} teams={teams} hide={hide} />
            </div>
          )}
        </>
      )}
      {open && <TeamModal u={u} id={open} ctx={ctx} season={season} onClose={() => setOpen(null)} onTeam={setOpen} />}
    </div>
  );
}

function CommonOpponents({ u, teams, hide }: { u: Universe; teams: Sheet[]; hide: boolean }) {
  const logs = teams.map((t) => u.log(t.id).filter((g) => g.done && g.opp && !g.post));
  const sets = logs.map((l) => new Set(l.map((g) => g.opp!)));
  const common = [...(sets[0] ?? [])].filter((o) => sets.every((s) => s.has(o)) && !teams.some((t) => t.id === o));
  const direct = logs[0]?.filter((g) => teams.slice(1).some((t) => t.id === g.opp)) ?? [];
  return (
    <div className="panel">
      <h3>Head-to-head & common opponents</h3>
      {direct.map((g, i) => <p key={i}><b className={g.win ? "pos" : "neg"}>{hide ? "Team A" : teams[0]!.name} {g.win ? "beat" : "lost to"} {hide ? `Team ${String.fromCharCode(65 + teams.findIndex((t) => t.id === g.opp))}` : u.byId.get(g.opp!)?.name}</b> {g.pf}-{g.pa} ({g.loc === "H" ? "home" : g.loc === "A" ? "away" : "neutral"})</p>)}
      {common.length === 0 ? <p className="muted">No common FBS opponents.</p> : (
        <table className="field-table">
          <thead><tr><th className="left">Opponent</th>{teams.map((t, i) => <th key={t.id}>{hide ? String.fromCharCode(65 + i) : t.name}</th>)}</tr></thead>
          <tbody>
            {common.map((o) => (
              <tr key={o}>
                <td className="team-cell"><TeamTag t={u.byId.get(o)} size={16} sub={<RankChip r={u.byId.get(o)?.idx} n={136} />} /></td>
                {logs.map((l, i) => (
                  <td key={i}>{l.filter((g) => g.opp === o).map((g, j) => <span key={j} className={g.win ? "pos" : "neg"}>{g.win ? "W" : "L"} {g.pf}-{g.pa} <span className="muted">{g.loc}</span> </span>)}</td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </div>
  );
}

function presetsFor(u: Universe): { label: string; ids: string[] }[] {
  const out: { label: string; ids: string[] }[] = [];
  const field = u.actual?.field ?? u.modelField;
  out.push({ label: "Bye line", ids: field.slice(2, 6) });
  const champs = new Set(Object.values(u.champs));
  const order = u.actual ? [...u.actual.final.entries()].sort((a, b) => a[1] - b[1]).map(([t]) => t) : u.modelOrder;
  const lastIn = field.filter((t) => !champs.has(t)).slice(-2);
  const firstOut = order.filter((t) => !field.includes(t)).slice(0, 2);
  out.push({ label: "Last in vs first out", ids: [...lastIn, ...firstOut] });
  if (u.actual) {
    const rk = new Map(u.modelOrder.map((t, i) => [t, i + 1]));
    const s = [...u.actual.final.entries()].map(([t, r]) => ({ t, d: Math.abs((rk.get(t) ?? 40) - r) })).sort((a, b) => b.d - a.d).slice(0, 3).map((x) => x.t);
    out.push({ label: "Committee surprises", ids: s });
  }
  out.push({ label: "Title favorites", ids: [...u.teams].sort((a, b) => b.power - a.power).slice(0, 4).map((t) => t.id) });
  return out;
}
