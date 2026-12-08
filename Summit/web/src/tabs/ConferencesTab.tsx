import type { Record3, rateSeason } from "../engine/rating";
import { conferenceStats, type ConfStats } from "../engine/conferences";
import { fmtRec } from "../components/format";
import { ConfLogo, FcsLogo, TeamLogo } from "../components/Logo";

type Result = ReturnType<typeof rateSeason>;

const pct = (r: Record3) => (r.w + r.l ? r.w / (r.w + r.l) : null);
const tint = (p: number | null, n: number) =>
  p == null ? undefined : `hsla(${p * 140}, 55%, 40%, ${0.15 + 0.4 * Math.min(n, 8) / 8})`;

function ConfLabel({ s }: { s: ConfStats }) {
  return (
    <span className="conf-label">
      {s.confId ? <ConfLogo confId={s.confId} size={26} /> : <FcsLogo size={26} />}
      <span>{s.conf}</span>
    </span>
  );
}

export function ConferencesTab({ result }: { result: Result }) {
  const { stats, matrix } = conferenceStats(result.all);
  const ranked = stats.filter((s) => s.conf !== "Ind" && s.conf !== "FCS");
  const firstBelow = ranked.findIndex((s) => s.rating < 0);

  return (
    <section>
      <h2>Conference Rankings</h2>
      <p className="hint">
        Ranked by average member rating. Every number to the right of the rating counts only games
        <b> outside conference play</b> (non-conference games and bowls), so it shows how each
        conference did against everyone else. Independents and FCS count all their games against FBS teams.
      </p>

      <div className="table-wrap">
        <table className="rankings conf-table">
          <thead>
            <tr>
              <th className="num">Rk</th>
              <th className="left">Conference</th>
              <th className="num">Teams</th>
              <th className="num">Rating</th>
              <th className="num">Record</th>
              <th className="num">vs FBS</th>
              <th className="num">vs FCS</th>
              <th className="num">Home</th>
              <th className="num">Road</th>
              <th className="num">Neutral</th>
              <th className="num">PD / G</th>
              <th className="num" title="Average rating of the opponents in these games">SOS</th>
              <th className="left">Best win</th>
            </tr>
          </thead>
          <tbody>
            {stats.map((s, i) => {
              const isRanked = i < ranked.length;
              return (
                <tr key={s.conf} className={`${i % 2 ? "" : "alt"}${i === firstBelow ? " divider" : ""}${!isRanked ? " muted-row" : ""}`}>
                  <td className="num rank">{isRanked ? i + 1 : ""}</td>
                  <td className="team-cell"><ConfLabel s={s} /></td>
                  <td className="num">{s.teams || "–"}</td>
                  <td className="num">
                    <span className={`rating-chip ${s.rating >= 0 ? "" : "below"}`}>{s.score.toFixed(1)}</span>
                  </td>
                  <td className="num strong">{fmtRec(s.overall)}</td>
                  <td className="num">{fmtRec(s.vsFbs)}</td>
                  <td className="num">{s.conf === "FCS" ? "–" : fmtRec(s.vsFcs)}</td>
                  <td className="num">{fmtRec(s.home)}</td>
                  <td className="num">{fmtRec(s.road)}</td>
                  <td className="num">{fmtRec(s.neutral)}</td>
                  <td className={`num ${s.pdPerGame >= 0 ? "pos" : "neg"}`}>{s.pdPerGame >= 0 ? "+" : ""}{s.pdPerGame.toFixed(1)}</td>
                  <td className="num">{s.sos.toFixed(1)}</td>
                  <td className="best-win">
                    {s.bestWin ? (
                      <span className="inline-team">
                        <TeamLogo team={s.bestWin.team.team} size={18} />
                        {s.bestWin.team.team.name} over
                        <TeamLogo team={s.bestWin.opp.team} size={18} />
                        <span className="opp-rank">#{s.bestWin.opp.rank}</span> {s.bestWin.opp.team.name}
                      </span>
                    ) : "–"}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>

      <h2>Head to head</h2>
      <p className="hint">Each cell is the <b>row</b> conference's record against the <b>column</b>. Shaded green to red by win %; darker means more games.</p>
      <div className="table-wrap">
        <table className="matrix">
          <thead>
            <tr>
              <th className="corner">Row vs column</th>
              {stats.map((s) => (
                <th key={s.conf} title={s.confName}>
                  {s.confId ? <ConfLogo confId={s.confId} size={24} /> : <FcsLogo size={24} />}
                  <div>{s.conf}</div>
                </th>
              ))}
              <th>Total</th>
            </tr>
          </thead>
          <tbody>
            {stats.map((row) => {
              const cells = matrix.get(row.conf)!;
              return (
                <tr key={row.conf}>
                  <th className="row-head"><ConfLabel s={row} /></th>
                  {stats.map((col) => {
                    if (col.conf === row.conf && row.conf !== "Ind") {
                      return <td key={col.conf} className="diag">conf</td>;
                    }
                    const r = cells.get(col.conf);
                    if (!r || r.w + r.l === 0) return <td key={col.conf} className="empty">–</td>;
                    return <td key={col.conf} style={{ background: tint(pct(r), r.w + r.l) }}>{fmtRec(r)}</td>;
                  })}
                  <td className="strong">{fmtRec(row.overall)}</td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </section>
  );
}
