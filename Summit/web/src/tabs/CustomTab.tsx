import { Fragment, useDeferredValue, useEffect, useMemo, useState } from "react";
import { rateSeason } from "../engine/rating";
import { currentWeek, playedWeeks, throughWeek, weekLabel } from "../engine/season";
import type { SeasonData } from "../engine/types";
import {
  DEFAULT_CUSTOM, INGREDIENTS, PRESETS, customRank, spearman,
  type CustomRow, type CustomSettings, type WeightKey,
} from "../engine/custom";
import { buildBracket } from "../engine/playoff";
import { fmtRec } from "../components/format";
import { TeamLogo } from "../components/Logo";

type Result = ReturnType<typeof rateSeason>;
const STORE = "summit.custom.v1";

function load(): CustomSettings {
  try {
    const s = JSON.parse(localStorage.getItem(STORE) ?? "null");
    return s ? { ...DEFAULT_CUSTOM, ...s } : DEFAULT_CUSTOM;
  } catch { return DEFAULT_CUSTOM; }
}

function Slider({ label, help, value, min, max, step, fmt, onChange }: {
  label: string; help: string; value: number; min: number; max: number; step: number;
  fmt?: (v: number) => string; onChange: (v: number) => void;
}) {
  return (
    <label className={`knob${value === 0 && min === 0 ? " off" : ""}`} title={help}>
      <span className="knob-head"><span>{label}</span><b>{fmt ? fmt(value) : value}</b></span>
      <input type="range" min={min} max={max} step={step} value={value} onChange={(e) => onChange(Number(e.target.value))} />
    </label>
  );
}

function Toggle({ label, help, value, onChange }: { label: string; help: string; value: boolean; onChange: (v: boolean) => void }) {
  return (
    <label className="toggle" title={help}>
      <input type="checkbox" checked={value} onChange={(e) => onChange(e.target.checked)} />
      <span>{label}</span>
    </label>
  );
}

const fmtRaw = (k: WeightKey, v: number) =>
  k === "wWinPct" || k === "wAts" ? `${(v * 100).toFixed(0)}%`
  : k === "wUnbeaten" ? (v ? "yes" : "no")
  : k === "wChamp" ? (v === 1 ? "yes" : v ? "in title game" : "no")
  : Math.abs(v) >= 10 ? v.toFixed(0) : v.toFixed(1);

export function CustomTab({ data, result }: { data: SeasonData; result: Result }) {
  const [s, setS] = useState<CustomSettings>(load);
  const [limit, setLimit] = useState(25);
  const [open, setOpen] = useState<string | null>(null);
  useEffect(() => { localStorage.setItem(STORE, JSON.stringify(s)); }, [s]);
  const set = <K extends keyof CustomSettings>(k: K, v: CustomSettings[K]) => setS((p) => ({ ...p, [k]: v }));

  // "Rankings through week X": later games are hidden; midseason, title games don't exist yet.
  const weeks = useMemo(() => playedWeeks(data), [data]);
  const nowWeek = currentWeek(data);
  const [week, setWeek] = useState(nowWeek);
  const midseason = week < nowWeek;
  const wdata = useMemo(() => throughWeek(data, week), [data, week]);
  const wofficial = useMemo(() => (midseason ? rateSeason(wdata) : result), [midseason, wdata, result]);
  const remaining = useMemo(() => wdata.games.filter((g) => !g.done).length, [wdata]);

  const ds = useDeferredValue(s);
  const rows = useMemo(() => customRank(wdata, wofficial, ds), [wdata, wofficial, ds]);
  const bracket = useMemo(() => buildBracket(wdata, rows.map((r) => r.team)), [wdata, rows]);
  const rho = spearman(rows);
  const overlap = rows.slice(0, 25).filter((r) => r.official.rank <= 25).length;
  const preset = PRESETS.find((p) => JSON.stringify({ ...p.s, sosFuture: s.sosFuture }) === JSON.stringify(s));
  const active = INGREDIENTS.filter((x) => s[x.key] > 0);
  const disagree = [...rows].filter((r) => r.team.rank <= 40 || r.official.rank <= 40)
    .sort((a, b) => Math.abs(b.team.rank - b.official.rank) - Math.abs(a.team.rank - a.official.rank)).slice(0, 8);

  const randomize = () => setS((p) => {
    const next = { ...p };
    for (const { key } of INGREDIENTS) next[key] = Math.random() < 0.45 ? 0 : Math.round(Math.random() * 10);
    next.marginCap = 7 + Math.round(Math.random() * 45);
    next.marginCurve = Math.round(Math.random() * 10) / 10;
    next.recency = Math.round(Math.random() * 20) / 10;
    return next;
  });

  return (
    <section>
      <div className="controls">
        <h2>Custom Rankings</h2>
        <button className="btn" onClick={randomize}>🎲 Randomize</button>
        <button className="btn" onClick={() => setS(DEFAULT_CUSTOM)}>Reset</button>
      </div>
      <p className="hint">
        Build your own formula. Pick a starting point, then drag anything. The ranking re-runs on every
        change and is saved in this browser. Hover a control for what it does.
      </p>

      <div className="week-slider panel custom-week">
        <div className="week-label">
          Rankings through <b>{weekLabel(week, data)}</b>{midseason ? "" : " (current)"}
        </div>
        <input type="range" min={0} max={weeks.length - 1} step={1} value={weeks.indexOf(week)} aria-label="Through week"
          onChange={(e) => setWeek(weeks[Number(e.target.value)]!)} />
        <div className="week-ticks">
          {weeks.map((w) => (
            <button key={w} className={w === week ? "on" : ""} onClick={() => setWeek(w)}>{weekLabel(w, data).replace("Week ", "")}</button>
          ))}
        </div>
        <div className="week-foot">
          <Toggle label={`Include remaining schedule in SOS (${remaining} game${remaining === 1 ? "" : "s"} left)`}
            help="On: strength of schedule averages every opponent on the full schedule, played or not. Off: only games played so far."
            value={s.sosFuture} onChange={(v) => set("sosFuture", v)} />
          {midseason && (
            <span className="meta-small">
              Midseason view: conference title games are ignored (they aren't scheduled until the regular
              season ends), so each conference's champion is its top-ranked team. "vs Summit" compares
              to Summit's ranking after {weekLabel(week, data)}.
            </span>
          )}
        </div>
      </div>

      <div className="preset-row">
        {PRESETS.map((p) => (
          <button key={p.id} className={`preset${preset?.id === p.id ? " on" : ""}`} onClick={() => setS({ ...p.s, sosFuture: s.sosFuture })} title={p.blurb}>
            {p.label}
          </button>
        ))}
        <span className="meta-small preset-blurb">{preset ? preset.blurb : "Your own mix."}</span>
      </div>

      <div className="custom-layout">
        <aside className="panel knobs">
          <h3>What goes into the ranking</h3>
          <p className="meta-small">Weights 0–10. Every ingredient is put on the same scale first, so equal weights mean equal pull.</p>
          {INGREDIENTS.map((x) => (
            <Fragment key={x.key}>
              <Slider label={x.label} help={x.help} value={s[x.key]} min={0} max={10} step={1} onChange={(v) => set(x.key, v)} />
              {x.key === "wQuality" && s.wQuality > 0 && (
                <Slider label="↳ counts as quality: top" help="Beating a team ranked this high or better is a quality win."
                  value={s.qualityTop} min={5} max={50} step={5} onChange={(v) => set("qualityTop", v)} />
              )}
              {x.key === "wBadLoss" && s.wBadLoss > 0 && (
                <Slider label="↳ counts as bad: outside top" help="Losing to a team ranked worse than this (or to FCS) is a bad loss."
                  value={s.badOutside} min={25} max={130} step={5} onChange={(v) => set("badOutside", v)} />
              )}
            </Fragment>
          ))}

          <h3 className="mt">How games are graded</h3>
          <Slider label="Max margin that counts" help="Blowouts beyond this many points count as this many."
            value={s.marginCap} min={1} max={70} step={1} fmt={(v) => `${v} pts`} onChange={(v) => set("marginCap", v)} />
          <Slider label="Diminishing returns on margin" help="0: every point counts the same. 1: the first few points count most."
            value={s.marginCurve} min={0} max={1} step={0.1} fmt={(v) => v.toFixed(1)} onChange={(v) => set("marginCurve", v)} />
          <Slider label="Bonus just for winning" help="Points added to every win (and taken from every loss) before margin."
            value={s.winBonus} min={0} max={20} step={1} fmt={(v) => `${v} pts`} onChange={(v) => set("winBonus", v)} />
          <Slider label="Home-field advantage" help="Home teams are expected to win by this much; road wins beat a higher bar."
            value={s.homeEdge} min={0} max={7} step={0.5} fmt={(v) => `${v} pts`} onChange={(v) => set("homeEdge", v)} />
          <Slider label="Late-season weight" help="0: all weeks equal. 2: the final week counts 3× the opener."
            value={s.recency} min={0} max={2} step={0.1} fmt={(v) => `${(1 + v).toFixed(1)}×`} onChange={(v) => set("recency", v)} />
          <Toggle label="Count games vs FCS" help="Off: FCS games vanish from every stat." value={s.includeFcs} onChange={(v) => set("includeFcs", v)} />
          <Toggle label="Judge opponents by my ranking" help="On: 'top 25', 'bad loss' and SOS use your ranking. Off: they use pure power."
            value={s.judgeByCustom} onChange={(v) => set("judgeByCustom", v)} />
        </aside>

        <div className="custom-results">
          <div className="custom-stats">
            <div className="stat"><div className="stat-num">{active.length}</div><div className="stat-label">ingredients in use</div></div>
            <div className="stat"><div className="stat-num">{overlap}/25</div><div className="stat-label">top 25 shared with Summit</div></div>
            <div className="stat"><div className="stat-num">{rho.toFixed(2)}</div><div className="stat-label">rank correlation with Summit</div></div>
            <div className="stat">
              <div className="stat-num team-cell small center"><TeamLogo team={rows[0]!.team.team} size={26} />{rows[0]!.team.team.name}</div>
              <div className="stat-label">your #1</div>
            </div>
          </div>

          <div className="table-wrap">
            <table className="rankings custom-table">
              <thead>
                <tr>
                  <th>Rk</th><th title="Change vs the Summit ranking">vs Summit</th><th className="left">Team</th>
                  <th>Conf</th><th>Record</th><th>Score</th><th className="left">Biggest drivers</th>
                </tr>
              </thead>
              <tbody>
                {rows.slice(0, limit).map((r, i) => {
                  const d = r.official.rank - r.team.rank;
                  const id = r.team.team.id;
                  const drivers = active.map((x) => ({ x, v: r.parts[x.key] }))
                    .sort((a, b) => Math.abs(b.v) - Math.abs(a.v)).slice(0, 3);
                  return (
                    <Fragment key={id}>
                      <tr className={`${i % 2 ? "" : "alt"} clickable`} onClick={() => setOpen(open === id ? null : id)}>
                        <td className="num rank">{r.team.rank}</td>
                        <td className={`move ${d > 0 ? "pos" : d < 0 ? "neg" : "muted"}`} title={`Summit #${r.official.rank}`}>
                          {d > 0 ? `▲${d}` : d < 0 ? `▼${-d}` : "–"}
                        </td>
                        <td className="team-cell"><TeamLogo team={r.team.team} size={26} />
                          <span className="team-name">{r.team.team.name}</span></td>
                        <td>{r.team.team.conf}</td>
                        <td className="strong">{fmtRec(r.official.overall)}</td>
                        <td><span className="rating-chip">{r.team.score.toFixed(1)}</span></td>
                        <td className="drivers">
                          {drivers.map(({ x, v }) => (
                            <span key={x.key} className={`driver ${v >= 0 ? "pos" : "neg"}`}>{x.label.split(" (")[0]} {v >= 0 ? "+" : "−"}{Math.abs(v).toFixed(1)}</span>
                          ))}
                        </td>
                      </tr>
                      {open === id && (
                        <tr className="detail"><td colSpan={7}><Breakdown row={r} active={active} /></td></tr>
                      )}
                    </Fragment>
                  );
                })}
              </tbody>
            </table>
          </div>
          <div className="show-more">
            <button className="btn" onClick={() => setLimit(limit === 25 ? rows.length : 25)}>
              {limit === 25 ? `Show all ${rows.length}` : "Show top 25"}
            </button>
          </div>
        </div>

        <aside className="custom-side">
          <div className="panel">
            <h3>Your playoff field{midseason ? ` after ${weekLabel(week, data)}` : ""}</h3>
            <table className="field-table">
              <tbody>
                {bracket.seeds.map((sd) => {
                  const off = wofficial.byId.get(sd.team.team.id)!;
                  return (
                    <tr key={sd.seed}>
                      <td className="seed-cell">{sd.seed}</td>
                      <td className="team-cell small"><TeamLogo team={sd.team.team} size={20} />{sd.team.team.name}</td>
                      <td>{fmtRec(sd.team.overall)}</td>
                      <td className="how">{sd.autoBid ? "Auto-bid" : sd.seed <= 4 ? "Bye" : ""}</td>
                      <td className="muted meta-small" title="Summit rank">S#{off.rank}</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
            <p className="meta-small">First out: {bracket.firstOut.map((t) => t.team.name).join(", ")}</p>
          </div>
          <div className="panel">
            <h3>Biggest disagreements</h3>
            <table className="field-table">
              <tbody>
                {disagree.map((r) => {
                  const d = r.official.rank - r.team.rank;
                  return (
                    <tr key={r.team.team.id}>
                      <td className="team-cell small"><TeamLogo team={r.team.team} size={20} />{r.team.team.name}</td>
                      <td className="muted">Summit #{r.official.rank}</td>
                      <td>You #{r.team.rank}</td>
                      <td className={`move ${d > 0 ? "pos" : "neg"}`}>{d > 0 ? `▲${d}` : `▼${-d}`}</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </aside>
      </div>
    </section>
  );
}

function Breakdown({ row, active }: { row: CustomRow; active: typeof INGREDIENTS }) {
  if (!active.length) return <p className="hint">Turn on an ingredient to see a breakdown.</p>;
  const max = Math.max(...active.map((x) => Math.abs(row.parts[x.key])), 1);
  return (
    <div className="breakdown">
      <div className="meta-small">Points vs an average FBS team, by ingredient (your scale: #1 = 100, last = 0).</div>
      {active.map((x) => {
        const v = row.parts[x.key];
        return (
          <div key={x.key} className="bd-row">
            <span className="bd-label">{x.label}</span>
            <span className="bd-raw">{fmtRaw(x.key, row.raw[x.key])}</span>
            <span className="bd-bar">
              <span className="bd-mid" />
              <span className={`bd-fill ${v >= 0 ? "pos" : "neg"}`}
                style={{ width: `${(Math.abs(v) / max) * 50}%`, [v >= 0 ? "left" : "right"]: "50%" }} />
            </span>
            <span className={`bd-val ${v >= 0 ? "pos" : "neg"}`}>{v >= 0 ? "+" : "−"}{Math.abs(v).toFixed(1)}</span>
          </div>
        );
      })}
    </div>
  );
}
