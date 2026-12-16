import { useEffect, useMemo, useState, type ReactNode } from "react";
import type { Ctx, SeasonKey } from "../CbbApp";
import { HIST_SEASONS } from "../data";
import { TeamSheet } from "../TeamSheet";
import type { LiveTeam, Sheet, Universe } from "../types";
import { RankChip, SeedDist, TeamTag, Toggle, pct, rec, sgn } from "../ui";

export function TeamModal({ u, id, ctx, onClose, onTeam }: { u: Universe; id: string; ctx: Ctx; onClose: () => void; onTeam?: (id: string) => void }) {
  useEffect(() => {
    const k = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", k);
    return () => window.removeEventListener("keydown", k);
  }, [onClose]);
  return (
    <div className="modal-back" onClick={onClose}>
      <div className="modal" onClick={(e) => e.stopPropagation()}>
        <button className="modal-x" onClick={onClose}>×</button>
        <TeamSheet u={u} id={id} onTeam={onTeam}
          onCompare={u.live ? ctx.toggleCompare : undefined} inCompare={ctx.compare.includes(id)} />
      </div>
    </div>
  );
}

export function SeasonPicker({ value, onChange, ctx }: { value: SeasonKey; onChange: (k: SeasonKey) => void; ctx: Ctx }) {
  return (
    <select value={value} onChange={(e) => { const k = e.target.value as SeasonKey; ctx.ensure(k); onChange(k); }}>
      <option value="live">{ctx.live.season - 1}-{String(ctx.live.season).slice(2)} (live)</option>
      {HIST_SEASONS.map((s) => <option key={s} value={String(s)}>{s - 1}-{String(s).slice(2)} (Selection Sunday)</option>)}
    </select>
  );
}

interface Col { key: string; label: string; title?: string; v: (t: Sheet) => number | string | null; show: (t: Sheet) => ReactNode; asc?: boolean }

const r = (k: keyof Sheet, label: string, title?: string): Col => ({
  key: k as string, label, title, asc: true, v: (t) => t[k] as number, show: (t) => <RankChip r={t[k] as number} />,
});
const num = (k: keyof Sheet, label: string, f: (x: number) => string, asc = false, title?: string): Col => ({
  key: k as string, label, title, asc, v: (t) => t[k] as number | null, show: (t) => (t[k] == null ? "–" : f(t[k] as number)),
});
const qcol = (q: 1 | 2 | 3 | 4): Col => ({
  key: `q${q}`, label: `Q${q}`, v: (t) => (q <= 2 ? 1 : -1) * ((t[`q${q}w` as keyof Sheet] as number) - (t[`q${q}l` as keyof Sheet] as number) * (q <= 2 ? 0.5 : 2)),
  show: (t) => rec(t[`q${q}w` as keyof Sheet] as number, t[`q${q}l` as keyof Sheet] as number),
});

const VIEWS: Record<"resume" | "efficiency" | "factors" | "projection", Col[]> = {
  resume: [
    r("net", "NET", "Summit NET (stand-in for the NCAA NET)"),
    { key: "rec", label: "W-L", v: (t) => t.w - t.l, show: (t) => rec(t.w, t.l) },
    { key: "conf", label: "Conf", v: (t) => t.cw - t.cl, show: (t) => rec(t.cw, t.cl) },
    { key: "rn", label: "Road/N", v: (t) => t.rnw - t.rnl, show: (t) => rec(t.rnw, t.rnl) },
    { key: "q1a", label: "Q1-A", v: (t) => t.q1aw - 0.5 * t.q1al, show: (t) => rec(t.q1aw, t.q1al) },
    qcol(1), qcol(2), qcol(3), qcol(4),
    num("wab", "WAB", (x) => sgn(x, 2), false, "Wins above bubble"),
    r("sor_rank", "SOR", "Strength of record"),
    r("sos_rank", "SOS"), r("ncsos_rank", "NC SOS"),
  ],
  efficiency: [
    r("em_rank", "Rank"),
    num("adjem", "AdjEM", (x) => sgn(x)),
    num("adjo", "AdjO", (x) => x.toFixed(1)),
    num("adjd", "AdjD", (x) => x.toFixed(1), true),
    num("adjt", "Tempo", (x) => x.toFixed(1)),
    num("sos", "SOS (EM)", (x) => sgn(x)),
    num("conf_em", "Conf EM", (x) => sgn(x)),
    r("net", "NET"),
  ],
  factors: [
    num("efg", "eFG%", (x) => pct(x, 1)), num("tovr", "TO%", (x) => pct(x, 1), true), num("orbr", "OR%", (x) => pct(x, 1)),
    num("ftr", "FTR", (x) => pct(x, 1)), num("par3", "3PA%", (x) => pct(x, 1)),
    num("d_efg", "Opp eFG%", (x) => pct(x, 1), true), num("d_tovr", "Opp TO%", (x) => pct(x, 1)),
    num("d_orbr", "Opp OR%", (x) => pct(x, 1), true), num("d_ftr", "Opp FTR", (x) => pct(x, 1), true),
  ],
  projection: [
    { key: "bid", label: "Bid", v: (t) => (t as LiveTeam).proj.bid, show: (t) => pct((t as LiveTeam).proj.bid) },
    { key: "auto", label: "Auto", v: (t) => (t as LiveTeam).proj.auto, show: (t) => pct((t as LiveTeam).proj.auto) },
    { key: "avg", label: "Avg seed", asc: true, v: (t) => (t as LiveTeam).proj.avgSeed ?? 99, show: (t) => (t as LiveTeam).proj.avgSeed?.toFixed(1) ?? "–" },
    { key: "one", label: "1 seed", v: (t) => (t as LiveTeam).proj.lines[0] ?? 0, show: (t) => pct((t as LiveTeam).proj.lines[0]) },
    { key: "pin", label: "Opening Rd", v: (t) => (t as LiveTeam).proj.playin, show: (t) => pct((t as LiveTeam).proj.playin) },
    { key: "prec", label: "Proj W-L", v: (t) => (t as LiveTeam).proj.w - (t as LiveTeam).proj.l, show: (t) => rec((t as LiveTeam).proj.w, (t as LiveTeam).proj.l) },
    { key: "pwab", label: "Proj WAB", v: (t) => (t as LiveTeam).proj.wab, show: (t) => sgn((t as LiveTeam).proj.wab, 1) },
    { key: "dist", label: "Seed odds", v: (t) => (t as LiveTeam).proj.bid, show: (t) => <SeedDist lines={(t as LiveTeam).proj.lines} bid={(t as LiveTeam).proj.bid} team={t} /> },
  ],
};

export function SheetsTab({ ctx }: { ctx: Ctx }) {
  const [season, setSeason] = useState<SeasonKey>("live");
  const [view, setView] = useState<keyof typeof VIEWS>("resume");
  const [q, setQ] = useState("");
  const [conf, setConf] = useState("");
  const [sort, setSort] = useState<{ key: string; asc: boolean }>({ key: "net", asc: true });
  const [open, setOpen] = useState<string | null>(null);
  const [limit, setLimit] = useState(100);
  const u = ctx.universe(season);

  const confs = useMemo(() => (u ? [...new Set(u.teams.map((t) => t.conf))].sort() : []), [u]);
  if (!u) return <p className="meta">Loading season…</p>;
  const cols = VIEWS[season !== "live" && view === "projection" ? "resume" : view];
  const col = cols.find((c) => c.key === sort.key) ?? VIEWS.resume[0]!;
  const rows = u.teams
    .filter((t) => (!conf || t.conf === conf) && (!q || t.name.toLowerCase().includes(q.toLowerCase())))
    .sort((a, b) => {
      const x = col.v(a), y = col.v(b);
      const c = typeof x === "string" ? x.localeCompare(String(y)) : ((x as number) ?? -1e9) - ((y as number) ?? -1e9);
      return sort.asc ? c : -c;
    });
  const actual = u.actual;

  return (
    <div>
      <div className="controls">
        <h2>Team sheets</h2>
        <SeasonPicker value={season} onChange={setSeason} ctx={ctx} />
        <Toggle value={view} onChange={setView} options={[["resume", "Résumé"], ["efficiency", "Efficiency"], ["factors", "Four Factors"], ...(season === "live" ? [["projection", "Projection"] as ["projection", string]] : [])]} />
        <select value={conf} onChange={(e) => setConf(e.target.value)}>
          <option value="">All conferences</option>
          {confs.map((c) => <option key={c}>{c}</option>)}
        </select>
        <input placeholder="Search teams" value={q} onChange={(e) => setQ(e.target.value)} />
      </div>
      <p className="hint">
        The numbers the committee sees: NET rank, quadrant records, WAB, strength of record and schedule, plus
        tempo-free efficiency and the four factors. Click a row for the full team sheet. Use <b>+</b> to add up to four teams to Compare.
        {season !== "live" && " Past seasons show résumés as of Selection Sunday, with the seed each team actually got."}
      </p>
      <div className="table-wrap">
        <table className="rankings sheets">
          <thead>
            <tr>
              {season === "live" && <th />}
              <th className="left">Team</th>
              {actual && <th title="Actual seed">Seed</th>}
              {cols.map((c) => (
                <th key={c.key} title={c.title} className={`sortable ${sort.key === c.key ? "sorted" : ""}`}
                  onClick={() => setSort({ key: c.key, asc: sort.key === c.key ? !sort.asc : !!c.asc })}>
                  {c.label}{sort.key === c.key ? (sort.asc ? " ▲" : " ▼") : ""}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {rows.slice(0, limit).map((t, i) => (
              <tr key={t.id} className={`team-row ${i % 2 ? "alt" : ""}`} onClick={() => setOpen(t.id)}>
                {season === "live" && (
                  <td onClick={(e) => { e.stopPropagation(); ctx.toggleCompare(t.id); }}>
                    <button className={`plus ${ctx.compare.includes(t.id) ? "on" : ""}`} title="Add to compare">{ctx.compare.includes(t.id) ? "✓" : "+"}</button>
                  </td>
                )}
                <td className="team-cell"><TeamTag t={t} sub={t.conf} /></td>
                {actual && <td className="num seed-cell">{actual.seeds.get(t.id) ?? <span className="muted">–</span>}</td>}
                {cols.map((c) => <td key={c.key} className="num">{c.show(t)}</td>)}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {rows.length > limit && <p className="center"><button className="btn mt" onClick={() => setLimit(limit + 150)}>Show more ({rows.length - limit} left)</button></p>}
      {open && <TeamModal u={u} id={open} ctx={ctx} onClose={() => setOpen(null)} onTeam={setOpen} />}
    </div>
  );
}
