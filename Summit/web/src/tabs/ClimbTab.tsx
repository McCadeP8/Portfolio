import { useEffect, useMemo, useRef, useState } from "react";
import type { rateSeason } from "../engine/rating";
import type { SeasonData } from "../engine/types";
import { SUMMIT_FT, weeklyClimb, type ClimbWeek } from "../engine/climb";
import { fmtRec } from "../components/format";
import { TeamLogo } from "../components/Logo";

type Result = ReturnType<typeof rateSeason>;

const PALETTE = ["#C3DDFD", "#F94144", "#F9C74F", "#43AA8B", "#F3722C", "#6A4C93", "#577590", "#277DA1"];
const ft = (e: number) => Math.round((e * SUMMIT_FT) / 100);
const fmtFt = (e: number) => `${ft(e).toLocaleString()} ft`;

/* ------------------------------------------------------------------ mountain geometry
 * One fixed mountain. A single switchback trail winds from sea level (t = 0) to the summit (t = 1).
 * A team's elevation e (0–100) puts it at t = e / 100 on the trail, so height on the page is
 * always its true elevation, and moving between weeks means walking up or down the trail.
 */
const VW = 860, VH = 760, CX = 450, Y_TOP = 52, Y_BASE = 730, AXIS_X = 52;
const yAt = (t: number) => Y_BASE - t * (Y_BASE - Y_TOP);
const halfWidth = (t: number) => 350 * Math.pow(1 - t, 0.6) + 46;
// Switchbacks tighten toward the top, where most ranked teams live, so the trail has room for them.
const phase = (t: number) => Math.PI * (2.5 * t + 5.5 * t * t);
const jag = (t: number, k: number) => 9 * Math.sin(t * 37 + k) + 5 * Math.sin(t * 91 + 2 * k);
function trailPoint(e: number) {
  const t = Math.min(Math.max(e / 100, 0), 1);
  const amp = 0.62 * halfWidth(t) - 8;
  return { x: CX + amp * Math.sin(phase(t)), y: yAt(t) };
}
const MOUNTAIN_PATH = (() => {
  const n = 80;
  const left: string[] = [], right: string[] = [];
  for (let i = 0; i <= n; i++) {
    const t = i / n;
    left.push(`${(CX - halfWidth(t) + jag(t, 1)).toFixed(1)},${yAt(t).toFixed(1)}`);
    right.push(`${(CX + halfWidth(t) + jag(t, 4)).toFixed(1)},${yAt(t).toFixed(1)}`);
  }
  return `M ${left.join(" L ")} L ${right.reverse().join(" L ")} Z`;
})();
const TRAIL_PATH = (() => {
  const pts: string[] = [];
  for (let i = 0; i <= 600; i++) {
    const p = trailPoint((i / 600) * 100);
    pts.push(`${p.x.toFixed(1)},${p.y.toFixed(1)}`);
  }
  return `M ${pts.join(" L ")}`;
})();

/* ------------------------------------------------------------------ animation
 * Tween every team's elevation from where it is drawn now to the new week's value, so climbers
 * walk along the curved trail instead of jumping in a straight line.
 */
function useTweenedElevations(target: Map<string, number>, ms = 900) {
  const [shown, setShown] = useState(target);
  const shownRef = useRef(target);
  useEffect(() => {
    const from = shownRef.current;
    const start = performance.now();
    let raf = 0;
    const ease = (x: number) => (x < 0.5 ? 4 * x * x * x : 1 - Math.pow(-2 * x + 2, 3) / 2);
    const step = (now: number) => {
      const k = ease(Math.min((now - start) / ms, 1));
      const next = new Map<string, number>();
      for (const [id, to] of target) {
        const f = from.get(id) ?? to;
        next.set(id, f + (to - f) * k);
      }
      shownRef.current = next;
      setShown(next);
      if (k < 1) raf = requestAnimationFrame(step);
    };
    raf = requestAnimationFrame(step);
    return () => cancelAnimationFrame(raf);
  }, [target, ms]);
  return shown;
}

/* ------------------------------------------------------------------ tab */
export function ClimbTab({ data, result }: { data: SeasonData; result: Result }) {
  const climb = useMemo(() => weeklyClimb(data, result), [data, result]);
  const last = climb.length - 1;
  const [wi, setWi] = useState(last);
  const [playing, setPlaying] = useState(false);
  const [focus, setFocus] = useState<string[]>(() => result.teams.slice(0, 5).map((t) => t.team.id));

  useEffect(() => {
    if (!playing) return;
    const timer = setInterval(() => {
      setWi((i) => {
        if (i >= last) { setPlaying(false); return i; }
        return i + 1;
      });
    }, 1400);
    return () => clearInterval(timer);
  }, [playing, last]);

  const week = climb[wi]!;
  const prev = climb[Math.max(wi - 1, 0)]!;
  const shown = useTweenedElevations(week.elev);
  const fbsIds = useMemo(() => result.teams.map((t) => t.team.id), [result]);
  const top25 = useMemo(() => wi === 0 ? [] :
    fbsIds.filter((id) => (week.rank.get(id) ?? 0) > 0 && week.rank.get(id)! <= 25)
      .sort((a, b) => week.rank.get(a)! - week.rank.get(b)!), [week, fbsIds, wi]);

  const toggleFocus = (id: string) =>
    setFocus((f) => (f.includes(id) ? f.filter((x) => x !== id) : [...f, id].slice(-8)));
  const pick = (i: number) => { setPlaying(false); setWi(i); };
  const baseCamp = climb[0]!.elev.get(fbsIds[0]!)!;

  // biggest moves this week
  const moves = wi === 0 ? [] : fbsIds
    .map((id) => ({ id, d: week.elev.get(id)! - prev.elev.get(id)!, g: week.games.get(id) }))
    .filter((m) => m.g?.length);
  const climbers = [...moves].sort((a, b) => b.d - a.d).slice(0, 6);
  const sliders = [...moves].sort((a, b) => a.d - b.d).slice(0, 6);
  const gameText = (id: string) => (week.games.get(id) ?? []).map((g) => {
    const oppRank = prev.rank.get(g.oppId);
    const oppName = g.oppId === "FCS" ? (g.game.home === id ? g.game.awayName : g.game.homeName)
      : result.byId.get(g.oppId)!.team.name;
    return `${g.win ? "W" : "L"} ${g.pf}-${g.pa} ${g.site === "A" ? "@" : "vs"} ${oppRank ? `#${oppRank} ` : ""}${oppName}`;
  }).join(", ");

  return (
    <section>
      <div className="controls">
        <h2>The Climb</h2>
        <button className="btn" onClick={() => { if (wi >= last) setWi(0); setPlaying(!playing); }}>
          {playing ? "❚❚ Pause" : wi >= last ? "▶ Replay season" : "▶ Play"}
        </button>
      </div>

      <div className="week-slider panel">
        <div className="week-label">
          {wi === 0 ? <b>Preseason: everyone at base camp</b> : <><span className="after">After</span> <b>{week.label}</b></>}
        </div>
        <input type="range" min={0} max={last} step={1} value={wi} aria-label="Week"
          onChange={(e) => pick(Number(e.target.value))} />
        <div className="week-ticks">
          {climb.map((w, i) => (
            <button key={w.week} className={i === wi ? "on" : ""} onClick={() => pick(i)}>
              {w.week === 0 ? "Pre" : w.label.replace("Week ", "")}
            </button>
          ))}
        </div>
      </div>

      <div className="climb-main">
        <div className="mountain-wrap">
          <svg viewBox={`0 0 ${VW} ${VH}`} className="mountain" role="img"
            aria-label={`Teams on the trail after ${week.label}`}>
            <defs>
              <linearGradient id="sky" x1="0" y1="0" x2="0" y2="1">
                <stop offset="0%" stopColor="#0a1628" />
                <stop offset="100%" stopColor="#0d1117" />
              </linearGradient>
              {/* tied to real elevation: snow above ~11,500 ft, tree line around 6,000 ft */}
              <linearGradient id="rock" gradientUnits="userSpaceOnUse" x1="0" y1={Y_TOP} x2="0" y2={Y_BASE}>
                <stop offset="0%" stopColor="#f5f9fd" />
                <stop offset="17%" stopColor="#dde8f3" />
                <stop offset="21%" stopColor="#7d8ca0" />
                <stop offset="50%" stopColor="#4d5c70" />
                <stop offset="60%" stopColor="#3b5348" />
                <stop offset="100%" stopColor="#1a2c24" />
              </linearGradient>
              <clipPath id="mtn-clip"><path d={MOUNTAIN_PATH} /></clipPath>
            </defs>
            <rect width={VW} height={VH} fill="url(#sky)" />

            {/* elevation axis */}
            {[0, 2000, 4000, 6000, 8000, 10000, 12000, 14000].map((f) => {
              const y = yAt(f / SUMMIT_FT);
              return (
                <g key={f}>
                  <line x1={AXIS_X} x2={AXIS_X + 6} y1={y} y2={y} className="axis-tick" />
                  <text x={AXIS_X - 4} y={y + 4} className="contour-label">{f === 0 ? "0" : `${f / 1000}k`}</text>
                </g>
              );
            })}
            <text x={AXIS_X - 4} y={Y_TOP - 20} className="contour-label">ft</text>

            <path d={MOUNTAIN_PATH} fill="url(#rock)" className="mtn" />
            {/* contour lines, clipped to the mountain */}
            <g clipPath="url(#mtn-clip)">
              {[2000, 4000, 6000, 8000, 10000, 12000].map((f) => (
                <line key={f} x1={0} x2={VW} y1={yAt(f / SUMMIT_FT)} y2={yAt(f / SUMMIT_FT)} className="contour" />
              ))}
            </g>

            <path d={TRAIL_PATH} className="trail-path-shadow" />
            <path d={TRAIL_PATH} className="trail-path" />

            {/* base camp + summit markers */}
            {(() => {
              const p = trailPoint(baseCamp);
              return (
                <g transform={`translate(${p.x}, ${p.y})`}>
                  <path d="M -9 6 L 0 -8 L 9 6 Z" className="tent" />
                  <text x={14} y={4} className="marker-label">Base camp · {fmtFt(baseCamp)}</text>
                </g>
              );
            })()}
            <g transform={`translate(${CX}, ${Y_TOP})`}>
              <line x1={0} y1={0} x2={0} y2={-26} className="flagpole" />
              <path d="M 0 -26 L 16 -21 L 0 -16 Z" className="flag" />
            </g>

            {/* everyone outside the top 25: small dots on the trail */}
            {fbsIds.filter((id) => !top25.includes(id) && !focus.includes(id)).map((id) => {
              const p = trailPoint(shown.get(id)!);
              return (
                <circle key={id} cx={p.x} cy={p.y} r={3} className="trail-dot" onClick={() => toggleFocus(id)}>
                  <title>{`${result.byId.get(id)!.team.name} · ${fmtFt(week.elev.get(id)!)}`}</title>
                </circle>
              );
            })}
            {/* top 25 + focused teams: logos, lowest first so higher teams draw on top */}
            {[...new Set([...top25, ...focus])]
              .sort((a, b) => shown.get(a)! - shown.get(b)!)
              .map((id) => {
                const p = trailPoint(shown.get(id)!);
                const rank = week.rank.get(id) ?? 0;
                const focused = focus.includes(id);
                const size = focused ? 26 : rank <= 10 && rank > 0 ? 24 : 19;
                // nudge alternate ranks to either side of the trail so neighbors don't stack
                const dx = rank % 2 ? -size * 0.45 : size * 0.45;
                return (
                  <g key={id} transform={`translate(${p.x + dx}, ${p.y})`} className="climber" onClick={() => toggleFocus(id)}>
                    <line x1={-dx} y1={0} x2={0} y2={0} className="tether" />
                    {focused && <circle r={size / 2 + 4} className="halo" style={{ stroke: PALETTE[focus.indexOf(id) % PALETTE.length] }} />}
                    <foreignObject x={-size / 2} y={-size / 2} width={size} height={size}>
                      <TeamLogo team={result.byId.get(id)!.team} size={size} />
                    </foreignObject>
                    {rank > 0 && rank <= 10 && (
                      <text x={dx > 0 ? size / 2 + 3 : -size / 2 - 3} y={4}
                        className={`peak-rank ${dx > 0 ? "" : "end"}`}>{rank}</text>
                    )}
                    <title>{`${rank ? `#${rank} ` : ""}${result.byId.get(id)!.team.name} · ${fmtFt(week.elev.get(id)!)}`}</title>
                  </g>
                );
              })}
          </svg>
        </div>

        <div className="panel weekly-top">
          <h3>{wi === 0 ? "Top 25" : `Top 25 after ${week.label}`}</h3>
          {wi === 0 ? <p className="hint">No games yet. Everyone is tied at base camp.</p> : (
            <table className="field-table top25">
              <tbody>
                {top25.map((id) => {
                  const r = week.rank.get(id)!;
                  const was = prev.rank.get(id) ?? 0;
                  const d = wi > 1 ? was - r : 0;
                  const t = result.byId.get(id)!;
                  return (
                    <tr key={id} className={focus.includes(id) ? "focused" : ""} onClick={() => toggleFocus(id)}>
                      <td className="seed-cell">{r}</td>
                      <td className={`move ${d > 0 ? "pos" : d < 0 ? "neg" : "muted"}`}>
                        {wi === 1 ? "" : was > 25 || was === 0 ? "new" : d > 0 ? `▲${d}` : d < 0 ? `▼${-d}` : "–"}
                      </td>
                      <td className="team-cell small"><TeamLogo team={t.team} size={20} />{t.team.name}</td>
                      <td>{fmtRec(week.rec.get(id)!)}</td>
                      <td className="ft-cell">{fmtFt(week.elev.get(id)!)}</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          )}
        </div>
      </div>

      <p className="hint climb-hint">
        Height is elevation: today's #1 stands on the 14,000 ft summit and today's worst team at sea level.
        Everyone starts at base camp, then climbs the trail with wins and slides back down with losses
        (98% of games move the winner up and the loser down). Teams close together on the trail are
        close in résumé. Click a team to follow it.
      </p>

      <div className="climb-lower">
        <div className="panel">
          <h3>The trail, week by week</h3>
          <Trail climb={climb} wi={wi} focus={focus} result={result} onRemove={toggleFocus} />
          <div className="focus-add">
            <select value="" onChange={(e) => e.target.value && toggleFocus(e.target.value)} aria-label="Add team to trail">
              <option value="">+ Add a team…</option>
              {result.teams.filter((t) => !focus.includes(t.team.id)).map((t) => (
                <option key={t.team.id} value={t.team.id}>{t.team.name}</option>
              ))}
            </select>
          </div>
        </div>
        <div className="panel">
          <h3>{wi === 0 ? "Biggest moves" : `${week.label}: biggest moves`}</h3>
          {wi === 0 ? <p className="hint">Press play or pick a week.</p> : (
            <>
              <div className="move-head pos">▲ Climbed</div>
              {climbers.map((m) => <MoveRow key={m.id} id={m.id} d={m.d} text={gameText(m.id)} result={result} week={week} />)}
              <div className="move-head neg">▼ Slid</div>
              {sliders.map((m) => <MoveRow key={m.id} id={m.id} d={m.d} text={gameText(m.id)} result={result} week={week} />)}
            </>
          )}
        </div>
      </div>
    </section>
  );
}

function MoveRow({ id, d, text, result, week }: { id: string; d: number; text: string; result: Result; week: ClimbWeek }) {
  const t = result.byId.get(id)!;
  return (
    <div className="move-row">
      <TeamLogo team={t.team} size={20} />
      <span className="move-name">{t.team.name}</span>
      <span className="move-game">{text}</span>
      <span className={`move-ft ${d >= 0 ? "pos" : "neg"}`}>{d >= 0 ? "+" : "−"}{Math.abs(ft(d)).toLocaleString()} ft</span>
      <span className="move-rank">#{week.rank.get(id)}</span>
    </div>
  );
}

const TW = 760, TH = 300, TL = 52, TB = 26, TT = 14, TR = 16;

function Trail({ climb, wi, focus, result, onRemove }: {
  climb: ClimbWeek[]; wi: number; focus: string[]; result: Result; onRemove: (id: string) => void;
}) {
  const n = climb.length - 1;
  const x = (i: number) => TL + (i / n) * (TW - TL - TR);
  const all = focus.flatMap((id) => climb.map((w) => w.elev.get(id)!));
  const lo = Math.max(0, Math.floor((Math.min(...all, 50) - 5) / 10) * 10);
  const hi = Math.min(100, Math.ceil((Math.max(...all, 50) + 3) / 10) * 10);
  const y = (e: number) => TT + (1 - (e - lo) / (hi - lo)) * (TH - TT - TB);
  const ticks: number[] = [];
  for (let e = lo; e <= hi; e += 10) ticks.push(e);

  return (
    <>
      <svg viewBox={`0 0 ${TW} ${TH}`} className="trail" role="img" aria-label="Elevation by week for selected teams">
        {ticks.map((e) => (
          <g key={e}>
            <line x1={TL} x2={TW - TR} y1={y(e)} y2={y(e)} className="contour" />
            <text x={TL - 6} y={y(e) + 4} className="contour-label">{(ft(e) / 1000).toFixed(1)}k</text>
          </g>
        ))}
        {climb.map((w, i) => (
          <text key={w.week} x={x(i)} y={TH - 8} className={`trail-week${i === wi ? " on" : ""}`}>{w.week === 0 ? "Pre" : w.label.replace("Week ", "")}</text>
        ))}
        <line x1={x(wi)} x2={x(wi)} y1={TT} y2={TH - TB} className="trail-now" />
        {focus.map((id, k) => {
          const color = PALETTE[k % PALETTE.length];
          const pts = climb.map((w, i) => `${x(i).toFixed(1)},${y(w.elev.get(id)!).toFixed(1)}`).join(" ");
          return (
            <g key={id}>
              <polyline points={pts} fill="none" stroke={color} strokeWidth={2.5} strokeLinejoin="round" />
              {climb.map((w, i) => {
                const g = w.games.get(id);
                if (!g?.length) return null;
                const win = g.every((x) => x.win);
                return <circle key={i} cx={x(i)} cy={y(w.elev.get(id)!)} r={3.6}
                  fill={win ? color : "#0d1117"} stroke={win ? color : "#F94144"} strokeWidth={win ? 0 : 2} />;
              })}
            </g>
          );
        })}
        {focus.map((id) => {
          const e = climb[wi]!.elev.get(id)!;
          return (
            <foreignObject key={id} x={x(wi) - 12} y={y(e) - 12} width={24} height={24} className="trail-logo">
              <TeamLogo team={result.byId.get(id)!.team} size={24} />
            </foreignObject>
          );
        })}
      </svg>
      <div className="trail-legend">
        {focus.map((id, k) => {
          const t = result.byId.get(id)!;
          return (
            <button key={id} className="legend-chip" onClick={() => onRemove(id)} title="Remove">
              <span className="swatch" style={{ background: PALETTE[k % PALETTE.length] }} />
              <TeamLogo team={t.team} size={16} /> {t.team.name}
              <span className="meta-small">{fmtFt(climb[wi]!.elev.get(id)!)} · {fmtRec(climb[wi]!.rec.get(id)!)}</span> ✕
            </button>
          );
        })}
      </div>
      <p className="meta-small">Filled dots are wins, red rings are losses.</p>
    </>
  );
}
