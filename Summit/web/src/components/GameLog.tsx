import type { TeamRating } from "../engine/rating";
import { fmtRating } from "./format";
import { TeamLogo } from "./Logo";

interface Props {
  team: TeamRating;
  byId: Map<string, TeamRating>;
}

export function GameLog({ team, byId }: Props) {
  return (
    <div className="game-log">
      <table>
        <thead>
          <tr>
            <th>Date</th><th></th><th className="left">Opponent</th><th className="num">Opp rating</th><th>Result</th>
            <th className="num" title="How good the result was on its own: a win bonus plus a shrinking bonus for margin (in points). Ignores who it was against.">Game value</th>
            <th className="num" title="Résumé points: + for a win (much more for beating a top team), − for a loss (much more for losing to a weak team).">Résumé</th>
          </tr>
        </thead>
        <tbody>
          {team.games.map((g) => {
            const opp = byId.get(g.oppId)!;
            const oppLabel = g.oppId === "FCS"
              ? (team.team.id === g.game.home ? g.game.awayName : g.game.homeName)
              : opp.team.name;
            return (
              <tr key={g.game.id}>
                <td>{new Date(g.game.date).toLocaleDateString(undefined, { month: "short", day: "numeric" })}</td>
                <td className="site">{g.site === "H" ? "vs" : g.site === "A" ? "@" : "N"}</td>
                <td className="team-cell small">
                  <TeamLogo team={opp.team} size={20} />
                  {opp.rank ? <span className="opp-rank">{opp.rank}</span> : <span className="opp-rank fcs">FCS</span>}
                  {oppLabel}
                  {g.game.note && <span className="note"> · {g.game.note}</span>}
                </td>
                <td className="num">{opp.score.toFixed(1)}</td>
                <td className={g.win ? "pos" : "neg"}><b>{g.win ? "W" : "L"}</b> {g.pf}-{g.pa}</td>
                <td className={`num ${g.value >= 0 ? "pos" : "neg"}`}>{fmtRating(g.value)}</td>
                <td className={`num strong ${g.resume >= 0 ? "pos" : "neg"}`}>{fmtRating(g.resume)}</td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}
