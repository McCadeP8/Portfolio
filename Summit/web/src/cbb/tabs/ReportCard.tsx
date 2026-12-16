import { useState } from "react";
import type { Report } from "../grade";
import { ROUND_NAMES } from "../format";
import type { Universe } from "../types";
import { TeamTag, ordinal } from "../ui";

const gradeHue = (g: string) => ({ A: 140, B: 95, C: 50, D: 25, F: 0 }[g[0] as "A"] ?? 0);

function Hist({ r }: { r: Report }) {
  const s = r.crowd.scores;
  const lo = Math.min(s[0] ?? 0, r.score.score, ...r.benchmarks.map((b) => b.score)) - 2;
  const hi = Math.max(s[s.length - 1] ?? 0, r.score.score, ...r.benchmarks.map((b) => b.score)) + 2;
  const bins = 28;
  const w = (hi - lo) / bins;
  const counts = Array.from({ length: bins }, (_, i) => s.filter((x) => x >= lo + i * w && x < lo + (i + 1) * w).length);
  const max = Math.max(...counts, 1);
  const X = (v: number) => (100 * (v - lo)) / (hi - lo);
  return (
    <div className="hist">
      <div className="hist-bars">
        {counts.map((c, i) => <i key={i} style={{ height: `${(100 * c) / max}%` }} />)}
      </div>
      <div className="hist-marks">
        {r.benchmarks.map((b, i) => {
          // labels that would collide with "You" (or each other) drop to a second row
          const near = Math.abs(X(b.score) - X(r.score.score)) < 9 || r.benchmarks.slice(0, i).some((o) => Math.abs(X(o.score) - X(b.score)) < 9);
          return <span key={b.name} className={`hmark bench ${near ? "low" : ""}`} style={{ left: `${X(b.score)}%` }}><em>{b.name}<br />{b.score}</em></span>;
        })}
        <span className="hmark you" style={{ left: `${X(r.score.score)}%` }}><em>You<br />{r.score.score}</em></span>
      </div>
      <div className="hist-axis"><span>{Math.round(lo)}</span><span>400 simulated bracketologists</span><span>{Math.round(hi)}</span></div>
    </div>
  );
}

export function ReportCard({ u, r, assisted }: { u: Universe; r: Report; assisted: boolean }) {
  const [copied, setCopied] = useState(false);
  const T = (id: string) => u.byId.get(id);
  const tiles: [string, string, string][] = [
    ["Selection", r.selection.grade, `${r.score.atLarge}/${r.score.atLargeOf} at-larges`],
    ["Seeding", r.seeding.grade, `${r.score.exact} exact · ${r.score.within1} within one · ${r.seeding.mae.toFixed(2)} avg miss`],
    ["Protected seeds", r.protectedSeeds.grade, `${r.protectedSeeds.exact}/${r.protectedSeeds.of} of the 1-4 seeds exact · ${r.protectedSeeds.oneSeeds}/4 one seeds`],
    ["Bracketing", r.bracketing.grade, r.bracketing.regionOf ? `${r.bracketing.regionMatch}/${r.bracketing.regionOf} top seeds in the right region · ${r.bracketing.issues.length} rule conflicts` : `${r.bracketing.issues.length} rule conflicts`],
  ];
  if (r.picks) tiles.push(["Picks", r.picks.grade, `${r.picks.points} pts (chalk ${r.picks.chalk})`]);

  const share = () => {
    const txt = `My ${u.label} Summit bracket: ${r.overall} (${ordinal(Math.round(r.crowd.pct))} percentile, Committee IQ ${r.iq}). ` +
      `${r.score.score}/${r.score.max} Bracket Matrix pts, ${r.score.teams}/${r.score.of} teams, ${r.score.exact} exact seeds.` +
      (r.picks ? ` Picks: ${r.picks.points} pts.` : "");
    navigator.clipboard?.writeText(txt).then(() => { setCopied(true); setTimeout(() => setCopied(false), 1800); });
  };

  return (
    <div className="report">
      <div className="report-hero">
        <div className="big-grade" style={{ background: `hsla(${gradeHue(r.overall)}, 65%, 40%, 0.35)`, borderColor: `hsl(${gradeHue(r.overall)}, 65%, 50%)` }}>
          {r.overall}
        </div>
        <div className="hero-text">
          <div className="hero-kicker">Bracketology grade · graded against {r.ref.name}{assisted && " · model-assisted"}</div>
          <div className="hero-line"><b>{r.score.score}</b> / {r.score.max} Bracket Matrix points</div>
          <div className="hero-sub">
            {r.score.teams}/{r.score.of} teams in the field · {r.score.exact} exact seeds · {r.score.within1} within one line ·
            better than <b>{Math.round(r.crowd.pct)}%</b> of the simulated crowd
          </div>
          <div className="iq">Committee IQ <b>{r.iq}</b></div>
          <button className="btn small" onClick={share}>{copied ? "Copied!" : "Copy my result"}</button>
        </div>
      </div>

      <Hist r={r} />

      <div className="tiles">
        {tiles.map(([name, g, sub]) => (
          <div key={name} className="tile">
            <div className="tile-grade" style={{ color: `hsl(${gradeHue(g)}, 70%, 60%)` }}>{g}</div>
            <div className="tile-name">{name}</div>
            <div className="tile-sub">{sub}</div>
          </div>
        ))}
      </div>

      {r.badges.length > 0 && (
        <div className="badges">
          {r.badges.map((b) => (
            <div key={b.name} className={`badge ${b.good ? "good" : "bad"}`}><span className="b-icon">{b.icon}</span><div><b>{b.name}</b><div className="small">{b.text}</div></div></div>
          ))}
        </div>
      )}

      <div className="two-col mt">
        <div className="panel">
          <h3>Selection</h3>
          {r.selection.missed.length === 0 && r.selection.extra.length === 0 ? <p className="pos">Perfect. Every at-large matched.</p> : (
            <div className="sel-diff">
              <div>
                <h4>You left out</h4>
                {r.selection.missed.map((m) => <div key={m.id}><TeamTag t={T(m.id)} size={18} sub={`got a ${m.refSeed} seed`} /></div>)}
              </div>
              <div>
                <h4>You put in</h4>
                {r.selection.extra.map((id) => <div key={id}><TeamTag t={T(id)} size={18} sub={`NET ${T(id)?.net} · left out`} /></div>)}
              </div>
            </div>
          )}
        </div>
        <div className="panel">
          <h3>Biggest seed differences</h3>
          {r.seeding.diffs.length === 0 ? <p className="pos">Every seed exact.</p> : (
            <table className="field-table">
              <thead><tr><th className="left">Team</th><th>You</th><th>{u.actual ? "Committee" : "Model"}</th><th>Off by</th></tr></thead>
              <tbody>
                {r.seeding.diffs.map((d) => (
                  <tr key={d.id}><td className="team-cell"><TeamTag t={T(d.id)} size={18} /></td><td>{d.mine}</td><td>{d.ref}</td>
                    <td className={Math.abs(d.mine - d.ref) >= 2 ? "neg" : ""}>{d.mine > d.ref ? "+" : "−"}{Math.abs(d.mine - d.ref)}</td></tr>
                ))}
              </tbody>
            </table>
          )}
        </div>
      </div>

      {r.picks && (
        <div className="panel mt">
          <h3>Bracket picks vs the real tournament</h3>
          <div className="round-row">
            {r.picks.byRound.map((x, i) => (
              <div key={i} className="round-cell"><span className="muted small">{ROUND_NAMES[i]}</span><b>{x.correct}/{x.of}</b></div>
            ))}
            <div className="round-cell"><span className="muted small">Points</span><b>{r.picks.points}</b><span className="muted small">of 1920</span></div>
          </div>
          <p className="muted small">ESPN-style scoring (10-20-40-80-160-320). A pick counts when that team really won that many games, even if your bracket didn't match the real one. "Chalk" is the score from always taking the better real seed.</p>
        </div>
      )}
      {!r.picks && u.actual && !u.actual.hasResults && <p className="hint mt">Tournament results for this season aren't in the data yet, so picks can't be scored.</p>}
      {u.live && <p className="hint mt">Live season: you're graded against the Summit Committee's projection. Come back after Selection Sunday (Mar 14) to be graded against the real bracket.</p>}

      <div className="panel mt how">
        <h3>How the grade works</h3>
        <p><b>Bracket Matrix points:</b> 3 for each team you got in the field, +2 if its seed is exact, +1 if it's one line off. This is the scoring the bracketology community uses.</p>
        <p><b>Letter grade + percentile:</b> your score against 400 simulated bracketologists. Each is the Summit model plus its own amount of noise, from sharp to sloppy, so the crowd looks like a real field of bracketologists. A+ is the top 3%, C+ is the median.</p>
        <p><b>Committee IQ:</b> 100 is the crowd average and 15 points is one standard deviation.</p>
        <p><b>Sub-grades:</b> at-large misses (Selection), exact and near-miss seeds (Seeding), the 16 protected seeds, and bracketing (rule conflicts, plus whether your top seeds share a region with the right 1 seed in past seasons).</p>
      </div>
    </div>
  );
}
