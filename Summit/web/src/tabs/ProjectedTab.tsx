import { useMemo, useState } from "react";
import { rateSeason } from "../engine/rating";
import type { Game, SeasonData } from "../engine/types";
import { compare, defaultMargin, upcomingGames, withResults } from "../engine/projection";
import { buildBracket } from "../engine/playoff";
import { fmtRec } from "../components/format";
import { TeamLogo } from "../components/Logo";

type Result = ReturnType<typeof rateSeason>;
const MAX = 42;

function GameSlider({ g, result, margin, onChange }: {
  g: Game; result: Result; margin: number; onChange: (m: number) => void;
}) {
  const home = result.byId.get(g.home)!, away = result.byId.get(g.away)!;
  const winner = margin > 0 ? home : away;
  const vegas = g.spread != null ? Math.round(-g.spread) || 1 : null;
  const when = new Date(g.date).toLocaleString(undefined, { weekday: "short", month: "short", day: "numeric", hour: "numeric", minute: "2-digit" });
  return (
    <div className="game-card">
      <div className="game-head">
        <span className="game-note">{g.note ?? "Regular season"}</span>
        <span className="meta-small">{when}{g.neutral ? " · neutral" : ""}</span>
      </div>
      <div className="game-teams">
        <div className={`gt${margin < 0 ? " fav" : ""}`}>
          <TeamLogo team={away.team} size={36} />
          <div><b>{away.rank ? `#${away.rank} ` : ""}{away.team.name}</b><div className="meta-small">{fmtRec(away.overall)}</div></div>
        </div>
        <div className="verdict">
          <b>{winner.team.name}</b> by {Math.abs(margin)}
          {vegas != null && <div className="meta-small">Vegas: {vegas > 0 ? home.team.name : away.team.name} by {Math.abs(vegas)}</div>}
        </div>
        <div className={`gt right${margin > 0 ? " fav" : ""}`}>
          <div><b>{home.rank ? `#${home.rank} ` : ""}{home.team.name}</b><div className="meta-small">{fmtRec(home.overall)}</div></div>
          <TeamLogo team={home.team} size={36} />
        </div>
      </div>
      <input type="range" min={-MAX} max={MAX} step={1} value={margin} className="margin-slider"
        aria-label={`${away.team.name} at ${home.team.name} margin`}
        onChange={(e) => {
          const v = Number(e.target.value);
          onChange(v === 0 ? (margin > 0 ? -1 : 1) : v); // no ties in football
        }} />
      <div className="slider-scale"><span>{away.team.name} by {MAX}</span><span>{home.team.name} by {MAX}</span></div>
    </div>
  );
}

export function ProjectedTab({ data, result }: { data: SeasonData; result: Result }) {
  // Biggest games first: ordered by the better-ranked team in each matchup.
  const games = useMemo(() => {
    const best = (id: string) => result.byId.get(id)?.rank || 999;
    return upcomingGames(data).sort((a, b) =>
      Math.min(best(a.home), best(a.away)) - Math.min(best(b.home), best(b.away)));
  }, [data, result]);
  const defaults = useMemo(() => Object.fromEntries(games.map((g) => [g.id, defaultMargin(g, result)])), [games, result]);
  const [margins, setMargins] = useState<Record<string, number>>(defaults);

  const projData = useMemo(() => withResults(data, margins), [data, margins]);
  const proj = useMemo(() => rateSeason(projData), [projData]);
  const notes = useMemo(() => compare(data, result, projData, proj), [data, result, projData, proj]);
  const projBracket = useMemo(() => buildBracket(projData, proj.teams), [projData, proj]);
  const seedOf = (id: string) => projBracket.seeds.find((s) => s.team.team.id === id)?.seed;

  if (!games.length) return <section><h2>Projected Rankings</h2><p className="hint">No upcoming games on the schedule.</p></section>;

  return (
    <section>
      <div className="controls">
        <h2>Projected Rankings</h2>
        <button className="btn" onClick={() => setMargins(defaults)}>Reset to Vegas lines</button>
      </div>
      <p className="hint">
        Drag each slider to pick a winner and margin. The rankings re-run instantly as if those games
        were final. Sliders start at the Vegas spread.
      </p>

      <div className="proj-layout">
        <div className="proj-games">
          {games.map((g) => (
            <GameSlider key={g.id} g={g} result={result} margin={margins[g.id]!}
              onChange={(m) => setMargins((prev) => ({ ...prev, [g.id]: m }))} />
          ))}
        </div>

        <div className="proj-side">
          <div className="panel">
            <h3>Projected top 25</h3>
            <table className="field-table proj-table">
              <tbody>
                {proj.teams.slice(0, 25).map((t) => {
                  const was = result.byId.get(t.team.id)!.rank;
                  const d = was - t.rank;
                  const seed = seedOf(t.team.id);
                  return (
                    <tr key={t.team.id}>
                      <td className="seed-cell">{t.rank}</td>
                      <td className={`move ${d > 0 ? "pos" : d < 0 ? "neg" : "muted"}`}>{d > 0 ? `▲${d}` : d < 0 ? `▼${-d}` : "–"}</td>
                      <td className="team-cell small"><TeamLogo team={t.team} size={20} />{t.team.name}</td>
                      <td>{fmtRec(t.overall)}</td>
                      <td>{t.score.toFixed(1)}</td>
                      <td className="how">{seed ? `CFP #${seed}` : ""}</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
          <div className="panel">
            <h3>What changes</h3>
            {notes.length === 0 ? <p className="hint">No meaningful changes.</p> : (
              <ul className="notes">
                {notes.map((n, i) => <li key={i} className={`note-${n.kind}`}>{n.text}</li>)}
              </ul>
            )}
          </div>
        </div>
      </div>
    </section>
  );
}
