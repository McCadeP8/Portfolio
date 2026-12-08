import { useMemo, useState } from "react";
import type { rateSeason } from "../engine/rating";
import type { SeasonData } from "../engine/types";
import { conferenceChampions } from "../engine/playoff";
import { RankingsTable, type TableView } from "../components/RankingsTable";

type Result = ReturnType<typeof rateSeason>;
const TOP = 25;

export function RankingsTab({ data, result }: { data: SeasonData; result: Result }) {
  const [conf, setConf] = useState("All");
  const [search, setSearch] = useState("");
  const [view, setView] = useState<TableView>("splits");
  const [showAll, setShowAll] = useState(false);

  const champs = useMemo(() => new Map(conferenceChampions(data, result.teams).map((c) => [
    c.team.team.id,
    c.status === "won" ? `${c.conf} champion`
      : c.status === "projected" ? `Projected ${c.conf} champion (title game vs ${c.titleGame!.opp.team.name})`
      : `${c.conf} leader`,
  ])), [data, result]);

  const confOptions = [...result.conferences.map((c) => c.conf), "Ind"];
  const visible = result.teams.filter(
    (t) => (conf === "All" || t.team.conf === conf) &&
      (!search || t.team.full.toLowerCase().includes(search.toLowerCase())),
  );
  const limited = !showAll && visible.length > TOP;

  return (
    <section>
      <div className="controls">
        <h2>Current Rankings</h2>
        <div className="toggle" role="tablist">
          <button className={view === "splits" ? "on" : ""} onClick={() => setView("splits")}>Splits</button>
          <button className={view === "tiers" ? "on" : ""} onClick={() => setView("tiers")}>Record vs rank tiers</button>
        </div>
        <select value={conf} onChange={(e) => setConf(e.target.value)} aria-label="Conference">
          <option value="All">All conferences</option>
          {confOptions.map((c) => <option key={c} value={c}>{c}</option>)}
        </select>
        <input type="search" placeholder="Search team…" value={search} onChange={(e) => setSearch(e.target.value)} />
        <span className="meta">{visible.length} teams</span>
      </div>
      <p className="hint">★ = conference champion (projected, until this weekend's title games are played).</p>
      <RankingsTable rows={visible} byId={result.byId} showConfRank={conf !== "All"} view={view}
        limit={limited ? TOP : undefined} champs={champs} />
      {visible.length > TOP && (
        <div className="show-more">
          <button className="btn" onClick={() => setShowAll(!showAll)}>
            {showAll ? `Show top ${TOP} only` : `Show more (all ${visible.length})`}
          </button>
        </div>
      )}
    </section>
  );
}
