import { useMemo, useState } from "react";
import type { Ctx, SeasonKey } from "../CbbApp";
import { matchup } from "../bracket";
import type { LiveTeam, Sheet, Universe } from "../types";
import { Contributions, Logo, RankChip, TeamTag, Toggle, pct, rec, sgn, sigmoid } from "../ui";
import { SeasonPicker, TeamModal } from "./SheetsTab";
import { bubble } from "./BracketologyTab";

interface Metric { label: string; v: (t: Sheet) => number | null; f: (t: Sheet) => string; better: "hi" | "lo"; group: string }

export const METRICS: Metric[] = [
  { group: "Ranking", label: "Summit NET", v: (t) => t.net, f: (t) => `#${t.net}`, better: "lo" },
  { group: "Ranking", label: "Efficiency rank", v: (t) => t.em_rank, f: (t) => `#${t.em_rank}`, better: "lo" },
  { group: "Ranking", label: "WAB", v: (t) => t.wab, f: (t) => `${sgn(t.wab, 2)} (#${t.wab_rank})`, better: "hi" },
  { group: "Ranking", label: "Strength of record", v: (t) => t.sor_rank, f: (t) => `#${t.sor_rank}`, better: "lo" },
  { group: "Résumé", label: "Record vs D-I", v: (t) => t.w / Math.max(t.w + t.l, 1), f: (t) => rec(t.w, t.l), better: "hi" },
  { group: "Résumé", label: "Road / neutral", v: (t) => t.rnw - t.rnl, f: (t) => rec(t.rnw, t.rnl), better: "hi" },
  { group: "Résumé", label: "Q1-A", v: (t) => t.q1aw, f: (t) => rec(t.q1aw, t.q1al), better: "hi" },
  { group: "Résumé", label: "Quadrant 1", v: (t) => t.q1w, f: (t) => rec(t.q1w, t.q1l), better: "hi" },
  { group: "Résumé", label: "Quadrant 2", v: (t) => t.q2w, f: (t) => rec(t.q2w, t.q2l), better: "hi" },
  { group: "Résumé", label: "Q1 + Q2 wins", v: (t) => t.q1w + t.q2w, f: (t) => `${t.q1w + t.q2w}`, better: "hi" },
  { group: "Résumé", label: "Q3 + Q4 losses", v: (t) => t.badl, f: (t) => `${t.badl}`, better: "lo" },
  { group: "Résumé", label: "Schedule (SOS)", v: (t) => t.sos_rank, f: (t) => `#${t.sos_rank}`, better: "lo" },
  { group: "Résumé", label: "Non-con SOS", v: (t) => t.ncsos_rank, f: (t) => `#${t.ncsos_rank}`, better: "lo" },
  { group: "Efficiency", label: "Adj. offense", v: (t) => t.adjo, f: (t) => t.adjo.toFixed(1), better: "hi" },
  { group: "Efficiency", label: "Adj. defense", v: (t) => t.adjd, f: (t) => t.adjd.toFixed(1), better: "lo" },
  { group: "Efficiency", label: "Adj. margin", v: (t) => t.adjem, f: (t) => sgn(t.adjem), better: "hi" },
  { group: "Efficiency", label: "Tempo", v: () => null, f: (t) => t.adjt.toFixed(1), better: "hi" },
  { group: "Four factors", label: "eFG% / opp", v: (t) => (t.efg ?? 0) - (t.d_efg ?? 0), f: (t) => `${pct(t.efg, 1)} / ${pct(t.d_efg, 1)}`, better: "hi" },
  { group: "Four factors", label: "TO% / opp", v: (t) => (t.d_tovr ?? 0) - (t.tovr ?? 0), f: (t) => `${pct(t.tovr, 1)} / ${pct(t.d_tovr, 1)}`, better: "hi" },
  { group: "Four factors", label: "OR% / opp", v: (t) => (t.orbr ?? 0) - (t.d_orbr ?? 0), f: (t) => `${pct(t.orbr, 1)} / ${pct(t.d_orbr, 1)}`, better: "hi" },
  { group: "Four factors", label: "FT rate / opp", v: (t) => (t.ftr ?? 0) - (t.d_ftr ?? 0), f: (t) => `${pct(t.ftr, 1)} / ${pct(t.d_ftr, 1)}`, better: "hi" },
];

export function CompareTab({ ctx }: { ctx: Ctx }) {
  const [season, setSeason] = useState<SeasonKey>("live");
  const [histIds, setHistIds] = useState<string[]>([]);
  const [blind, setBlind] = useState(false);
  const [revealed, setRevealed] = useState(false);
  const [which, setWhich] = useState<"w_seed" | "w_sel">("w_seed");
  const [add, setAdd] = useState("");
  const [open, setOpen] = useState<string | null>(null);
  const u = ctx.universe(season);
  const ids = season === "live" ? ctx.compare : histIds;
  const setIds = season === "live" ? ctx.setCompare : setHistIds;

  const teams = useMemo(() => (u ? ids.map((i) => u.byId.get(i)).filter(Boolean) as Sheet[] : []), [u, ids]);
  if (!u) return <p className="meta">Loading season…</p>;
  const hide = blind && !revealed;
  const letter = (i: number) => String.fromCharCode(65 + i);

  const presets = presetsFor(u);
  const addTeam = (name: string) => {
    const t = u.teams.find((x) => x.name.toLowerCase() === name.toLowerCase());
    if (t && !ids.includes(t.id)) setIds([...ids, t.id].slice(-4));
    setAdd("");
  };
  const ranked = [...teams].sort((a, b) => b.seed - a.seed);

  return (
    <div>
      <div className="controls">
        <h2>Compare résumés</h2>
        <SeasonPicker value={season} onChange={(k) => { setSeason(k); setRevealed(false); }} ctx={ctx} />
        <input list="cmp-teams" placeholder="Add a team…" value={add}
          onChange={(e) => { setAdd(e.target.value); if (u.teams.some((t) => t.name === e.target.value)) addTeam(e.target.value); }}
          onKeyDown={(e) => e.key === "Enter" && addTeam(add)} />
        <datalist id="cmp-teams">{u.teams.map((t) => <option key={t.id} value={t.name} />)}</datalist>
        <label className="check"><input type="checkbox" checked={blind} onChange={(e) => { setBlind(e.target.checked); setRevealed(false); }} /> Blind résumés</label>
        {ids.length > 0 && <button className="btn ghost" onClick={() => setIds([])}>Clear</button>}
      </div>
      <div className="preset-row">
        <span className="muted">Quick compares:</span>
        {presets.map((p) => <button key={p.label} className="btn small" onClick={() => { setIds(p.ids); setRevealed(false); }}>{p.label}</button>)}
      </div>

      {teams.length === 0 && <p className="hint mt">Pick up to four teams above, use a quick compare, or hit <b>+</b> on the Team Sheets tab.</p>}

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
                        {hide ? <div className="blind-big">{letter(i)}</div> : <Logo t={t} size={48} />}
                        <div className="cmp-name">{hide ? `Team ${letter(i)}` : t.name}</div>
                        <div className="muted small">{hide ? "Conference hidden" : t.conf} · {rec(t.w, t.l)}</div>
                        {u.actual && !hide && <div className="cmp-seed small">{u.actual.seeds.has(t.id) ? `Actual: ${u.actual.seeds.get(t.id)} seed` : "Actual: not selected"}</div>}
                        {u.live && <div className="cmp-seed small">Bid {pct((t as LiveTeam).proj.bid)} · avg seed {(t as LiveTeam).proj.avgSeed?.toFixed(1) ?? "–"}</div>}
                        {!hide && <button className="link small" onClick={() => setOpen(t.id)}>Full team sheet →</button>}
                      </div>
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {METRICS.map((m, mi) => {
                  const vals = teams.map((t) => m.v(t));
                  const ok = vals.filter((x): x is number => x != null);
                  const best = ok.length > 1 ? (m.better === "hi" ? Math.max(...ok) : Math.min(...ok)) : null;
                  return (
                    <tr key={m.label} className={mi === 0 || METRICS[mi - 1]!.group !== m.group ? "group-start" : ""}>
                      <td className="left cmp-metric"><span className="muted small">{mi === 0 || METRICS[mi - 1]!.group !== m.group ? m.group : ""}</span> {m.label}</td>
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
              <p className="muted small">How the Summit Committee would order these résumés, and how sure it is. Trained on the 2022-2026 brackets.</p>
              <ol className="verdict-list">
                {ranked.map((t) => {
                  const i = teams.indexOf(t);
                  return <li key={t.id}><TeamTag t={t} blind={hide ? letter(i) : undefined} sub={`seeding score ${t.seed.toFixed(2)} · selection ${t.sel.toFixed(2)}`} /></li>;
                })}
              </ol>
              {teams.length >= 2 && (
                <table className="matrix">
                  <thead><tr><th className="corner">P(row seeded ahead)</th>{teams.map((t, i) => <th key={t.id}>{hide ? letter(i) : t.name}</th>)}</tr></thead>
                  <tbody>
                    {teams.map((a, i) => (
                      <tr key={a.id}>
                        <th className="row-head">{hide ? `Team ${letter(i)}` : a.name}</th>
                        {teams.map((b) => a === b ? <td key={b.id} className="diag">–</td> : <td key={b.id}>{pct(sigmoid(a.seed - b.seed))}</td>)}
                      </tr>
                    ))}
                  </tbody>
                </table>
              )}
            </div>
            <div className="panel">
              <div className="controls">
                <h3>{teams.length === 2 ? "What separates them" : "What drives the score"}</h3>
                <Toggle value={which} onChange={setWhich} options={[["w_seed", "Seeding"], ["w_sel", "Selection"]]} />
              </div>
              {teams.length === 2
                ? <Contributions features={ctx.model.features} which={which} z={teams[0]!.z} zOther={teams[1]!.z}
                    labels={[hide ? "A" : teams[0]!.name, hide ? "B" : teams[1]!.name]} />
                : <Contributions features={ctx.model.features} which={which} z={teams[0]!.z} />}
              <p className="muted small">Bars are model weight × how far the team sits from average on each team-sheet number{teams.length === 2 ? ", for the first team minus the second" : ` (for ${hide ? "Team A" : teams[0]!.name})`}.</p>
            </div>
          </div>

          {teams.length >= 2 && (
            <div className="two-col mt">
              <div className="panel">
                <h3>Head to head (neutral floor)</h3>
                <table className="matrix">
                  <thead><tr><th className="corner">Row wins</th>{teams.map((t, i) => <th key={t.id}>{hide ? letter(i) : t.name}</th>)}</tr></thead>
                  <tbody>
                    {teams.map((a, i) => (
                      <tr key={a.id}>
                        <th className="row-head">{hide ? `Team ${letter(i)}` : a.name}</th>
                        {teams.map((b) => {
                          if (a === b) return <td key={b.id} className="diag">–</td>;
                          const m = matchup(a, b, u.sd);
                          return <td key={b.id} title={`by ${m.margin.toFixed(1)}`}>{pct(m.p)} <span className="muted small">{sgn(m.margin)}</span></td>;
                        })}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <CommonOpponents u={u} teams={teams} hide={hide} />
            </div>
          )}
        </>
      )}
      {open && <TeamModal u={u} id={open} ctx={ctx} onClose={() => setOpen(null)} onTeam={setOpen} />}
    </div>
  );
}

function CommonOpponents({ u, teams, hide }: { u: Universe; teams: Sheet[]; hide: boolean }) {
  const logs = teams.map((t) => u.log(t.id).filter((g) => g.done && g.opp));
  const sets = logs.map((l) => new Set(l.map((g) => g.opp!)));
  const common = [...(sets[0] ?? [])].filter((o) => sets.every((s) => s.has(o)) && !teams.some((t) => t.id === o));
  return (
    <div className="panel">
      <h3>Common opponents</h3>
      {common.length === 0 ? <p className="muted">None yet.</p> : (
        <table className="field-table">
          <thead><tr><th className="left">Opponent</th>{teams.map((t, i) => <th key={t.id}>{hide ? String.fromCharCode(65 + i) : t.name}</th>)}</tr></thead>
          <tbody>
            {common.map((o) => (
              <tr key={o}>
                <td className="team-cell"><TeamTag t={u.byId.get(o)} size={16} sub={<RankChip r={u.byId.get(o)?.net} />} /></td>
                {logs.map((l, i) => (
                  <td key={i}>
                    {l.filter((g) => g.opp === o).map((g, j) => (
                      <span key={j} className={g.win ? "pos" : "neg"}>{g.win ? "W" : "L"} {g.pf}-{g.pa} <span className="muted">{g.loc === "H" ? "H" : g.loc === "A" ? "A" : "N"}</span>{" "}</span>
                    ))}
                  </td>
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
  const order = u.actual
    ? [...u.actual.seeds.entries()].sort((a, b) => a[1] - b[1]).map(([t]) => t)
    : u.modelOrder;
  out.push({ label: "1-seed race", ids: order.slice(0, 4) });
  if (u.actual) {
    const al = [...u.actual.seeds.entries()].filter(([t]) => !u.actual!.autos.has(t)).sort((a, b) => b[1] - a[1]).map(([t]) => t);
    const outT = u.teams.filter((t) => !u.actual!.seeds.has(t.id)).sort((a, b) => b.sel - a.sel);
    out.push({ label: "Last in vs first out", ids: [al[0], al[1], outT[0]?.id, outT[1]?.id].filter(Boolean) as string[] });
    // biggest committee surprises: seeded far from NET order
    const surprise = [...u.actual.seeds.entries()].map(([t, s]) => ({ t, d: s - Math.ceil((u.byId.get(t)?.net ?? 999) / 4) }))
      .sort((a, b) => Math.abs(b.d) - Math.abs(a.d)).slice(0, 2).map((x) => x.t);
    out.push({ label: "Committee surprises", ids: surprise });
  } else {
    const b = bubble(u, u.modelOrder, u.autos);
    out.push({ label: "Last in vs first out", ids: [b.lastIn[0], b.lastIn[1], b.firstOut[0], b.firstOut[1]].filter(Boolean) as string[] });
    out.push({ label: "Bubble cut line", ids: [b.lastIn[0], b.firstOut[0]].filter(Boolean) as string[] });
  }
  return out;
}
