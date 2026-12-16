import { useEffect, useMemo, useState, type ReactNode } from "react";
import type { Ctx, SeasonKey } from "../CfbApp";
import { HIST_SEASONS } from "../data";
import { TeamSheet } from "../TeamSheet";
import type { LiveTeam, Sheet, Universe } from "../types";
import { CfpPath, RankChip, SeedOdds, TeamTag, Toggle, f1, pct, rec, sgn } from "../ui";

export function TeamModal({ u, id, ctx, season, onClose, onTeam }: { u: Universe; id: string; ctx: Ctx; season: SeasonKey; onClose: () => void; onTeam?: (id: string) => void }) {
  useEffect(() => {
    const k = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", k);
    return () => window.removeEventListener("keydown", k);
  }, [onClose]);
  return (
    <div className="modal-back" onClick={onClose}>
      <div className="modal" onClick={(e) => e.stopPropagation()}>
        <button className="modal-x" onClick={onClose}>×</button>
        <TeamSheet u={u} id={id} weeks={ctx.weeks(season)} onTeam={onTeam}
          onCompare={u.live ? ctx.toggleCompare : undefined} inCompare={ctx.compare.includes(id)} />
      </div>
    </div>
  );
}

export function SeasonPicker({ value, onChange, ctx }: { value: SeasonKey; onChange: (k: SeasonKey) => void; ctx: Ctx }) {
  return (
    <select value={value} onChange={(e) => { const k = e.target.value as SeasonKey; ctx.ensure(k); onChange(k); }}>
      <option value="live">{ctx.live.season} (live)</option>
      {HIST_SEASONS.map((s) => <option key={s} value={String(s)}>{s} (selection day)</option>)}
    </select>
  );
}

interface Col { key: string; label: string; title?: string; v: (t: Sheet) => number | null; show: (t: Sheet) => ReactNode; asc?: boolean }

const r = (k: keyof Sheet, label: string, title?: string): Col => ({
  key: k as string, label, title, asc: true, v: (t) => t[k] as number, show: (t) => <RankChip r={t[k] as number} n={136} />,
});
const num = (k: keyof Sheet, label: string, f: (x: number) => string, asc = false, title?: string): Col => ({
  key: k as string, label, title, asc, v: (t) => t[k] as number | null, show: (t) => (t[k] == null ? "–" : f(t[k] as number)),
});
const wl = (w: keyof Sheet, l: keyof Sheet, key: string, label: string, title?: string): Col => ({
  key, label, title, v: (t) => (t[w] as number) - 0.6 * (t[l] as number), show: (t) => rec(t[w] as number, t[l] as number),
});
const P = (t: Sheet) => (t as LiveTeam).proj;

export const VIEWS = (weeks: number[]): Record<"resume" | "power" | "advanced" | "projection", Col[]> => ({
  resume: [
    { key: "cfp", label: "CFP", title: "Committee ranking", asc: true, v: (t) => t.cfp ?? 99, show: (t) => (t.cfp ? <b>{t.cfp}</b> : <span className="muted">–</span>) },
    { key: "path", label: "Weekly", v: (t) => t.cfp ?? 99, asc: true, show: (t) => <CfpPath path={t.path} weeks={weeks} w={70} h={20} /> },
    r("idx", "Index", "Summit Index"),
    { key: "rec", label: "W-L", v: (t) => t.w - 1.2 * t.l, show: (t) => rec(t.w, t.l) },
    wl("t25w", "t25l", "t25", "vs Top 25"),
    wl("q1w", "q1l", "q1", "Q1"), wl("q2w", "q2l", "q2", "Q2"),
    { key: "bad", label: "Q3/Q4 L", asc: true, v: (t) => t.badl, show: (t) => t.badl },
    wl("rnw", "rnl", "rn", "Road/N"),
    num("wab", "WAB", (x) => sgn(x, 2), false, "Wins above the playoff bubble team"),
    r("sor_rank", "SOR", "Strength of record"), r("sos_rank", "SOS"), r("ncsos_rank", "NC SOS"),
  ],
  power: [
    r("pow_rank", "Rank"),
    num("power", "Power", (x) => sgn(x), false, "Points better than an average FBS team, neutral field"),
    num("adjo", "Adj. Off", (x) => x.toFixed(1)), num("adjd", "Adj. Def", (x) => x.toFixed(1), true),
    num("sos", "SOS", (x) => sgn(x)), num("conf_pw", "Conf", (x) => sgn(x), false, "Conference strength"),
    r("idx", "Index"),
  ],
  advanced: [
    num("adj_ypp", "Adj YPP", (x) => x.toFixed(2)), num("adj_dypp", "Adj opp YPP", (x) => x.toFixed(2), true),
    num("ypp", "YPP", (x) => x.toFixed(2)), num("d_ypp", "Opp YPP", (x) => x.toFixed(2), true),
    num("ypa", "Yds/pass", (x) => x.toFixed(1)), num("ypr", "Yds/rush", (x) => x.toFixed(1)),
    num("third", "3rd %", (x) => pct(x, 1)), num("d_third", "Opp 3rd %", (x) => pct(x, 1), true),
    num("tomargin", "TO +/-", (x) => sgn(x, 2)), num("pen", "Pen/g", (x) => f1(x), true), num("top", "TOP", (x) => f1(x)),
  ],
  projection: [
    { key: "pf", label: "Playoff", v: (t) => P(t).field, show: (t) => pct(P(t).field) },
    { key: "bye", label: "Bye", v: (t) => P(t).bye, show: (t) => pct(P(t).bye) },
    { key: "prec", label: "Proj W-L", v: (t) => P(t).w - P(t).l, show: (t) => rec(P(t).w, P(t).l) },
    { key: "dist", label: "Seed odds", v: (t) => P(t).field, show: (t) => <SeedOdds seeds={P(t).seeds} field={P(t).field} /> },
  ],
});

export function SheetsTab({ ctx }: { ctx: Ctx }) {
  const [season, setSeason] = useState<SeasonKey>("live");
  const [view, setView] = useState<"resume" | "power" | "advanced" | "projection">("resume");
  const [q, setQ] = useState("");
  const [conf, setConf] = useState("");
  const [sort, setSort] = useState<{ key: string; asc: boolean }>({ key: "idx", asc: true });
  const [open, setOpen] = useState<string | null>(null);
  const u = ctx.universe(season);
  const views = useMemo(() => VIEWS(ctx.weeks(season)), [ctx, season]);
  const confs = useMemo(() => (u ? [...new Set(u.teams.map((t) => t.conf))].sort() : []), [u]);
  if (!u) return <p className="meta">Loading season…</p>;
  const v = (season !== "live" && (view === "projection" || view === "advanced")) || (view === "projection" && !ctx.live.sims) ? "resume" : view;
  const cols = views[v];
  const col = cols.find((c) => c.key === sort.key) ?? views.resume.find((c) => c.key === "idx")!;
  const rows = u.teams
    .filter((t) => (!conf || t.conf === conf) && (!q || t.name.toLowerCase().includes(q.toLowerCase())))
    .sort((a, b) => {
      const c = (col.v(a) ?? -1e9) - (col.v(b) ?? -1e9);
      return sort.asc ? c : -c;
    });
  const opts: [typeof view, string][] = [["resume", "Résumé"], ["power", "Power"]];
  if (season === "live") opts.push(["advanced", "Advanced"]);
  if (season === "live" && ctx.live.sims) opts.push(["projection", "Projection"]);

  return (
    <div>
      <div className="controls">
        <h2>Team résumés</h2>
        <SeasonPicker value={season} onChange={setSeason} ctx={ctx} />
        <Toggle value={v} onChange={setView} options={opts} />
        <select value={conf} onChange={(e) => setConf(e.target.value)}>
          <option value="">All conferences</option>
          {confs.map((c) => <option key={c}>{c}</option>)}
        </select>
        <input placeholder="Search teams" value={q} onChange={(e) => setQ(e.target.value)} />
      </div>
      <p className="hint">
        What the committee weighs: record, wins over good teams by quadrant, losses, schedule strength, plus Summit's power rating
        and yards-per-play efficiency. <b>CFP</b> is the committee's own ranking and <b>Weekly</b> its path through every release.
        Click a row for the full résumé. Use <b>+</b> to add up to four teams to Compare.
        {season !== "live" && " Past seasons show résumés on selection day, with the seed each team got (before 2024: the seed today's 12-team rules would have given it)."}
      </p>
      <div className="table-wrap">
        <table className="rankings sheets">
          <thead>
            <tr>
              {season === "live" && <th />}
              <th className="left">Team</th>
              {u.actual && <th title="Playoff seed">Seed</th>}
              {cols.map((c) => (
                <th key={c.key} title={c.title} className={`sortable ${sort.key === c.key ? "sorted" : ""}`}
                  onClick={() => setSort({ key: c.key, asc: sort.key === c.key ? !sort.asc : !!c.asc })}>
                  {c.label}{sort.key === c.key ? (sort.asc ? " ▲" : " ▼") : ""}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {rows.map((t, i) => (
              <tr key={t.id} className={`team-row ${i % 2 ? "alt" : ""}`} onClick={() => setOpen(t.id)}>
                {season === "live" && (
                  <td onClick={(e) => { e.stopPropagation(); ctx.toggleCompare(t.id); }}>
                    <button className={`plus ${ctx.compare.includes(t.id) ? "on" : ""}`} title="Add to compare">{ctx.compare.includes(t.id) ? "✓" : "+"}</button>
                  </td>
                )}
                <td className="team-cell"><TeamTag t={t} sub={<>{t.conf}{u.champsFixed && Object.values(u.champs).includes(t.id) && <span className="aq"> ★</span>}</>} /></td>
                {u.actual && <td className="num seed-cell">{u.actual.seeds.get(t.id) ?? <span className="muted">–</span>}</td>}
                {cols.map((c) => <td key={c.key} className="num">{c.show(t)}</td>)}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {open && <TeamModal u={u} id={open} ctx={ctx} season={season} onClose={() => setOpen(null)} onTeam={setOpen} />}
    </div>
  );
}
