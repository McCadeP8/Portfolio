import { useEffect, useMemo, useState } from "react";
import type { Ctx, SeasonKey } from "../CfbApp";
import { PlayoffBracket } from "../PlayoffBracket";
import { FORMAT_12, FORMAT_24, gameProb, prunePicks, realWinners, shapeFor, sides, type GameId, type Picks } from "../playoff";
import { fieldOf, gradeProjection, withFormat, type Projection } from "../grade";
import type { Sheet, Universe } from "../types";
import { Logo, RankChip, TeamTag, rec, sgn, POWER5 } from "../ui";
import { SeasonPicker, TeamModal } from "./SheetsTab";
import { METRICS } from "./CompareTab";
import { ReportCard } from "./ReportCard";

type Step = "rank" | "field" | "picks" | "grade";
interface Saved extends Projection { assisted: boolean; step: Step; blind: boolean; teams?: 12 | 24 }
const KEY = (k: SeasonKey) => `summit-cfb-lab-${k}`;

function fresh(u: Universe, start: "model" | "index" | "blank"): Saved {
  const ranked = start === "model" ? u.modelOrder.slice(0, 25)
    : start === "index" ? [...u.teams].sort((a, b) => a.idx - b.idx).slice(0, 25).map((t) => t.id) : [];
  return { ranked, champs: { ...u.champs }, picks: {}, assisted: start === "model" && (!u.live || !!u.actual), step: "rank", blind: false };
}

export function LabTab({ ctx }: { ctx: Ctx }) {
  const [season, setSeason] = useState<SeasonKey>("live");
  const base = ctx.universe(season);
  const [state, setState] = useState<Saved | null>(null);
  const [open, setOpen] = useState<string | null>(null);

  const u = base && state ? withFormat(base, state.teams === 24 ? FORMAT_24 : state.teams === 12 ? FORMAT_12 : base.fmt) : base;
  useEffect(() => {
    if (!base) return;
    try {
      const raw = localStorage.getItem(KEY(season));
      if (raw) { setState(JSON.parse(raw)); return; }
    } catch { /* ignore */ }
    setState(fresh(base, "index"));
  }, [base, season]);

  const save = (s: Saved) => { setState(s); localStorage.setItem(KEY(season), JSON.stringify(s)); };
  if (!u || !state) return <div><div className="controls"><h2>Committee Lab</h2><SeasonPicker value={season} onChange={setSeason} ctx={ctx} /></div><p className="meta">Loading season…</p></div>;

  const complete = state.ranked.length === 25;
  const steps: [Step, string][] = [["rank", "1 · Rank the top 25"], ["field", "2 · Pick the field"], ["picks", "3 · Fill it out"], ["grade", "4 · Grade it"]];
  const reference = u.actual ? "the real committee" : "the Summit Committee's projection";

  return (
    <div>
      <div className="controls">
        <h2>Committee Lab</h2>
        <SeasonPicker value={season} onChange={(k) => { setState(null); setSeason(k); }} ctx={ctx} />
        <span className="muted">Start over from:</span>
        <button className="btn small" onClick={() => save(fresh(u, "blank"))}>Blank</button>
        <button className="btn small" onClick={() => save(fresh(u, "index"))}>Summit Index</button>
        <button className="btn small" onClick={() => save(fresh(u, "model"))}>{u.live && !u.actual ? "Summit projection" : "Summit model (assisted)"}</button>
        <span className="muted">Format:</span>
        <span className="toggle">
          {([12, 24] as const).map((n) => (
            <button key={n} className={u.fmt.teams === n ? "on" : ""} onClick={() => save({ ...state, teams: n, picks: {} })}>{n} teams</button>
          ))}
        </span>
      </div>
      <p className="hint">
        {u.live
          ? <>You're on the committee for {u.season}. Rank the top 25 from every résumé, and the CFP rules turn your ranking into the {u.fmt.teams}-team bracket. You're graded against {reference}{u.actual?.hasResults ? ", and your picks against the real playoff" : u.actual ? "; picks get scored once the games are played" : ""}.</>
          : <>Time machine: it's selection day {u.season}. You see every résumé exactly as the committee did. Rank the top 25; the conference champions are locked in. Then get graded against the committee's real final ranking{u.actual?.twelve && u.fmt.teams === 12 ? " and bracket" : ` (and the ${u.fmt.teams}-team field ${u.fmt.teams === 24 ? "the 24-team rules" : "today's rules"} would have made from it)`}.</>}
      </p>
      <nav className="steps">
        {steps.map(([s, l]) => <button key={s} className={state.step === s ? "on" : ""} disabled={s !== "rank" && !complete} onClick={() => save({ ...state, step: s })}>{l}</button>)}
        <span className="steps-status">{state.ranked.length}/25 ranked{state.assisted && <span className="assisted"> · model-assisted</span>}</span>
      </nav>
      {state.step === "rank" && <RankStep u={u} state={state} save={save} onOpen={setOpen} />}
      {state.step === "field" && complete && <FieldStep u={u} state={state} save={save} onOpen={setOpen} />}
      {state.step === "picks" && complete && <PicksStep u={u} state={state} save={save} />}
      {state.step === "grade" && complete && <GradeStep u={u} state={state} />}
      {open && <TeamModal u={u} id={open} ctx={ctx} season={season} onClose={() => setOpen(null)} onTeam={setOpen} />}
    </div>
  );
}

interface StepProps { u: Universe; state: Saved; save: (s: Saved) => void; onOpen: (id: string) => void }

// --------------------------------------------------------------------------- 1. rank

function RankStep({ u, state, save, onOpen }: StepProps) {
  const [drag, setDrag] = useState<number | null>(null);
  const [cmp, setCmp] = useState<string[]>([]);
  const ranked = state.ranked;
  const inSet = new Set(ranked);
  const blind = state.blind;
  const pool = useMemo(() => [...u.teams].sort((a, b) => a.idx - b.idx).slice(0, 60), [u]);
  const alias = useMemo(() => new Map(u.teams.map((t, i) => [t.id, `#${((i + 3) * 7919 % 997).toString(36).toUpperCase()}`])), [u]);
  const champs = new Set(Object.values(state.champs));
  const nm = (t: Sheet) => (blind ? alias.get(t.id)! : t.name);

  const setRanked = (r: string[], sortAssist = false) => save({ ...state, ranked: r, picks: {}, assisted: state.assisted || (sortAssist && (!u.live || !!u.actual)) });
  const toggle = (id: string) => setRanked(inSet.has(id) ? ranked.filter((x) => x !== id) : ranked.length < 25 ? [...ranked, id] : ranked);
  const move = (from: number, to: number) => {
    if (to < 0 || to >= ranked.length || from === to) return;
    const o = [...ranked];
    const [x] = o.splice(from, 1);
    o.splice(to, 0, x!);
    setRanked(o);
  };
  const sortBy = (f: (t: Sheet) => number, assist = false) => setRanked([...ranked].sort((a, b) => f(u.byId.get(a)!) - f(u.byId.get(b)!)), assist);
  const confs = [...new Set(u.teams.map((t) => t.conf))].filter((c) => c !== "Ind").sort();
  const cmpTeams = cmp.map((i) => u.byId.get(i)!).filter(Boolean);

  return (
    <div className="lab-rank">
      <div className="panel">
        <div className="controls">
          <h3>Résumé board</h3>
          <label className="check"><input type="checkbox" checked={blind} onChange={(e) => save({ ...state, blind: e.target.checked })} /> Blind résumés</label>
        </div>
        <p className="muted small">The top 60 by Summit Index. Click a row to add it to your ranking (or take it out). Tick ⚖ to compare up to four.</p>
        {cmpTeams.length > 0 && (
          <div className="mini-cmp">
            <table className="rankings cmp-table">
              <thead><tr><th className="left">⚖</th>{cmpTeams.map((t) => <th key={t.id}>{nm(t)} <button className="link" onClick={() => setCmp(cmp.filter((x) => x !== t.id))}>×</button></th>)}</tr></thead>
              <tbody>
                {METRICS.slice(1, 16).map((m) => {
                  const vals = cmpTeams.map((t) => m.v(t));
                  const ok = vals.filter((x): x is number => x != null);
                  const best = ok.length > 1 && new Set(ok).size > 1 ? (m.better === "hi" ? Math.max(...ok) : Math.min(...ok)) : null;
                  return <tr key={m.label}><td className="left">{m.label}</td>{cmpTeams.map((t, i) => <td key={t.id} className={`num ${vals[i] === best ? "best" : ""}`}>{m.f(t)}</td>)}</tr>;
                })}
              </tbody>
            </table>
          </div>
        )}
        <div className="table-wrap lab-board">
          <table className="rankings board">
            <thead><tr><th /><th>⚖</th><th className="left">Team</th><th>Index</th><th>W-L</th><th>Top 25</th><th>Q1</th><th>Q2</th><th>Bad L</th><th>WAB</th><th>SOR</th><th>SOS</th></tr></thead>
            <tbody>
              {pool.map((t) => (
                <tr key={t.id} className={`team-row ${inSet.has(t.id) ? "chosen" : ""}`} onClick={() => toggle(t.id)}>
                  <td className="num">{inSet.has(t.id) ? <b>{ranked.indexOf(t.id) + 1}</b> : <span className="muted">+</span>}</td>
                  <td onClick={(e) => { e.stopPropagation(); setCmp(cmp.includes(t.id) ? cmp.filter((x) => x !== t.id) : [...cmp, t.id].slice(-4)); }}><input type="checkbox" readOnly checked={cmp.includes(t.id)} /></td>
                  <td className="team-cell" onClick={(e) => { if (!blind) { e.stopPropagation(); onOpen(t.id); } }}>
                    {blind ? <span className="blind-name">{alias.get(t.id)} <span className="muted">{POWER5.includes(t.conf) ? "power conf." : "other conf."}{champs.has(t.id) ? " · champion" : ""}</span></span>
                      : <TeamTag t={t} size={18} sub={<>{t.conf}{champs.has(t.id) && <span className="aq"> ★</span>}</>} />}
                  </td>
                  <td className="num"><RankChip r={t.idx} n={136} /></td>
                  <td className="num">{rec(t.w, t.l)}</td>
                  <td className="num">{rec(t.t25w, t.t25l)}</td>
                  <td className="num">{rec(t.q1w, t.q1l)}</td>
                  <td className="num">{rec(t.q2w, t.q2l)}</td>
                  <td className="num">{t.badl}</td>
                  <td className="num">{sgn(t.wab, 1)}</td>
                  <td className="num"><RankChip r={t.sor_rank} n={136} /></td>
                  <td className="num"><RankChip r={t.sos_rank} n={136} /></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      <div className="panel your-rank">
        <h3>Your top 25 <span className={ranked.length === 25 ? "pos" : "neg"}>{ranked.length}/25</span></h3>
        <div className="controls">
          <span className="muted small">Sort by:</span>
          <button className="btn small" onClick={() => sortBy((t) => t.idx)}>Index</button>
          <button className="btn small" onClick={() => sortBy((t) => -t.wab)}>WAB</button>
          <button className="btn small" onClick={() => sortBy((t) => t.sor_rank)}>SOR</button>
          <button className="btn small" onClick={() => sortBy((t) => -t.score, true)}>Model{u.live && !u.actual ? "" : " (assisted)"}</button>
        </div>
        <div className="seed-board">
          {ranked.map((id, i) => {
            const t = u.byId.get(id)!;
            return (
              <div key={id} className={`seed-row ${drag === i ? "dragging" : ""} ${i < u.fmt.teams ? "top12" : ""}`} draggable
                onDragStart={() => setDrag(i)} onDragOver={(e) => e.preventDefault()} onDrop={() => { if (drag !== null) move(drag, i); setDrag(null); }}>
                <span className="grip">⋮⋮</span>
                <input className="pos-input" type="number" min={1} max={ranked.length} defaultValue={i + 1} key={`${id}-${i}`}
                  onBlur={(e) => move(i, Number(e.target.value) - 1)} onKeyDown={(e) => e.key === "Enter" && (e.target as HTMLInputElement).blur()} />
                <span className="seed-team">{blind ? <span className="blind-name">{alias.get(id)}</span> : <TeamTag t={t} size={18} sub={<>{t.conf}{champs.has(id) && <span className="aq"> ★</span>}</>} />}</span>
                <span className="seed-stats">{rec(t.w, t.l)} · Idx {t.idx}</span>
                <span className="arrows">
                  <button onClick={() => move(i, i - 1)}>▲</button>
                  <button onClick={() => move(i, i + 1)}>▼</button>
                  <button title="Remove" onClick={() => setRanked(ranked.filter((x) => x !== id))}>✕</button>
                </span>
              </div>
            );
          })}
          {ranked.length < 25 && <p className="muted small">Add {25 - ranked.length} more from the board.</p>}
        </div>
      </div>

      <div className="panel champs-panel">
        <h3>Conference champions {u.champsFixed && <span className="muted">(locked: these are the real ones)</span>}</h3>
        <div className="champ-grid">
          {confs.map((c) => {
            const id = state.champs[c];
            const t = id ? u.byId.get(id) : undefined;
            if (u.champsFixed) return <div key={c} className="champ-row"><span className="race-conf">{c}</span>{t ? <TeamTag t={t} size={18} /> : <span className="muted">no champion</span>}</div>;
            const opts = u.teams.filter((x) => x.conf === c).sort((a, b) => b.cw - b.cl - (a.cw - a.cl) || a.idx - b.idx);
            return (
              <div key={c} className="champ-row">
                <span className="race-conf">{c}</span><Logo t={t} size={18} />
                <select value={id ?? ""} onChange={(e) => save({ ...state, champs: { ...state.champs, [c]: e.target.value }, picks: {} })}>
                  {opts.map((x) => <option key={x.id} value={x.id}>{x.name} ({rec(x.cw, x.cl)})</option>)}
                </select>
              </div>
            );
          })}
        </div>
      </div>
      {ranked.length === 25 && <p className="center"><button className="btn big" onClick={() => save({ ...state, step: "field" })}>Ranking set. See the field →</button></p>}
    </div>
  );
}

// --------------------------------------------------------------------------- 2. field

function FieldStep({ u, state, save, onOpen }: StepProps) {
  const field = fieldOf(u, state.ranked, state.champs);
  const champs = new Set(Object.values(state.champs));
  const autos = [...state.ranked, ...u.teams.filter((t) => !state.ranked.includes(t.id)).sort((a, b) => a.idx - b.idx).map((t) => t.id)]
    .filter((t) => champs.has(t)).slice(0, 5);
  const rank = (id: string) => { const i = state.ranked.indexOf(id); return i < 0 ? "NR" : `#${i + 1}`; };
  const nT = u.fmt.teams, nB = u.fmt.byes;
  const bumped = state.ranked.slice(0, nT).filter((t) => !field.includes(t));
  const next = state.ranked.slice(nT).filter((t) => !field.includes(t)).slice(0, 3);
  return (
    <div>
      <p className="hint">
        The CFP rules applied to your ranking: the five highest-ranked conference champions get in, then the {nT - 5} highest-ranked other teams.
        {u.rules === "2024" ? " In 2024 the four highest-ranked champions also took seeds 1-4 and the byes." : ` Seeds follow your ranking straight down; the top ${nB} get first-round byes.`} Want a different field? Go back and re-rank.
      </p>
      <div className="two-col">
        <div className="panel">
          <h3>Your field</h3>
          <table className="rankings seedlist">
            <thead><tr><th>Seed</th><th className="left">Team</th><th>Your rank</th><th>How</th><th>W-L</th></tr></thead>
            <tbody>
              {field.map((id, i) => (
                <tr key={id} className={`team-row ${i === nB ? "line-break" : ""}`} onClick={() => onOpen(id)}>
                  <td className="num seed-cell">{i + 1}{i < nB && <sup title="First-round bye">BYE</sup>}</td>
                  <td className="team-cell"><TeamTag t={u.byId.get(id)} sub={u.byId.get(id)?.conf} /></td>
                  <td className="num">{rank(id)}</td>
                  <td className="left">{autos.includes(id) ? <span className="aq">★ champion</span> : "at-large"}</td>
                  <td className="num">{rec(u.byId.get(id)!.w, u.byId.get(id)!.l)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <div className="side-stack">
          <div className="panel">
            <h3>Left out</h3>
            {bumped.map((id) => <div key={id}><TeamTag t={u.byId.get(id)} size={18} sub={`${rank(id)} · bumped by a lower-ranked champion`} /></div>)}
            {next.map((id) => <div key={id}><TeamTag t={u.byId.get(id)} size={18} sub={`${rank(id)} · next in line`} /></div>)}
          </div>
          <div className="panel">
            <h3>Automatic bids</h3>
            {autos.map((id) => <div key={id}><TeamTag t={u.byId.get(id)} size={18} sub={`${u.byId.get(id)?.conf} champion · ${rank(id)}`} /></div>)}
          </div>
        </div>
      </div>
      <PlayoffBracket u={u} field={field} showProbs onTeam={onOpen} />
      <p className="center"><button className="btn big" onClick={() => save({ ...state, step: "picks" })}>Looks right. Fill it out →</button></p>
    </div>
  );
}

// --------------------------------------------------------------------------- 3. picks

function PicksStep({ u, state, save }: Omit<StepProps, "onOpen">) {
  const field = fieldOf(u, state.ranked, state.champs);
  const sh = shapeFor(u.fmt);
  const picks = prunePicks(sh, field, state.picks);
  const setPicks = (p: Picks) => save({ ...state, picks: prunePicks(sh, field, p) });
  const auto = (random: boolean) => {
    const p: Picks = {};
    for (const g of sh.ids) {
      const s = sides(sh, field, g, p);
      if (!s.a || !s.b) continue;
      const pa = gameProb(sh, g, s, u.byId, u.sd, u.hca) ?? 0.5;
      p[g] = (random ? Math.random() < pa : pa >= 0.5) ? s.a : s.b;
    }
    setPicks(p);
  };
  const isReal = u.actual && u.actual.seeds.size === field.length && field.every((t, i) => u.actual!.seeds.get(t) === i + 1);
  const results = isReal ? realWinners(sh, field, u.sites) : undefined;
  return (
    <div>
      <div className="controls">
        <span className="muted">{Object.keys(picks).length}/{sh.ids.length} games picked</span>
        <button className="btn small" onClick={() => auto(false)}>Pick every favorite</button>
        <button className="btn small" onClick={() => auto(true)}>Simulate (by the odds)</button>
        <button className="btn ghost small" onClick={() => setPicks({})}>Clear</button>
      </div>
      <p className="hint">Click a team to advance it. Percentages are win odds from Summit power ratings (the first round is at the higher seed's stadium).{results && Object.keys(results).length > 0 && " Your field matches the real one, so finished games show ✓ or ✗."}</p>
      <PlayoffBracket u={u} field={field} picks={picks} results={results} onPick={(g: GameId, t: string) => setPicks({ ...picks, [g]: t })} showProbs />
      <p className="center"><button className="btn big" onClick={() => save({ ...state, picks, step: "grade" })}>Grade my committee work →</button></p>
    </div>
  );
}

// --------------------------------------------------------------------------- 4. grade

function GradeStep({ u, state }: { u: Universe; state: Saved }) {
  const report = useMemo(() => {
    const index = [...u.teams].sort((a, b) => a.idx - b.idx).slice(0, 25).map((t) => t.id);
    const bench = [{ name: "Index Robot", ranked: index }];
    if (u.actual) bench.unshift({ name: "Summit Committee model", ranked: u.modelOrder.slice(0, 25) });
    return gradeProjection(u, state, bench);
  }, [u, state]);
  return <ReportCard u={u} r={report} assisted={state.assisted} />;
}
