import { Fragment, useState } from "react";
import { TIERS, type Record3, type TeamRating } from "../engine/rating";
import { fmtRec } from "./format";
import { GameLog } from "./GameLog";
import { TeamLogo } from "./Logo";

type SortKey = "rank" | "team" | "conf" | "wins" | "pd" | "sos" | "score" | `tier${number}`;
export type TableView = "splits" | "tiers";

interface Props {
  rows: TeamRating[];
  byId: Map<string, TeamRating>;
  showConfRank: boolean;
  view: TableView;
  /** Show only the first N rows (after sorting); undefined = all. */
  limit?: number;
  /** Team id → tooltip for conference champions (★). */
  champs?: Map<string, string>;
}

const perGame = (t: TeamRating, x: number) => (t.games.length ? x / t.games.length : 0);
const winPct = (r: Record3) => (r.w + r.l ? r.w / (r.w + r.l) : -1);

/** Record cell tinted from red (0%) through neutral to green (100%). */
function TierCell({ r }: { r: Record3 }) {
  const n = r.w + r.l;
  if (!n) return <td className="num tier-cell empty">–</td>;
  const p = r.w / n;
  const hue = p * 140; // 0 = red, 140 = green
  return (
    <td className="num tier-cell" style={{ background: `hsla(${hue}, 55%, 40%, ${0.18 + 0.32 * Math.min(n, 4) / 4})` }}>
      {fmtRec(r)}
    </td>
  );
}

export function RankingsTable({ rows, byId, showConfRank, view, limit, champs }: Props) {
  const [sort, setSort] = useState<{ key: SortKey; desc: boolean }>({ key: "rank", desc: false });
  const [open, setOpen] = useState<string | null>(null);

  const val = (t: TeamRating): number | string => {
    if (sort.key.startsWith("tier")) {
      const r = t.tiers[Number(sort.key.slice(4))]!;
      return winPct(r) * 100 + (r.w + r.l) * 0.01; // ties broken by games played
    }
    switch (sort.key) {
      case "rank": return t.rank;
      case "team": return t.team.name;
      case "conf": return t.team.conf;
      case "wins": return t.overall.w - t.overall.l;
      case "pd": return perGame(t, t.pf - t.pa);
      case "sos": return t.sos;
      default: return t.score;
    }
  };
  const sorted = [...rows].sort((a, b) => {
    const x = val(a), y = val(b);
    const c = typeof x === "string" ? x.localeCompare(y as string) : x - (y as number);
    return sort.desc ? -c : c;
  });

  const ascByDefault = (k: SortKey) => k === "rank" || k === "team" || k === "conf";
  const head = (key: SortKey, label: string, cls = "", title?: string) => (
    <th key={key} className={`sortable ${cls}`} title={title}
      onClick={() => setSort((s) => ({ key, desc: s.key === key ? !s.desc : !ascByDefault(key) }))}>
      {label}{sort.key === key ? (sort.desc ? " ▾" : " ▴") : ""}
    </th>
  );
  const cols = 6 + (showConfRank ? 1 : 0) + (view === "splits" ? 7 : TIERS.length);

  return (
    <div className="table-wrap">
      <table className="rankings">
        <thead>
          {view === "tiers" && (
            <tr className="group-head">
              <th colSpan={4 + (showConfRank ? 1 : 0)} />
              <th colSpan={TIERS.length} className="center">Record vs opponents ranked…</th>
              <th colSpan={2} />
            </tr>
          )}
          <tr>
            {head("rank", "Rk", "num")}
            {showConfRank && <th className="num">Conf Rk</th>}
            {head("team", "Team", "left")}
            {head("conf", "Conf")}
            {head("wins", "Record", "num")}
            {view === "splits" ? (
              <>
                <th className="num">Conf</th>
                <th className="num">Home</th>
                <th className="num">Road</th>
                <th className="num">Neutral</th>
                {head("pd", "PD / G", "num")}
              </>
            ) : (
              TIERS.map((tier, k) => head(`tier${k}`, tier.label, "num", `Record vs teams currently ranked ${tier.label}`))
            )}
            {head("sos", "SOS", "num", "Average opponent rating (0–100 scale)")}
            {head("score", "Rating", "num")}
          </tr>
        </thead>
        <tbody>
          {sorted.slice(0, limit ?? sorted.length).map((t, i) => {
            const confRank = rows.filter((o) => o.team.conf === t.team.conf && o.rank < t.rank).length + 1;
            const pd = perGame(t, t.pf - t.pa);
            const isOpen = open === t.team.id;
            return (
              <Fragment key={t.team.id}>
                <tr className={`team-row${i % 2 ? "" : " alt"}${isOpen ? " open" : ""}`}
                  onClick={() => setOpen(isOpen ? null : t.team.id)}>
                  <td className="num rank">{t.rank}</td>
                  {showConfRank && <td className="num">{confRank}</td>}
                  <td className="team-cell">
                    <TeamLogo team={t.team} size={30} />
                    <div>
                      <div className="team-name">
                        {t.team.name}
                        {champs?.has(t.team.id) && <span className="champ-star" title={champs.get(t.team.id)}>★</span>}
                      </div>
                      {t.team.mascot && <div className="team-full">{t.team.mascot}</div>}
                    </div>
                  </td>
                  <td>{t.team.conf}{t.team.div ? <span className="div"> {t.team.div.replace(/^.* - /, "")}</span> : null}</td>
                  <td className="num strong">{fmtRec(t.overall)}</td>
                  {view === "splits" ? (
                    <>
                      <td className="num">{fmtRec(t.confRec)}</td>
                      <td className="num">{fmtRec(t.home)}</td>
                      <td className="num">{fmtRec(t.road)}</td>
                      <td className="num">{fmtRec(t.neutral)}</td>
                      <td className={`num ${pd >= 0 ? "pos" : "neg"}`}>{pd >= 0 ? "+" : ""}{pd.toFixed(1)}</td>
                    </>
                  ) : (
                    t.tiers.map((r, k) => <TierCell key={k} r={r} />)
                  )}
                  <td className="num">{t.sos.toFixed(1)}</td>
                  <td className="num rating-cell">
                    <span className="rating-chip" style={{ background: `rgba(111, 177, 252, ${0.08 + 0.42 * Math.max(t.score, 0) / 100})` }}>
                      {t.score.toFixed(1)}
                    </span>
                  </td>
                </tr>
                {isOpen && (
                  <tr className="log-row">
                    <td colSpan={cols}><GameLog team={t} byId={byId} /></td>
                  </tr>
                )}
              </Fragment>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}
