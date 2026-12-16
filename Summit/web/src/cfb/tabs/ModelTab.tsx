import type { Ctx } from "../CfbApp";
import { FIRST_24_TEAM_SEASON, bowlName } from "../playoff";
import { useMemo } from "react";
import { liveUniverse } from "../data";
import { fieldOf, points, referenceFor } from "../grade";
import { sgn } from "../ui";

const dfmt = (s: string) => new Date(s).toLocaleDateString("en-US", { weekday: "short", month: "short", day: "numeric" });

export function ModelTab({ ctx }: { ctx: Ctx }) {
  const { model, live } = ctx;
  const ws = [...model.features.map((f) => Math.abs(f.w)), Math.abs(model.h2h)];
  const maxW = Math.max(...ws);
  const bt = model.backtest;
  const avg = (f: (x: (typeof bt)[number]) => number) => (bt.reduce((a, x) => a + f(x), 0) / bt.length).toFixed(1);
  const oos = useMemo(() => {
    if (!live.selected) return null;
    const u = liveUniverse(live, "today");
    const ref = referenceFor(u);
    const idx = [...u.teams].sort((a, b) => a.idx - b.idx).slice(0, 25).map((t) => t.id);
    return { model: points(u.modelOrder.slice(0, 25), live.today.field, ref), robot: points(idx, fieldOf(u, idx, u.champs), ref) };
  }, [live]);
  const rows = [...model.features.map((f) => ({ key: f.key, label: f.label, desc: f.desc, w: f.w })),
    { key: "h2h", label: "Head-to-head", desc: "beat the other team this season (pair-specific)", w: model.h2h }];

  return (
    <div className="model-tab">
      <h2>The Summit Committee</h2>
      <p className="lead">
        A model of the CFP selection committee, not of football. It never looks at a playoff game. It learned from selection day
        alone: given every team's résumé in {model.trainedOn[0]}-{model.trainedOn.at(-1)}, in what order did the committee rank them in its final top 25?
      </p>
      <div className="two-col">
        <div className="panel">
          <h3>How it works</h3>
          <ol className="notes">
            <li><b>Rebuild the résumés.</b> For each past season, every FBS game up to the final ranking is re-rated with the same engine the live site uses: power, Summit Index, quadrants, WAB, SOR, schedule strength, conference titles.</li>
            <li><b>One pairwise model.</b> It learns from every pair of ranked teams and every (ranked, unranked contender) pair: P(A ahead of B) = σ(w · (A − B) + h · head-to-head). Weights are sign-constrained so a worse résumé can never help.</li>
            <li><b>Head-to-head.</b> The committee says it uses head-to-head "when teams are comparable." After sorting by score, a team that beat the team just above it jumps it when their scores are within the fitted head-to-head weight.</li>
            <li><b>Apply the CFP rules.</b> The five highest-ranked conference champions plus the seven highest-ranked others, seeded straight down the ranking (2025 on), top four with byes.</li>
            {live.sims > 0 && <li><b>Project.</b> {live.format?.titleGames === false ? "The rest of the season is" : "The rest of the season and the title games are"} simulated {live.sims.toLocaleString()} times; the model picks a field in each.</li>}
          </ol>
        </div>
        <div className="panel">
          <h3>What the committee rewards</h3>
          <p className="muted small">Weight per standard deviation of each résumé number. Bigger bar = moves a team more.</p>
          <table className="weights">
            <thead><tr><th className="left">Feature</th><th>Weight</th></tr></thead>
            <tbody>
              {rows.map((f) => (
                <tr key={f.key} title={f.desc}>
                  <td className="left">{f.label}<div className="muted small">{f.desc}</div></td>
                  <td className="wcell">
                    <span className="wtrack"><span className={`wbar ${f.w >= 0 ? "pos" : "neg"}`} style={{ width: `${(50 * Math.abs(f.w)) / maxW}%`, [f.w >= 0 ? "left" : "right"]: "50%" } as React.CSSProperties} /></span>
                    <span className={f.w >= 0 ? "pos" : "neg"}>{sgn(f.w, 2)}</span>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
          <p className="muted small">The résumé numbers overlap (Index, SOR and WAB all reward beating good teams), so read the weights as a group. A zero means the model couldn't use that feature cleanly on top of the others.</p>
        </div>
      </div>

      <div className="panel mt">
        <h3>Report card: leave-one-season-out backtest</h3>
        <p className="muted small">Each season is predicted by a model trained only on the other four. Conference champions are given. The "Index Robot" ranks purely by Summit Index. Committee Points: field 60 (3 per team, +2 exact seed, +1 one off) + top 25 50 (1 per team, +1 within two spots).</p>
        <table className="rankings backtest">
          <thead><tr><th>Season</th><th>Format</th><th>Playoff teams</th><th>Exact seeds</th><th>Top 25 overlap</th><th>Within 2 spots</th><th>Model pts</th><th>Index Robot</th><th>Edge</th></tr></thead>
          <tbody>
            {bt.map((x) => (
              <tr key={x.season}>
                <td>{x.season}</td><td className="muted small">{x.format}</td>
                <td>{x.model.field}/12</td><td>{x.model.exact}</td><td>{x.model.top25}/25</td><td>{x.model.close25}</td>
                <td><b>{x.model.score}</b> / {x.model.max}</td><td>{x.robot.score}</td>
                <td className={x.model.score >= x.robot.score ? "pos" : "neg"}>{sgn(x.model.score - x.robot.score, 0)}</td>
              </tr>
            ))}
            {oos && (
              <tr className="oos">
                <td>{live.season}</td><td className="muted small">live, never trained on</td>
                <td>{oos.model.field}/12</td><td>{oos.model.exact}</td><td>{oos.model.top25}/25</td><td>{oos.model.close25}</td>
                <td><b>{oos.model.score}</b> / 110</td><td>{oos.robot.score}</td>
                <td className={oos.model.score >= oos.robot.score ? "pos" : "neg"}>{sgn(oos.model.score - oos.robot.score, 0)}</td>
              </tr>
            )}
            <tr className="divider">
              <td>Average ({bt.length} backtest seasons)</td><td /><td>{avg((x) => x.model.field)}</td><td>{avg((x) => x.model.exact)}</td><td>{avg((x) => x.model.top25)}</td><td>{avg((x) => x.model.close25)}</td>
              <td><b>{avg((x) => x.model.score)}</b></td><td>{avg((x) => x.robot.score)}</td>
              <td className="pos">+{(Number(avg((x) => x.model.score)) - Number(avg((x) => x.robot.score))).toFixed(1)}</td>
            </tr>
          </tbody>
        </table>
      </div>

      <div className="two-col mt">
        <div className="panel">
          <h3>The ratings</h3>
          <p><b>Power</b>: opponent-adjusted scoring margin vs an average FBS team on a neutral field, from a ridge regression over every game. Margins are capped at 28 so a blowout buys nothing extra, and every FCS opponent counts as one team. Home field is fit from the data (≈{live.hca.toFixed(1)} points). Early in the season it leans a little on last year.</p>
          <p><b>Summit Index</b>: 60% power, 40% a wins-only (Bradley-Terry) rating. It's the closest thing to the committee's "eye test plus results." Quadrants work like basketball's, scaled to 136 teams (Q1: home 1-12, neutral 1-18, road 1-28 by Summit Index); every FCS game is Q4.</p>
          <p><b>WAB</b>: wins above what the playoff bubble team (the 12th-best) would expect against the same schedule. <b>SOR</b> is the same idea for a top-25 team. Game odds use a normal margin model (σ ≈ {live.sd.toFixed(1)} points).</p>
          <p><b>Advanced stats</b> (live season): yards per play, per pass and per rush, third downs, turnovers, penalties and possession from every box score, with opponent-adjusted yards per play.</p>
        </div>
        <div className="panel">
          <h3>The {live.season} playoff</h3>
          <p>Through {FIRST_24_TEAM_SEASON - 1}, 12 teams: the five highest-ranked conference champions plus the seven highest-ranked others, seeded straight down the committee's ranking. Seeds 1-4 get byes. First-round games are on campus; the quarterfinals and semifinals are New Year's Six bowls.</p>
          <p>From {FIRST_24_TEAM_SEASON}, 24 teams: still the five highest-ranked champions, now plus 19 at-large. Seeds 1-8 get byes; seeds 9-24 play a campus first round (9 v 24, 10 v 23 ... 16 v 17), then a fixed bracket (1 v 16/17, 8 v 9/24 ...) through the quarterfinals, semifinals and title game. Conference championship games go away the same year: each conference's champion is its regular-season standings leader, and the projections stop simulating title games. Every season picks its format automatically, and the Playoff and Lab tabs can preview either one.</p>
          <table className="field-table sites">
            <tbody>
              {live.sites.map((s, i) => (
                <tr key={i} className={i > 0 && live.sites[i - 1]!.round !== s.round ? "divider" : ""}>
                  <td className="left">{s.round === 1 ? "First Round" : s.round === 4 ? "Championship" : bowlName(s)}</td>
                  <td className="left">{s.venue}, {s.city}</td><td>{dfmt(s.date)}</td>
                </tr>
              ))}
            </tbody>
          </table>
          <p className="muted small">Schedule from ESPN. In the Lab, quarterfinal bowls go to the real seed when it matches, otherwise to the nearest open bowl (seed 1 chooses first).</p>
        </div>
      </div>
    </div>
  );
}
