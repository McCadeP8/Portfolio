import { useEffect, useMemo, useState } from "react";
import type { Ctx, SeasonKey } from "../CbbApp";
import { FF_PAIRINGS, allGameIds, gameSides, matchup, prunePicks, seedLines, type Picks } from "../bracket";
import { BracketView } from "../BracketView";
import { SeedGrid } from "../SeedGrid";
import { gradeBracket, makeBracket, type UserBracket } from "../grade";
import type { LiveTeam, Sheet, Universe } from "../types";
import { Logo, RankChip, TeamTag, Toggle, pct, rec, sgn } from "../ui";
import { SeasonPicker, TeamModal } from "./SheetsTab";
import { METRICS } from "./CompareTab";
import { ReportCard } from "./ReportCard";

type Step = "field" | "seed" | "bracket" | "picks" | "grade";
interface Saved extends UserBracket { atLarge: string[]; assisted: boolean; step: Step; blind: boolean }

const KEY = (k: SeasonKey) => `summit-lab-${k}`;

function netOrder(u: Universe, ids: string[]) {
  return [...ids].sort((a, b) => (u.byId.get(a)?.net ?? 999) - (u.byId.get(b)?.net ?? 999));
}

function fresh(u: Universe, start: "model" | "net" | "blank"): Saved {
  const autos = { ...u.autos };
  const champs = new Set(Object.values(autos));
  let atLarge: string[] = [];
  let order: string[];
  if (start === "model") {
    atLarge = u.modelOrder.filter((t) => !champs.has(t));
    order = [...u.modelOrder];
  } else {
    if (start === "net") atLarge = u.teams.filter((t) => !champs.has(t.id)).sort((a, b) => a.net - b.net).slice(0, u.format.at_large).map((t) => t.id);
    order = netOrder(u, [...champs, ...atLarge]);
  }
  return { autos, atLarge, order, overrides: {}, picks: {}, assisted: start === "model" && !u.live, step: "field", blind: false };
}

/** Keep the user's order for teams still in the field; new teams slot in by NET. */
function normalizeOrder(u: Universe, order: string[], field: string[]): string[] {
  const inField = new Set(field);
  const out = order.filter((t) => inField.has(t));
  for (const t of field) {
    if (out.includes(t)) continue;
    const net = u.byId.get(t)?.net ?? 999;
    const at = out.findIndex((x) => (u.byId.get(x)?.net ?? 999) > net);
    if (at < 0) out.push(t); else out.splice(at, 0, t);
  }
  return out;
}

export function BuilderTab({ ctx }: { ctx: Ctx }) {
  const [season, setSeason] = useState<SeasonKey>("live");
  const u = ctx.universe(season);
  const [state, setState] = useState<Saved | null>(null);
  const [open, setOpen] = useState<string | null>(null);

  useEffect(() => {
    if (!u) return;
    try {
      const raw = localStorage.getItem(KEY(season));
      if (raw) { setState(JSON.parse(raw)); return; }
    } catch { /* ignore */ }
    setState(fresh(u, u.live ? "model" : "blank"));
  }, [u, season]);

  const save = (s: Saved) => { setState(s); localStorage.setItem(KEY(season), JSON.stringify(s)); };

  if (!u || !state) {
    return (
      <div>
        <div className="controls"><h2>Bracket Lab</h2><SeasonPicker value={season} onChange={setSeason} ctx={ctx} /></div>
        <p className="meta">Loading season…</p>
      </div>
    );
  }

  const champs = Object.values(state.autos);
  const field = [...champs, ...state.atLarge];
  const order = normalizeOrder(u, state.order, field);
  const ub: UserBracket = { ...state, order };
  const complete = state.atLarge.length === u.format.at_large && champs.length === u.format.autos;

  const steps: [Step, string][] = [["field", "1 · Pick the field"], ["seed", "2 · Seed it"], ["bracket", "3 · Bracket it"], ["picks", "4 · Fill it out"], ["grade", "5 · Grade it"]];

  return (
    <div>
      <div className="controls">
        <h2>Bracket Lab</h2>
        <SeasonPicker value={season} onChange={(k) => { setState(null); setSeason(k); }} ctx={ctx} />
        <span className="muted">Start over from:</span>
        <button className="btn small" onClick={() => save(fresh(u, "blank"))}>Blank</button>
        <button className="btn small" onClick={() => save(fresh(u, "net"))}>NET order</button>
        <button className="btn small" onClick={() => save(fresh(u, "model"))}>{u.live ? "Summit projection" : "Summit model (assisted)"}</button>
      </div>
      <p className="hint">
        {u.live
          ? <>Build the first 76-team bracket: 32 conference champions, 44 at-larges, a 1-76 seed list, then the bracket with its 12 Opening Round games. Until Selection Sunday you're graded against the Summit Committee's projection.</>
          : <>Time machine: it's Selection Sunday {u.season}. You see every résumé exactly as the committee did. The conference champions are locked in; pick the {u.format.at_large} at-larges and seed the {u.format.teams}-team field, then get graded against what the real committee did{u.actual?.hasResults ? ", and score your picks against the real tournament" : ""}.</>}
      </p>

      <nav className="steps">
        {steps.map(([s, l]) => (
          <button key={s} className={state.step === s ? "on" : ""} onClick={() => save({ ...state, order, step: s })}
            disabled={s !== "field" && !complete}>{l}</button>
        ))}
        <span className="steps-status">{champs.length}/{u.format.autos} champions · {state.atLarge.length}/{u.format.at_large} at-larges{state.assisted && <span className="assisted"> · model-assisted</span>}</span>
      </nav>

      {state.step === "field" && <FieldStep u={u} state={state} order={order} save={save} onOpen={setOpen} live={u.live ? ctx.live.projected.champOdds : null} />}
      {state.step === "seed" && complete && <SeedStep u={u} state={state} order={order} save={save} onOpen={setOpen} />}
      {state.step === "bracket" && complete && <BracketStep u={u} state={state} order={order} save={save} onOpen={setOpen} />}
      {state.step === "picks" && complete && <PicksStep u={u} state={state} order={order} save={save} />}
      {state.step === "grade" && complete && <GradeStep u={u} ub={ub} state={state} />}
      {open && <TeamModal u={u} id={open} ctx={ctx} onClose={() => setOpen(null)} onTeam={setOpen} />}
    </div>
  );
}

interface StepProps { u: Universe; state: Saved; order: string[]; save: (s: Saved) => void; onOpen: (id: string) => void }

// --------------------------------------------------------------------------- 1. field

function FieldStep({ u, state, order, save, onOpen, live }: StepProps & { live: Record<string, Record<string, number>> | null }) {
  const [cmp, setCmp] = useState<string[]>([]);
  const [showAll, setShowAll] = useState(false);
  const champs = new Set(Object.values(state.autos));
  const chosen = new Set(state.atLarge);
  const pool = u.teams.filter((t) => !champs.has(t.id)).sort((a, b) => a.net - b.net);
  const shown = showAll ? pool : pool.slice(0, 90);
  const confs = [...new Set(u.teams.map((t) => t.conf))].sort();
  const blind = state.blind;
  const alias = useMemo(() => new Map(pool.map((t, i) => [t.id, `#${(i * 7919 % 997).toString(36).toUpperCase()}`])), [pool]);

  const toggle = (id: string) => {
    const next = chosen.has(id) ? state.atLarge.filter((x) => x !== id) : state.atLarge.length < u.format.at_large ? [...state.atLarge, id] : state.atLarge;
    save({ ...state, atLarge: next, order: normalizeOrder(u, order, [...champs, ...next]) });
  };
  const setChamp = (conf: string, id: string) => {
    const autos = { ...state.autos, [conf]: id };
    const atLarge = state.atLarge.filter((x) => x !== id);
    save({ ...state, autos, atLarge, order: normalizeOrder(u, order, [...Object.values(autos), ...atLarge]) });
  };
  const cmpTeams = cmp.map((i) => u.byId.get(i)!).filter(Boolean);

  return (
    <div className="field-step">
      <div className="panel champs-panel">
        <h3>Conference champions {u.autosFixed && <span className="muted">(locked: these are the real ones)</span>}</h3>
        <div className="champ-grid">
          {confs.map((c) => {
            const id = state.autos[c];
            const t = id ? u.byId.get(id) : undefined;
            if (u.autosFixed || !live) {
              return <div key={c} className="champ-row"><span className="race-conf">{c}</span><TeamTag t={t} size={18} /></div>;
            }
            const odds = live[c] ?? {};
            const opts = u.teams.filter((x) => x.conf === c).sort((a, b) => (odds[b.id] ?? 0) - (odds[a.id] ?? 0) || b.sel - a.sel);
            return (
              <div key={c} className="champ-row">
                <span className="race-conf">{c}</span>
                <Logo t={t} size={18} />
                <select value={id ?? ""} onChange={(e) => setChamp(c, e.target.value)}>
                  {opts.map((x) => <option key={x.id} value={x.id}>{x.name}{odds[x.id] ? ` (${pct(odds[x.id])})` : ""}</option>)}
                </select>
              </div>
            );
          })}
        </div>
      </div>

      <div className="panel">
        <div className="controls">
          <h3>At-large board <span className={state.atLarge.length === u.format.at_large ? "pos" : "neg"}>{state.atLarge.length}/{u.format.at_large}</span></h3>
          <label className="check"><input type="checkbox" checked={blind} onChange={(e) => save({ ...state, blind: e.target.checked })} /> Blind résumés (hide names)</label>
          <button className="btn small" onClick={() => save({ ...state, atLarge: [], order: normalizeOrder(u, order, [...champs]) })}>Clear at-larges</button>
        </div>
        <p className="muted small">Sorted by NET. Check a team to give it a bid. Tick ⚖ on up to four teams to compare them side by side.</p>
        {cmpTeams.length > 0 && (
          <div className="mini-cmp">
            <table className="rankings cmp-table">
              <thead><tr><th className="left">⚖</th>{cmpTeams.map((t) => <th key={t.id}>{blind ? alias.get(t.id) : t.name} <button className="link" onClick={() => setCmp(cmp.filter((x) => x !== t.id))}>×</button></th>)}</tr></thead>
              <tbody>
                {METRICS.slice(0, 13).map((m) => {
                  const vals = cmpTeams.map((t) => m.v(t));
                  const ok = vals.filter((x): x is number => x != null);
                  const best = ok.length > 1 ? (m.better === "hi" ? Math.max(...ok) : Math.min(...ok)) : null;
                  return <tr key={m.label}><td className="left">{m.label}</td>{cmpTeams.map((t, i) => <td key={t.id} className={`num ${vals[i] === best ? "best" : ""}`}>{m.f(t)}</td>)}</tr>;
                })}
              </tbody>
            </table>
          </div>
        )}
        <div className="table-wrap">
          <table className="rankings board">
            <thead>
              <tr><th>Bid</th><th>⚖</th><th className="left">Team</th><th>NET</th><th>W-L</th><th>Road/N</th><th>Q1</th><th>Q2</th><th>Q3/Q4 L</th><th>WAB</th><th>SOR</th><th>SOS</th><th>NC SOS</th>{u.live && <th>Model bid</th>}</tr>
            </thead>
            <tbody>
              {shown.map((t) => (
                <tr key={t.id} className={`team-row ${chosen.has(t.id) ? "chosen" : ""}`} onClick={() => toggle(t.id)}>
                  <td><input type="checkbox" readOnly checked={chosen.has(t.id)} /></td>
                  <td onClick={(e) => { e.stopPropagation(); setCmp(cmp.includes(t.id) ? cmp.filter((x) => x !== t.id) : [...cmp, t.id].slice(-4)); }}>
                    <input type="checkbox" readOnly checked={cmp.includes(t.id)} />
                  </td>
                  <td className="team-cell" onClick={(e) => { if (!blind) { e.stopPropagation(); onOpen(t.id); } }}>
                    {blind ? <span className="blind-name">{alias.get(t.id)} <span className="muted">{["Big Ten", "SEC", "Big 12", "ACC", "Big East"].includes(t.conf) ? "power conf." : "other conf."}</span></span>
                      : <TeamTag t={t} size={18} sub={t.conf} />}
                  </td>
                  <td className="num"><RankChip r={t.net} /></td>
                  <td className="num">{rec(t.w, t.l)}</td>
                  <td className="num">{rec(t.rnw, t.rnl)}</td>
                  <td className="num">{rec(t.q1w, t.q1l)}</td>
                  <td className="num">{rec(t.q2w, t.q2l)}</td>
                  <td className="num">{t.badl}</td>
                  <td className="num">{sgn(t.wab, 1)}</td>
                  <td className="num"><RankChip r={t.sor_rank} /></td>
                  <td className="num"><RankChip r={t.sos_rank} /></td>
                  <td className="num"><RankChip r={t.ncsos_rank} /></td>
                  {u.live && <td className="num">{pct((t as LiveTeam).proj.bid)}</td>}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        {!showAll && <p className="center"><button className="btn mt" onClick={() => setShowAll(true)}>Show all {pool.length} teams</button></p>}
      </div>
      {state.atLarge.length === u.format.at_large && (
        <p className="center"><button className="btn big" onClick={() => save({ ...state, order, step: "seed" })}>Field set. Seed it →</button></p>
      )}
    </div>
  );
}

// --------------------------------------------------------------------------- 2. seed list

function SeedStep({ u, state, order, save, onOpen }: StepProps) {
  const [drag, setDrag] = useState<number | null>(null);
  const champs = new Set(Object.values(state.autos));
  const slots = seedLines(order, champs, u.format.play_auto, u.format.play_al);
  const lineOf = new Map<string, number>();
  const pin = new Set<string>();
  slots.forEach((s) => s.teams.forEach((t) => { lineOf.set(t, s.line); if (s.playin) pin.add(t); }));
  const move = (from: number, to: number) => {
    if (to < 0 || to >= order.length || from === to) return;
    const o = [...order];
    const [x] = o.splice(from, 1);
    o.splice(to, 0, x!);
    save({ ...state, order: o, overrides: {} });
  };
  const sortBy = (f: (t: Sheet) => number, assisted = false) =>
    save({ ...state, order: [...order].sort((a, b) => f(u.byId.get(a)!) - f(u.byId.get(b)!)), overrides: {}, assisted: state.assisted || (assisted && !u.live) });

  return (
    <div>
      <div className="controls">
        <span className="muted">Sort the whole list by:</span>
        <button className="btn small" onClick={() => sortBy((t) => t.net)}>NET</button>
        <button className="btn small" onClick={() => sortBy((t) => -t.wab)}>WAB</button>
        <button className="btn small" onClick={() => sortBy((t) => t.sor_rank)}>SOR</button>
        <button className="btn small" onClick={() => sortBy((t) => t.em_rank)}>Efficiency</button>
        <button className="btn small" onClick={() => sortBy((t) => -t.seed, true)}>Summit model{u.live ? "" : " (assisted)"}</button>
      </div>
      <p className="hint">Drag rows, use the arrows, or type a new spot. Seed lines and Opening Round pairs update as you go: the lowest {u.format.play_auto} champions and lowest {u.format.play_al} at-larges play in, paired with their neighbor on the list.</p>
      <div className="seed-board">
        {order.map((id, i) => {
          const t = u.byId.get(id)!;
          const line = lineOf.get(id)!;
          const newLine = i === 0 || lineOf.get(order[i - 1]!) !== line;
          return (
            <div key={id}>
              {newLine && <div className="line-head">{line} seeds</div>}
              <div className={`seed-row ${drag === i ? "dragging" : ""} ${pin.has(id) ? "playin" : ""}`} draggable
                onDragStart={() => setDrag(i)} onDragOver={(e) => e.preventDefault()}
                onDrop={() => { if (drag !== null) move(drag, i); setDrag(null); }}>
                <span className="grip">⋮⋮</span>
                <input className="pos-input" type="number" min={1} max={order.length} defaultValue={i + 1} key={`${id}-${i}`}
                  onBlur={(e) => move(i, Number(e.target.value) - 1)} onKeyDown={(e) => e.key === "Enter" && (e.target as HTMLInputElement).blur()} />
                <span className="seed-line">{line}</span>
                <span className="seed-team" onClick={() => onOpen(id)}><TeamTag t={t} size={20} sub={<>{t.conf}{champs.has(id) && <span className="aq"> ★ AQ</span>}{pin.has(id) && <span className="or-tag"> Opening Round</span>}</>} /></span>
                <span className="seed-stats">NET <b>{t.net}</b> · {rec(t.w, t.l)} · Q1 {rec(t.q1w, t.q1l)} · WAB {sgn(t.wab, 1)} · SOR {t.sor_rank}</span>
                <span className="arrows">
                  <button onClick={() => move(i, i - 1)}>▲</button>
                  <button onClick={() => move(i, i + 1)}>▼</button>
                  <button title="Up a full line" onClick={() => move(i, i - 4)}>⏫</button>
                  <button title="Down a full line" onClick={() => move(i, i + 4)}>⏬</button>
                </span>
              </div>
            </div>
          );
        })}
      </div>
      <p className="center"><button className="btn big" onClick={() => save({ ...state, order, step: "bracket" })}>Seeds set. Bracket it →</button></p>
      <SeedGrid u={u} slots={slots} autos={champs} title={`My ${u.live ? "" : `${u.season} `}seed list`} />
    </div>
  );
}

// --------------------------------------------------------------------------- 3. bracket

function BracketStep({ u, state, order, save, onOpen }: StepProps) {
  const b = useMemo(() => makeBracket(u, order, state.autos, state.overrides, { oneSeeds: state.oneSeeds, ff: state.ff }), [u, order, state.autos, state.overrides, state.oneSeeds, state.ff]);
  const [mv, setMv] = useState("");
  const slots = seedLines(order, new Set(Object.values(state.autos)), u.format.play_auto, u.format.play_al);
  const slotOf = (id: string) => slots.find((s) => s.teams.includes(id));
  return (
    <div>
      <p className="hint">
        The bracketing engine places your seed list using the committee's rules: S-curve balance, conference mates kept apart, the top four teams of a
        conference in different regions{u.live ? ", protected seeds sent close to home, and no team at its own home site" : ""}. Move a team to another region if you disagree.
      </p>
      <div className="controls">
        <select value={mv} onChange={(e) => setMv(e.target.value)}>
          <option value="">Move a team…</option>
          {order.filter((t) => (slotOf(t)?.line ?? 1) > 1).map((t) => <option key={t} value={t}>{slotOf(t)?.line} · {u.byId.get(t)?.name}</option>)}
        </select>
        {mv && b.regions.map((r, i) => (
          <button key={r.name} className={`btn small ${b.regionOf.get(mv) === i ? "on" : ""}`}
            onClick={() => save({ ...state, order, overrides: { ...state.overrides, [slotOf(mv)!.slot]: i }, picks: {} })}>{r.name}</button>
        ))}
        {(Object.keys(state.overrides).length > 0 || state.oneSeeds || state.ff) && <button className="btn ghost small" onClick={() => save({ ...state, order, overrides: {}, oneSeeds: undefined, ff: undefined, picks: {} })}>Reset regions</button>}
      </div>
      <div className="controls ones">
        <span className="muted">1 seeds:</span>
        {b.regions.map((r, rank) => {
          const id = r.byLine[0]?.teams[0];
          const t = id ? u.byId.get(id) : undefined;
          return (
            <label key={rank} className="one-pick">
              <span className="muted small">#{rank + 1}</span> <Logo t={t} size={18} /> {t?.name}
              <select value={r.name} onChange={(e) => {
                const want = e.target.value;
                const cur: Record<number, string> = Object.fromEntries(b.regions.map((x, i) => [i, x.name]));
                const other = Object.entries(cur).find(([, n]) => n === want)?.[0];
                if (other !== undefined) cur[Number(other)] = r.name;
                cur[rank] = want;
                save({ ...state, order, oneSeeds: cur, picks: {} });
              }}>
                {u.regions.map((n) => <option key={n} value={n}>{n}</option>)}
              </select>
            </label>
          );
        })}
      </div>
      <div className="controls ones">
        <span className="muted">Final Four pairings:</span>
        {FF_PAIRINGS.map((pr, i) => pr.flat().every((n) => u.regions.includes(n)) && (
          <button key={i} className={`btn small ${(state.ff ?? 0) === i ? "on" : ""}`} onClick={() => save({ ...state, order, ff: i, picks: {} })}>
            {pr.map((h) => h.join(" v ")).join("  ·  ")}
          </button>
        ))}
      </div>
      {b.issues.length > 0 && <div className="issues">{b.issues.map((x, i) => <div key={i}>⚠ {x}</div>)}</div>}
      <BracketView u={u} b={b} onTeam={onOpen} showProbs title="My bracket" />
      <p className="center"><button className="btn big" onClick={() => save({ ...state, order, step: "picks" })}>Looks right. Fill it out →</button></p>
    </div>
  );
}

// --------------------------------------------------------------------------- 4. picks

function PicksStep({ u, state, order, save }: Omit<StepProps, "onOpen">) {
  const b = useMemo(() => makeBracket(u, order, state.autos, state.overrides, { oneSeeds: state.oneSeeds, ff: state.ff }), [u, order, state.autos, state.overrides, state.oneSeeds, state.ff]);
  const picks = state.picks;
  const setPicks = (p: Picks) => save({ ...state, order, picks: prunePicks(b, p) });
  const pick = (gid: string, team: string) => {
    const p = { ...picks, [gid]: team };
    // picking one half of an unplayed Opening Round pair also decides that game
    const og = b.opening.find((o) => o.slot.teams.includes(team));
    if (og && !gid.startsWith("OR-")) p[og.key] = team;
    setPicks(p);
  };
  const auto = (random: boolean) => {
    const p: Picks = {};
    for (const id of allGameIds(b)) {
      const [a, c] = gameSides(b, id, p);
      if (a.length !== 1 || c.length !== 1) continue;
      const ta = u.byId.get(a[0]!)!, tc = u.byId.get(c[0]!)!;
      const pa = matchup(ta, tc, u.sd).p;
      p[id] = (random ? Math.random() < pa : pa >= 0.5) ? a[0]! : c[0]!;
    }
    setPicks(p);
  };
  const done = Object.keys(picks).length, total = allGameIds(b).length;
  return (
    <div>
      <div className="controls">
        <span className="muted">{done}/{total} games picked</span>
        <button className="btn small" onClick={() => auto(false)}>Pick every favorite</button>
        <button className="btn small" onClick={() => auto(true)}>Simulate (by the odds)</button>
        <button className="btn ghost small" onClick={() => setPicks({})}>Clear</button>
      </div>
      <p className="hint">Click a team to advance it. Percentages are each team's chance to win that game, from adjusted efficiency and tempo on a neutral floor.</p>
      <BracketView u={u} b={b} picks={picks} onPick={pick} showProbs />
      <p className="center"><button className="btn big" onClick={() => save({ ...state, order, step: "grade" })}>Grade my bracket →</button></p>
    </div>
  );
}

// --------------------------------------------------------------------------- 5. grade

function GradeStep({ u, ub, state }: { u: Universe; ub: UserBracket; state: Saved }) {
  const report = useMemo(() => {
    const b = makeBracket(u, ub.order, ub.autos, ub.overrides, { oneSeeds: ub.oneSeeds, ff: ub.ff });
    const champs = new Set(Object.values(u.autos));
    const robotAl = u.teams.filter((t) => !champs.has(t.id)).sort((a, c) => a.net - c.net).slice(0, u.format.at_large).map((t) => t.id);
    const robot = netOrder(u, [...champs, ...robotAl]);
    const bench = u.live ? [{ name: "NET Robot", order: robot }] : [{ name: "Summit Committee model", order: u.modelOrder }, { name: "NET Robot", order: robot }];
    return gradeBracket(u, ub, b, bench);
  }, [u, ub]);
  return <ReportCard u={u} r={report} assisted={state.assisted} />;
}
