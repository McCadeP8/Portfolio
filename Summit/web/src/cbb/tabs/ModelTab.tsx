import type { Ctx } from "../CbbApp";
import { FINAL_FOUR, OPENING_SITES, POD_SITES, REGIONALS, SELECTION_SUNDAY } from "../format";
import { sgn } from "../ui";

export function ModelTab({ ctx }: { ctx: Ctx }) {
  const { model, live } = ctx;
  const maxW = Math.max(...model.features.flatMap((f) => [Math.abs(f.w_sel), Math.abs(f.w_seed)]));
  const bt = model.backtest;
  const avg = (f: (x: (typeof bt)[number]) => number) => (bt.reduce((a, x) => a + f(x), 0) / bt.length).toFixed(1);

  return (
    <div className="model-tab">
      <h2>The Summit Committee</h2>
      <p className="lead">
        A model of the selection committee, not of basketball. It never looks at a tournament game. It learned from Selection Sunday
        alone: given every team's team sheet in {model.trainedOn[0]}-{model.trainedOn[model.trainedOn.length - 1]}, which teams got
        at-large bids, and in what order were they seeded?
      </p>

      <div className="two-col">
        <div className="panel">
          <h3>How it works</h3>
          <ol className="notes">
            <li><b>Rebuild the team sheets.</b> For each past season, every D-I game through the conference tournaments is re-rated with the same engine the live site uses: Summit NET, quadrants, WAB, SOR, schedule strength. That way the model learns from the same numbers it will see this season.</li>
            <li><b>Two pairwise models.</b> The <i>selection</i> model learns from every pair (at-large team, left-out team); the <i>seeding</i> model learns from every pair of tournament teams on different seed lines. Each is a logistic regression on the difference of the two résumés: P(A ahead of B) = σ(w · (A − B)).</li>
            <li><b>Build the bracket like the committee.</b> 32 automatic bids, then the best at-larges by selection score, then an overall seed list by seeding score. The lowest {live.format.play_auto} champions and lowest {live.format.play_al} at-larges pair off for the Opening Round, and the S-curve fills lines 1-16.</li>
            <li><b>Project to Selection Sunday.</b> Every remaining game and all 32 conference tournaments are simulated {live.sims.toLocaleString()} times, with ratings drifting a little along the way. The committee model picks a field in every simulation, which gives bid odds and seed odds for every team. It picks with a little noise, because the real committee won't match the model exactly: tested on the last five brackets, that noise level gave the best-calibrated odds. Every simulation still has exactly 76 teams, so the bid odds always add up to 7,600%, and bubble teams stay below 100% even after the last game is played.</li>
          </ol>
        </div>
        <div className="panel">
          <h3>What the committee rewards</h3>
          <p className="muted small">Weight per standard deviation of each team-sheet number. Bigger bar = moves a team more.</p>
          <table className="weights">
            <thead><tr><th className="left">Feature</th><th>Selection</th><th>Seeding</th></tr></thead>
            <tbody>
              {model.features.map((f) => (
                <tr key={f.key} title={f.desc}>
                  <td className="left">{f.label}<div className="muted small">{f.desc}</div></td>
                  {[f.w_sel, f.w_seed].map((w, i) => (
                    <td key={i} className="wcell">
                      <span className="wtrack"><span className={`wbar ${w >= 0 ? "pos" : "neg"}`} style={{ width: `${(50 * Math.abs(w)) / maxW}%`, [w >= 0 ? "left" : "right"]: "50%" } as React.CSSProperties} /></span>
                      <span className={w >= 0 ? "pos" : "neg"}>{sgn(w, 2)}</span>
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
          <p className="muted small">The features overlap a lot (NET, WAB and SOR all measure similar things), so read the weights as a group, not one at a time. Weights are sign-constrained: a worse number can never help a team, so a feature the model can't use cleanly gets zero instead of a backwards weight.</p>
        </div>
      </div>

      <div className="panel mt">
        <h3>Report card: leave-one-season-out backtest</h3>
        <p className="muted small">Each season is predicted by a model trained only on the other four seasons. Conference champions are given. The "NET Robot" picks and seeds purely by Summit NET.</p>
        <table className="rankings backtest">
          <thead>
            <tr><th>Season</th><th>At-larges right</th><th>Teams right</th><th>Exact seeds</th><th>Within one</th><th>Bracket Matrix pts</th><th>NET Robot pts</th><th>Edge</th></tr>
          </thead>
          <tbody>
            {bt.map((x) => (
              <tr key={x.season}>
                <td>{x.season}</td>
                <td>{x.model.at_large}/{x.model.at_large_of}</td>
                <td>{x.model.teams}/{x.model.of}</td>
                <td>{x.model.exact}</td>
                <td>{x.model.within1}</td>
                <td><b>{x.model.score}</b> / {x.model.max}</td>
                <td>{x.robot.score}</td>
                <td className="pos">+{x.model.score - x.robot.score}</td>
              </tr>
            ))}
            <tr className="divider">
              <td>Average</td><td>{avg((x) => x.model.at_large)}/{avg((x) => x.model.at_large_of)}</td><td>{avg((x) => x.model.teams)}</td><td>{avg((x) => x.model.exact)}</td>
              <td>{avg((x) => x.model.within1)}</td><td><b>{avg((x) => x.model.score)}</b></td><td>{avg((x) => x.robot.score)}</td>
              <td className="pos">+{(Number(avg((x) => x.model.score)) - Number(avg((x) => x.robot.score))).toFixed(1)}</td>
            </tr>
          </tbody>
        </table>
      </div>

      <div className="two-col mt">
        <div className="panel">
          <h3>The ratings</h3>
          <p><b>Efficiency</b> (KenPom-style): points scored and allowed per 100 possessions, adjusted for opponent and venue with a ridge regression over every D-I game. Early in the season it leans a little on last season's ratings (worth about four games), and that pull fades as games come in. Home court is fit from the data.</p>
          <p><b>Summit NET</b> stands in for the NCAA NET: 70% efficiency, 30% a wins-only (Bradley-Terry) rating. Quadrants use the official NET cutoffs (Q1: home 1-30, neutral 1-50, away 1-75, and so on) with Summit NET ranks.</p>
          <p><b>WAB</b>: wins above what a bubble team (the 50th-best) would expect against the same schedule. <b>SOR</b> is the same idea for a top-25 team. Win probabilities come from a normal model of margin with σ fit to this season's results (≈{live.sd.toFixed(1)} points; home edge ≈{live.hca.toFixed(1)}).</p>
          <p className="muted small">Games against non-D-I opponents count in records but not in the NET or quadrants, as with the real thing.</p>
        </div>
        <div className="panel">
          <h3>The 2027 format: 76 teams</h3>
          <p>32 automatic bids + 44 at-larges (up from 36). The 12 lowest-seeded champions and 12 lowest-seeded at-larges play 12 Opening Round games; champions play champions and at-larges play at-larges, each against the team next to them on the seed list. Selection Sunday is {SELECTION_SUNDAY}.</p>
          <table className="field-table sites">
            <tbody>
              <tr className="divider"><td className="left" colSpan={3}><b>Opening Round</b></td></tr>
              {OPENING_SITES.map((s) => <tr key={s.key}><td className="left">{s.city}</td><td className="left">{s.arena}</td><td>{s.dates.join(", ")}</td></tr>)}
              <tr className="divider"><td className="left" colSpan={3}><b>First and second rounds</b></td></tr>
              {POD_SITES.map((s) => <tr key={s.key}><td className="left">{s.city}</td><td className="left">{s.arena}</td><td>{s.days} {s.dates.join(" & ")}</td></tr>)}
              <tr className="divider"><td className="left" colSpan={3}><b>Regionals</b></td></tr>
              {REGIONALS.map((s) => <tr key={s.key}><td className="left">{s.region}: {s.city}</td><td className="left">{s.arena}</td><td>{s.dates.join(" & ")}</td></tr>)}
              <tr className="divider"><td className="left" colSpan={3}><b>Final Four</b></td></tr>
              <tr><td className="left">{FINAL_FOUR.city}</td><td className="left">{FINAL_FOUR.arena}</td><td>{FINAL_FOUR.semis} & {FINAL_FOUR.title}</td></tr>
            </tbody>
          </table>
          <p className="muted small">Sites from the NCAA's announced 2027 hosts. Host schools can't play at their own site, and the bracketing engine enforces that.</p>
        </div>
      </div>
    </div>
  );
}
