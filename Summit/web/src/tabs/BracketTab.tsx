import { useState } from "react";
import type { rateSeason, TeamRating } from "../engine/rating";
import type { SeasonData } from "../engine/types";
import { BOWLS, QF_BOWL, buildBracket, type BowlKey, type Seed } from "../engine/playoff";
import { fmtRec } from "../components/format";
import { ConfLogo, TeamLogo } from "../components/Logo";

type Result = ReturnType<typeof rateSeason>;

/** Real logo if public/bowls/<key>.png exists, otherwise a styled badge in the bowl's colors. */
function BowlBadge({ bowl, big = false }: { bowl: BowlKey; big?: boolean }) {
  const b = BOWLS[bowl];
  const [imgOk, setImgOk] = useState(true);
  return (
    <div className={`bowl-badge${big ? " big" : ""}`}
      style={{ background: `linear-gradient(135deg, ${b.colors[0]}, ${b.colors[1]})` }}>
      {imgOk && (
        <img src={`${import.meta.env.BASE_URL}bowls/${bowl}.png`} alt="" onError={() => setImgOk(false)} />
      )}
      <div className="bowl-text">
        <div className="bowl-name">{b.name}</div>
        <div className="bowl-meta">{b.date} · {b.city}</div>
      </div>
    </div>
  );
}

function Slot({ s }: { s: Seed }) {
  return (
    <div className="slot">
      <span className="seed">{s.seed}</span>
      <TeamLogo team={s.team.team} size={28} />
      <span className="slot-name">
        {s.team.team.name}
        <span className="slot-sub">{fmtRec(s.team.overall)}{s.champion ? " · champ" : ""}</span>
      </span>
      <span className="slot-score">{s.team.score.toFixed(1)}</span>
    </div>
  );
}

/** A team that isn't known yet: "Winner of …". */
function Pending({ label }: { label: string }) {
  return <div className="slot pending"><span className="seed">–</span><span className="slot-name">{label}</span></div>;
}

type Side = Seed | string; // a seeded team, or a "winner of …" label
const SideSlot = ({ x }: { x: Side }) => (typeof x === "string" ? <Pending label={x} /> : <Slot s={x} />);

function Matchup({ a, b, header, className = "" }: { a: Side; b: Side; header: React.ReactNode; className?: string }) {
  return (
    <div className={`matchup ${className}`}>
      <div className="matchup-head">{header}</div>
      <SideSlot x={a} />
      <SideSlot x={b} />
    </div>
  );
}

export function BracketTab({ data, result }: { data: SeasonData; result: Result }) {
  const bracket = buildBracket(data, result.teams);
  const S = (n: number) => bracket.seeds[n - 1]!;
  const w = (a: number, b: number) => `Winner ${S(a).team.team.abbr} / ${S(b).team.team.abbr}`;
  const bowlWinner = (k: BowlKey) => `${BOWLS[k].name} winner`;
  const r1Head = (s: Seed) => <span className="round-tag">First Round · at {s.team.team.name}</span>;

  return (
    <section>
      <h2>Current Bracket</h2>
      <p className="hint">
        If the season ended today: the 5 highest-ranked conference champions plus the 7 highest-ranked
        other teams, seeded 1–12 by our ranking, with the top 4 getting byes. Conference title games
        that haven't been played yet go to the higher-rated team. Our ratings only look backward, so
        no games are picked.*
      </p>

      <div className="bracket">
        <div className="col r1">
          <Matchup a={S(8)} b={S(9)} header={r1Head(S(8))} />
          <Matchup a={S(5)} b={S(12)} header={r1Head(S(5))} />
        </div>
        <div className="col qf">
          <Matchup a={S(1)} b={w(8, 9)} header={<BowlBadge bowl={QF_BOWL[1]!} />} />
          <Matchup a={S(4)} b={w(5, 12)} header={<BowlBadge bowl={QF_BOWL[4]!} />} />
        </div>
        <div className="col sf">
          <Matchup a={bowlWinner(QF_BOWL[1]!)} b={bowlWinner(QF_BOWL[4]!)} header={<BowlBadge bowl="orange" />} />
        </div>
        <div className="col final">
          <BowlBadge bowl="title" big />
          <Matchup className="title-game" a={bowlWinner("orange")} b={bowlWinner("sugar")} header={null} />
          <div className="champion">
            <div className="champ-label">National champion</div>
            <div className="champ-q">?</div>
            <div className="champ-sub">Decided on the field, Jan 26</div>
          </div>
        </div>
        <div className="col sf">
          <Matchup a={bowlWinner(QF_BOWL[2]!)} b={bowlWinner(QF_BOWL[3]!)} header={<BowlBadge bowl="sugar" />} />
        </div>
        <div className="col qf">
          <Matchup a={S(2)} b={w(7, 10)} header={<BowlBadge bowl={QF_BOWL[2]!} />} />
          <Matchup a={S(3)} b={w(6, 11)} header={<BowlBadge bowl={QF_BOWL[3]!} />} />
        </div>
        <div className="col r1">
          <Matchup a={S(7)} b={S(10)} header={r1Head(S(7))} />
          <Matchup a={S(6)} b={S(11)} header={r1Head(S(6))} />
        </div>
      </div>
      <p className="footnote">
        * Quarterfinal and semifinal sites may differ from what's shown: the committee places teams
        in bowls partly by proximity, so these bowl assignments are placeholders.
      </p>

      <div className="bracket-notes">
        <div className="panel">
          <h3>The field</h3>
          <table className="field-table">
            <tbody>
              {bracket.seeds.map((s) => (
                <tr key={s.seed}>
                  <td className="seed-cell">{s.seed}</td>
                  <td className="team-cell small"><TeamLogo team={s.team.team} size={20} />{s.team.team.name}</td>
                  <td>{fmtRec(s.team.overall)}</td>
                  <td>#{s.team.rank}</td>
                  <td className="how">{s.autoBid ? "Auto-bid" : s.champion ? "Champion" : "At-large"}{s.seed <= 4 ? " · bye" : ""}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <div className="panel">
          <h3>Conference champions</h3>
          <table className="field-table">
            <tbody>
              {bracket.champions.map((c, i) => {
                const seed = bracket.seeds.find((s) => s.team === c.team);
                return (
                  <tr key={c.conf} className={i === 5 ? "divider" : ""}>
                    <td><ConfLogo confId={c.team.team.confId} size={20} /></td>
                    <td className="team-cell small"><TeamLogo team={c.team.team} size={20} />{c.team.team.name}</td>
                    <td>#{c.team.rank}</td>
                    <td className="how">
                      {c.status === "won" ? "Won title game" : c.status === "projected" ? `Proj. over ${c.titleGame!.opp.team.name}` : "Leader"}
                    </td>
                    <td className={seed ? "pos" : "muted"}>{seed ? `#${seed.seed} seed` : "Out"}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
          <h3 className="mt">First four out</h3>
          <table className="field-table">
            <tbody>
              {bracket.firstOut.map((t: TeamRating) => (
                <tr key={t.team.id}>
                  <td>#{t.rank}</td>
                  <td className="team-cell small"><TeamLogo team={t.team} size={20} />{t.team.name}</td>
                  <td>{fmtRec(t.overall)}</td>
                  <td>{t.score.toFixed(1)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </section>
  );
}
