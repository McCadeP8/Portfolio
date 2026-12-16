import { useState } from "react";
import type { Report } from "../grade";
import { shapeFor } from "../playoff";
import type { Universe } from "../types";
import { TeamTag, ordinal } from "../ui";

const gradeHue = (g: string) => ({ A: 140, B: 95, C: 50, D: 25, F: 0 }[g[0] as "A"] ?? 0);

function Hist({ r }: { r: Report }) {
  const s = r.crowd.scores;
  const all = [...s, r.pts.score, ...r.benchmarks.map((b) => b.score)];
  const lo = Math.min(...all) - 2, hi = Math.max(...all) + 2;
  const bins = 26, w = (hi - lo) / bins;
  const counts = Array.from({ length: bins }, (_, i) => s.filter((x) => x >= lo + i * w && x < lo + (i + 1) * w).length);
  const max = Math.max(...counts, 1);
  const X = (v: number) => (100 * (v - lo)) / (hi - lo);
  return (
    <div className="hist">
      <div className="hist-bars">{counts.map((c, i) => <i key={i} style={{ height: `${(100 * c) / max}%` }} />)}</div>
      <div className="hist-marks">
        {r.benchmarks.map((b, i) => {
          const near = Math.abs(X(b.score) - X(r.pts.score)) < 9 || r.benchmarks.slice(0, i).some((o) => Math.abs(X(o.score) - X(b.score)) < 9);
          return <span key={b.name} className={`hmark bench ${near ? "low" : ""}`} style={{ left: `${X(b.score)}%` }}><em>{b.name}<br />{b.score}</em></span>;
        })}
        <span className="hmark you" style={{ left: `${X(r.pts.score)}%` }}><em>You<br />{r.pts.score}</em></span>
      </div>
      <div className="hist-axis"><span>{Math.round(lo)}</span><span>400 simulated committee members</span><span>{Math.round(hi)}</span></div>
    </div>
  );
}

export function ReportCard({ u, r, assisted }: { u: Universe; r: Report; assisted: boolean }) {
  const [copied, setCopied] = useState(false);
  const T = (id: string) => u.byId.get(id);
  const tiles: [string, string, string][] = [
    ["Selection", r.selection.grade, `${r.pts.field}/${u.fmt.teams} playoff teams`],
    ["Seeding", r.seeding.grade, `${r.pts.exact} exact · ${r.pts.within1} one off`],
    ["Byes", r.byes.grade, `${r.byes.exact}/4 bye seeds exact`],
    ["Top 25", r.top25.grade, `${r.pts.top25}/25 teams · ${r.pts.close25} within two spots`],
  ];
  if (r.picks) tiles.push(["Picks", r.picks.grade, `${r.picks.points} pts (chalk ${r.picks.chalk})`]);
  const share = () => {
    const txt = `My ${u.label} Summit playoff committee grade: ${r.overall} (${ordinal(Math.round(r.crowd.pct))} percentile, Committee IQ ${r.iq}). ` +
      `${r.pts.score}/${r.pts.max} points, ${r.pts.field}/${u.fmt.teams} playoff teams, ${r.pts.exact} exact seeds, ${r.pts.top25}/25 in my top 25.` + (r.picks ? ` Picks: ${r.picks.points} pts.` : "");
    navigator.clipboard?.writeText(txt).then(() => { setCopied(true); setTimeout(() => setCopied(false), 1800); });
  };

  return (
    <div className="report">
      <div className="report-hero">
        <div className="big-grade" style={{ background: `hsla(${gradeHue(r.overall)}, 65%, 40%, 0.35)`, borderColor: `hsl(${gradeHue(r.overall)}, 65%, 50%)` }}>{r.overall}</div>
        <div className="hero-text">
          <div className="hero-kicker">Committee grade · graded against {r.ref.name}{assisted && " · model-assisted"}</div>
          <div className="hero-line"><b>{r.pts.score}</b> / {r.pts.max} Committee Points</div>
          <div className="hero-sub">
            Field {r.pts.fieldPts}/60 · Top 25 {r.pts.rankPts}/50 · better than <b>{Math.round(r.crowd.pct)}%</b> of the simulated crowd
          </div>
          <div className="iq">Committee IQ <b>{r.iq}</b></div>
          <button className="btn small" onClick={share}>{copied ? "Copied!" : "Copy my result"}</button>
        </div>
      </div>
      <Hist r={r} />
      <div className="tiles">
        {tiles.map(([n, g, sub]) => (
          <div key={n} className="tile">
            <div className="tile-grade" style={{ color: `hsl(${gradeHue(g)}, 70%, 60%)` }}>{g}</div>
            <div className="tile-name">{n}</div><div className="tile-sub">{sub}</div>
          </div>
        ))}
      </div>
      {r.badges.length > 0 && (
        <div className="badges">
          {r.badges.map((b) => <div key={b.name} className={`badge ${b.good ? "good" : "bad"}`}><span className="b-icon">{b.icon}</span><div><b>{b.name}</b><div className="small">{b.text}</div></div></div>)}
        </div>
      )}

      <div className="two-col mt">
        <div className="panel">
          <h3>The field</h3>
          {r.selection.missed.length === 0 ? <p className="pos">Perfect. All {u.fmt.teams} teams matched.</p> : (
            <div className="sel-diff">
              <div><h4>You left out</h4>{r.selection.missed.map((id) => <div key={id}><TeamTag t={T(id)} size={18} sub={`got the ${r.ref.seeds.get(id)} seed`} /></div>)}</div>
              <div><h4>You put in</h4>{r.selection.extra.map((id) => <div key={id}><TeamTag t={T(id)} size={18} sub={T(id)?.cfp ? `CFP #${T(id)?.cfp} · left out` : "unranked · left out"} /></div>)}</div>
            </div>
          )}
          {r.seeding.diffs.length > 0 && (
            <table className="field-table mt">
              <thead><tr><th className="left">Seed differences</th><th>You</th><th>{u.actual ? "Committee" : "Model"}</th></tr></thead>
              <tbody>{r.seeding.diffs.map((d) => <tr key={d.id}><td className="team-cell"><TeamTag t={T(d.id)} size={18} /></td><td>{d.mine}</td><td>{d.ref}</td></tr>)}</tbody>
            </table>
          )}
        </div>
        <div className="panel">
          <h3>Your top 25 vs {u.actual ? "the committee's" : "the model's"}</h3>
          <div className="sel-diff">
            <div><h4>You missed</h4>{r.top25.misses.map((id) => <div key={id}><TeamTag t={T(id)} size={18} sub={`#${r.ref.final.get(id)}`} /></div>)}{r.top25.misses.length === 0 && <span className="pos">None</span>}</div>
            <div><h4>Yours only</h4>{r.top25.extras.map((id) => <div key={id}><TeamTag t={T(id)} size={18} sub="not ranked" /></div>)}{r.top25.extras.length === 0 && <span className="pos">None</span>}</div>
          </div>
          {r.top25.biggest.length > 0 && (
            <table className="field-table mt">
              <thead><tr><th className="left">Biggest gaps</th><th>You</th><th>{u.actual ? "CFP" : "Model"}</th></tr></thead>
              <tbody>{r.top25.biggest.map((d) => <tr key={d.id}><td className="team-cell"><TeamTag t={T(d.id)} size={18} /></td><td>{d.mine}</td><td className={Math.abs(d.mine - d.ref) > 2 ? "neg" : ""}>{d.ref}</td></tr>)}</tbody>
            </table>
          )}
        </div>
      </div>

      {r.picks && (
        <div className="panel mt">
          <h3>Bracket picks vs the real playoff</h3>
          <div className="round-row">
            {r.picks.byRound.map((x, i) => <div key={i} className="round-cell"><span className="muted small">{shapeFor(u.fmt).rounds[i]?.name}</span><b>{x.correct}/{x.of}</b></div>)}
            <div className="round-cell"><span className="muted small">Points</span><b>{r.picks.points}</b><span className="muted small">of {r.picks.max}</span></div>
          </div>
          <p className="muted small">Scoring 10-20-40-80 by round. A pick counts when that team really got that far. "Chalk" always takes the better real seed.</p>
        </div>
      )}
      {u.actual && !u.actual.hasResults && u.actual.twelve && <p className="hint mt">The playoff hasn't been played yet{u.live ? "" : " in this data"}, so picks can't be scored. Come back after the title game.</p>}
      {u.actual && !u.actual.twelve && <p className="hint mt">{u.season} was a 4-team playoff. The field and seeds you're graded on are the {u.fmt.teams} teams today's rules would have taken from the committee's real final ranking.</p>}
      {u.actual && u.actual.twelve && u.actual.seeds.size !== u.fmt.teams && <p className="hint mt">You built a {u.fmt.teams}-team field; the real playoff had {u.actual.seeds.size}. You're graded on the {u.fmt.teams} teams the {u.fmt.teams}-team rules would have taken from the committee's real final ranking, and picks aren't scored.</p>}

      <div className="panel mt how">
        <h3>How the grade works</h3>
        <p><b>Committee Points ({r.pts.max}):</b> the field is worth {r.pts.max - 50} (3 per playoff team, +2 for the exact seed, +1 one seed off) and the top 25 is worth 50 (1 per team the committee also ranked, +1 if within two spots).</p>
        <p><b>Letter grade + percentile:</b> your score against 400 simulated committee members, each the Summit model plus its own amount of noise, from sharp to sloppy. A+ is the top 3%, C+ is the median.</p>
        <p><b>Committee IQ:</b> 100 is the crowd average and 15 points is one standard deviation.</p>
      </div>
    </div>
  );
}
