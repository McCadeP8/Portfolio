import { useEffect, useMemo, useState, type ReactNode } from "react";
import { Logo } from "../cbb/ui";
import "./schedule.css";

/** One team in a schedule game, already in display form. */
export interface SideInfo {
  id: string; name: string; espn?: string | null; logo?: string | null; conf: string;
  /** rank to show as a chip (NET, CFP ranking...), null = unranked */
  rank: number | null; rankLabel: string;
  rec: string;
  /** ESPN primary and alternate colors (hex, no #) */
  color?: string | null; alt?: string | null;
}

/**
 * What a result is worth: the team's odds now, in the sims where it wins and where it loses.
 * kind "pct": shares; "seed": an average seed line (lower is better); "text": words only.
 */
export interface Stake {
  label: string; kind: "pct" | "seed" | "text";
  now: number | null; w: number | null; l: number | null;
  wText?: string; lText?: string;
}

export interface SchedGame {
  id: string; date: string;
  home: SideInfo; away: SideInfo;
  neutral: boolean; site: string | null; note: string | null; confGame: boolean;
  done: boolean; hs: number | null; as: number | null;
  /** home win probability and projected home margin / total points (upcoming games, or pre-game for finals) */
  pHome: number | null; spread: number | null; total: number | null;
  stakes: { h: Stake[]; a: Stake[] };
  /** short labels shown on the card ("Q1 chance", "Bubble", "CFP"...) */
  tags: string[];
  /** points by period (halves or quarters, then overtimes), when known */
  lines?: { h: number[]; a: number[] };
  /** halves (basketball) or quarters (football): how many regulation periods */
  periods: number;
}

export interface Filter { id: string; label: string; test: (g: SchedGame) => boolean }

const pctTxt = (x: number | null | undefined) => (x == null ? "—" : x >= 0.995 && x < 1 ? ">99%" : x > 0 && x < 0.005 ? "<1%" : `${Math.round(100 * x)}%`);
export const stakeTxt = (s: Stake, v: number | null | undefined) =>
  s.kind === "pct" ? pctTxt(v) : s.kind === "seed" ? (v == null ? "—" : v.toFixed(1)) : "";

/** Size of a stake's swing on a common 0-1 scale (a seed line is worth about 1/8 of a bid). */
export const swing = (s: Stake) => {
  if (s.kind === "text" || s.w == null || s.l == null) return 0;
  return s.kind === "pct" ? Math.abs(s.w - s.l) : Math.abs(s.w - s.l) / 8;
};
export const gameWeight = (g: SchedGame) => Math.max(0, ...g.stakes.h.map(swing)) + Math.max(0, ...g.stakes.a.map(swing));

/** Local calendar day of an ISO time, as YYYY-MM-DD. */
export const dayKey = (iso: string) => new Date(iso).toLocaleDateString("en-CA");
const dayLabel = (key: string) => {
  const today = new Date().toLocaleDateString("en-CA");
  const d = new Date(`${key}T12:00:00`);
  const base = d.toLocaleDateString("en-US", { weekday: "short", month: "short", day: "numeric" });
  if (key === today) return `Today · ${base}`;
  const tm = new Date(); tm.setDate(tm.getDate() + 1);
  if (key === tm.toLocaleDateString("en-CA")) return `Tomorrow · ${base}`;
  const ys = new Date(); ys.setDate(ys.getDate() - 1);
  if (key === ys.toLocaleDateString("en-CA")) return `Yesterday · ${base}`;
  return base;
};
const timeTxt = (iso: string) => new Date(iso).toLocaleTimeString("en-US", { hour: "numeric", minute: "2-digit" });

type Sort = "time" | "stakes" | "close";

export function ScheduleView({ games, filters, detail, intro, onTeam, emptyNote }: {
  games: SchedGame[];
  filters: Filter[];
  /** sport-specific sections for the game modal (preview or recap) */
  detail: (g: SchedGame) => ReactNode;
  intro: ReactNode;
  onTeam: (id: string) => void;
  emptyNote?: string;
}) {
  const days = useMemo(() => [...new Set(games.map((g) => dayKey(g.date)))].sort(), [games]);
  const today = new Date().toLocaleDateString("en-CA");
  const initialDay = () => {
    const q = new URLSearchParams(window.location.hash.split("?")[1] ?? "").get("d");
    if (q && days.includes(q)) return q;
    const gid = new URLSearchParams(window.location.hash.split("?")[1] ?? "").get("g");
    const gg = gid ? games.find((x) => x.id === gid) : undefined;
    if (gg) return dayKey(gg.date);
    return days.find((d) => d >= today) ?? days.at(-1) ?? today;
  };
  const [day, setDay] = useState<string>(initialDay);
  const [filter, setFilter] = useState<string>("all");
  const [sort, setSort] = useState<Sort>("stakes");
  // ?g=<game id> opens that game (shareable link); ?d=<YYYY-MM-DD> picks the day
  const [open, setOpenState] = useState<SchedGame | null>(() => {
    const id = new URLSearchParams(window.location.hash.split("?")[1] ?? "").get("g");
    return id ? games.find((g) => g.id === id) ?? null : null;
  });
  const setOpen = (g: SchedGame | null) => {
    setOpenState(g);
    const [path, q] = window.location.hash.slice(1).split("?");
    const params = new URLSearchParams(q ?? "");
    if (g) { params.set("g", g.id); params.set("d", dayKey(g.date)); } else params.delete("g");
    const qs = params.toString();
    history.replaceState(null, "", `#${path}${qs ? `?${qs}` : ""}`);
  };
  useEffect(() => { if (!days.includes(day) && days.length) setDay(initialDay()); }, [days]); // eslint-disable-line react-hooks/exhaustive-deps
  // a game link (e.g. from a team's game log) while this tab is already showing
  useEffect(() => {
    const on = () => {
      const id = new URLSearchParams(window.location.hash.split("?")[1] ?? "").get("g");
      const gg = id ? games.find((x) => x.id === id) : undefined;
      if (gg) { setOpenState(gg); setDay(dayKey(gg.date)); }
    };
    window.addEventListener("hashchange", on);
    return () => window.removeEventListener("hashchange", on);
  }, [games]);

  const i = days.indexOf(day);
  const strip = days.slice(Math.max(0, i - 3), Math.max(0, i - 3) + 7);
  const f = filters.find((x) => x.id === filter) ?? filters[0]!;
  const shown = games.filter((g) => dayKey(g.date) === day && f.test(g)).sort((a, b) =>
    sort === "stakes" ? gameWeight(b) - gameWeight(a)
      : sort === "close" ? Math.abs((a.pHome ?? 0.5) - 0.5) - Math.abs((b.pHome ?? 0.5) - 0.5)
        : a.date.localeCompare(b.date) || gameWeight(b) - gameWeight(a));
  const counts = (d: string) => games.filter((g) => dayKey(g.date) === d && f.test(g)).length;

  return (
    <div>
      <div className="controls">
        <h2>Schedule</h2>
        <select value={filter} onChange={(e) => setFilter(e.target.value)}>
          {filters.map((x) => <option key={x.id} value={x.id}>{x.label}</option>)}
        </select>
        <span className="sched-sort">
          {([["time", "By time"], ["stakes", "Biggest stakes"], ["close", "Closest"]] as [Sort, string][]).map(([k, l]) => (
            <button key={k} className={`chip ${sort === k ? "on" : ""}`} onClick={() => setSort(k)}>{l}</button>
          ))}
        </span>
      </div>
      <p className="hint">{intro}</p>

      <div className="day-strip">
        <button className="chip" disabled={i <= 0} onClick={() => setDay(days[i - 1]!)}>‹</button>
        {strip.map((d) => (
          <button key={d} className={`day-chip ${d === day ? "on" : ""} ${d === today ? "today" : ""}`} onClick={() => setDay(d)}>
            <span>{dayLabel(d)}</span><span className="muted small">{counts(d)} game{counts(d) === 1 ? "" : "s"}</span>
          </button>
        ))}
        <button className="chip" disabled={i >= days.length - 1} onClick={() => setDay(days[i + 1]!)}>›</button>
      </div>

      {shown.length === 0 && <p className="muted">{emptyNote ?? "No games on this day match the filter."}</p>}
      <div className="sched-grid">
        {shown.map((g) => <GameCard key={g.id} g={g} onOpen={() => setOpen(g)} />)}
      </div>

      {open && <GameModal g={open} detail={detail} onClose={() => setOpen(null)} onTeam={(id) => { setOpen(null); onTeam(id); }} />}
    </div>
  );
}

/** The stake to show on the card: once a game is final, where the result leaves the team (text);
 * before it, the number that moves most (none if nothing moves a point), else the text. */
const topStake = (ss: Stake[], decided: boolean) => {
  const t = ss.find((s) => s.kind === "text");
  if (t && decided) return t;
  const best = [...ss].sort((a, b) => swing(b) - swing(a))[0];
  return best && swing(best) >= 0.01 ? best : t;
};

function CardSide({ t, score, won, p, stake }: { t: SideInfo; score: number | null; won: boolean | null; p: number | null; stake?: Stake }) {
  return (
    <div className={`gc-side ${won === false ? "lost" : ""}`}>
      <Logo t={t} size={28} />
      <div className="gc-team">
        <div className="gc-name">
          {t.rank != null && <span className="gc-rank" title={t.rankLabel}>{t.rank}</span>}
          <b>{t.name}</b> <span className="muted small">{t.rec}</span>
        </div>
        {stake && (
          stake.kind === "text"
            ? <div className="gc-stake small">
              {won === true ? <><span className="pos">W</span> {stake.wText}</>
                : won === false ? <><span className="neg">L</span> {stake.lText}</>
                  : <><span className="muted">{stake.label}</span> <span className="pos">W</span> {stake.wText}{stake.lText && <> · <span className="neg">L</span> {stake.lText}</>}</>}
            </div>
            : <div className="gc-stake small" title={`${stake.label}: now ${stakeTxt(stake, stake.now)}`}>
              <span className="muted">{stake.label}</span> <span className="pos">W {stakeTxt(stake, stake.w)}</span> · <span className="neg">L {stakeTxt(stake, stake.l)}</span>
            </div>
        )}
      </div>
      <div className="gc-right">
        {score != null ? <span className={`gc-score ${won ? "win" : ""}`}>{score}</span>
          : p != null ? <span className="gc-prob">{pctTxt(p)}</span> : null}
      </div>
    </div>
  );
}

function GameCard({ g, onOpen }: { g: SchedGame; onOpen: () => void }) {
  const hw = g.done && g.hs != null && g.as != null ? g.hs > g.as : null;
  const fav = g.pHome == null ? null : g.pHome >= 0.5 ? g.home : g.away;
  const upset = g.done && g.pHome != null && hw != null && (hw ? g.pHome : 1 - g.pHome) < 0.35;
  return (
    <button className={`game-card ${g.done ? "done" : ""}`} onClick={onOpen}>
      <div className="gc-top small">
        <span>{g.done ? "Final" : timeTxt(g.date)}</span>
        {g.note && <span className="gc-note">{g.note}</span>}
        {g.tags.map((t) => <span key={t} className="gc-tag">{t}</span>)}
        {upset && <span className="gc-tag upset">Upset</span>}
        {g.confGame ? <span className="gc-tag conf gc-corner" title="Conference game">Conf</span>
          : !g.tags.includes("CFP") && !g.tags.includes("Bowl") && <span className="gc-tag gc-corner" title="Non-conference game">N-Conf</span>}
      </div>
      <CardSide t={g.away} score={g.as} won={hw == null ? null : !hw} p={g.pHome == null ? null : 1 - g.pHome} stake={topStake(g.stakes.a, hw != null)} />
      <CardSide t={g.home} score={g.hs} won={hw} p={g.pHome} stake={topStake(g.stakes.h, hw != null)} />
      <div className="gc-foot small muted">
        {g.neutral ? "Neutral" : `at ${g.home.name}`}{g.site ? ` · ${g.site}` : ""}
        {!g.done && fav && g.spread != null && <> · {fav.name} by {Math.abs(g.spread).toFixed(1)}</>}
      </div>
    </button>
  );
}

function GameModal({ g, detail, onClose, onTeam }: { g: SchedGame; detail: (g: SchedGame) => ReactNode; onClose: () => void; onTeam: (id: string) => void }) {
  useEffect(() => {
    const k = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", k);
    return () => window.removeEventListener("keydown", k);
  }, [onClose]);
  const hw = g.done && g.hs != null && g.as != null ? g.hs > g.as : null;
  const when = new Date(g.date).toLocaleString("en-US", { weekday: "long", month: "long", day: "numeric", hour: "numeric", minute: "2-digit" });
  const side = (t: SideInfo, score: number | null, won: boolean | null) => (
    <button className={`gm-team ${won === false ? "lost" : ""}`} onClick={() => onTeam(t.id)} title="Open team sheet">
      <Logo t={t} size={64} />
      <div className="gm-name">{t.rank != null && <span className="gc-rank">{t.rank}</span>}{t.name}</div>
      <div className="muted small">{t.rec} · {t.conf}</div>
      {score != null && <div className="gm-big">{score}</div>}
    </button>
  );
  const [ca, ch] = sideColors(g.away, g.home);
  const half = g.lines && g.lines.h.length >= g.periods ? halfScore(g.lines, g.periods) : null;
  const rows = Math.max(g.stakes.h.length, g.stakes.a.length);
  return (
    <div className="modal-back" onClick={onClose}>
      <div className="modal game-modal" onClick={(e) => e.stopPropagation()}>
        <button className="modal-x" onClick={onClose}>×</button>
        <div className="muted small center">{g.note ? `${g.note} · ` : ""}{when}{g.site ? ` · ${g.site}` : ""}{g.neutral ? " (neutral)" : ""}</div>
        <div className="gm-head">
          {side(g.away, g.as, hw == null ? null : !hw)}
          <div className="gm-mid">
            <div className="gm-vs">{g.done ? `Final${g.lines && g.lines.h.length > g.periods ? ` (${g.lines.h.length - g.periods > 1 ? `${g.lines.h.length - g.periods}` : ""}OT)` : ""}` : g.neutral ? "vs" : "at"}</div>
            {half && <div className="small">Halftime: {g.away.name} {half[0]}, {g.home.name} {half[1]}</div>}
            {g.spread != null && (
              <div className="small">{g.done ? "Projected: " : ""}{g.spread >= 0 ? g.home.name : g.away.name} by {Math.abs(g.spread).toFixed(1)}</div>
            )}
            {g.total != null && <div className="muted small">Projected total {g.total.toFixed(0)}</div>}
            {g.spread != null && g.total != null && (
              <div className="muted small">Projected score {Math.round((g.total - g.spread) / 2)}-{Math.round((g.total + g.spread) / 2)}</div>
            )}
          </div>
          {side(g.home, g.hs, hw)}
        </div>
        {g.pHome != null && (
          <WinBar away={g.away} home={g.home} pHome={g.pHome} ca={ca} ch={ch} label={g.done ? "Pre-game win odds" : "Win probability"} />
        )}
        {g.lines && <LineScore g={g} />}

        {rows > 0 && (
          <div className="panel mt">
            <h3>{g.done ? "What was on the line" : "What winning means"}</h3>
            <div className="stake-cols">
              {([["a", g.away, hw == null ? null : !hw], ["h", g.home, hw]] as const).map(([k, t, won]) => (
                <div key={k}>
                  <div className="stake-team"><Logo t={t} size={20} /><b>{t.name}</b>{won != null && <span className={won ? "pos" : "neg"}>{won ? " won" : " lost"}</span>}</div>
                  {g.stakes[k].length === 0 && <div className="muted small">Nothing in the projections moves on this one.</div>}
                  {g.stakes[k].some((s) => s.kind !== "text") && (
                    <table className="stake-table">
                      <thead><tr><th className="left" /><th>Now</th><th>With a win</th><th>With a loss</th></tr></thead>
                      <tbody>
                        {g.stakes[k].filter((s) => s.kind !== "text").map((s) => (
                          <tr key={s.label}>
                            <td className="left">{s.label}</td>
                            <td className="num">{stakeTxt(s, s.now)}</td>
                            <td className={`num ${won === true ? "hit" : ""}`}>{stakeTxt(s, s.w)}</td>
                            <td className={`num ${won === false ? "hit" : ""}`}>{stakeTxt(s, s.l)}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  )}
                  {g.stakes[k].filter((s) => s.kind === "text").map((s) => (
                    <div key={s.label} className="small stake-text"><span className="muted">{s.label}:</span> <span className="pos">W</span> {s.wText}{s.lText && <> · <span className="neg">L</span> {s.lText}</>}</div>
                  ))}
                </div>
              ))}
            </div>
          </div>
        )}

        {detail(g)}
      </div>
    </div>
  );
}

export interface DuelRow {
  label: string; a: number | null; b: number | null; fmt: (x: number) => string;
  /** lower is better */
  low?: boolean;
  /** a style stat (tempo, pass rate...): neither side gets the edge */
  neutral?: boolean;
  /** display text instead of fmt (e.g. "30-59 (50.8%)"); a/b still decide who gets the edge */
  aText?: string; bText?: string;
  /** rank of each value (shown small beside it) */
  aRank?: number | null; bRank?: number | null;
  /** section header row instead of a stat */
  head?: boolean;
}

/** Two teams' numbers side by side, the better one highlighted (higher-is-better unless `low`). */
/** Two teams' numbers side by side (away left, home right, as in the modal header), the better one highlighted. */
export function StatDuel({ rows, rankOf }: {
  rows: DuelRow[];
  /** how ranks read, e.g. "of 365" or "in the Big 12" */
  rankOf?: [string, string];
}) {
  const val = (x: number | null, text: string | undefined, fmt: (x: number) => string) => text ?? (x == null ? "—" : fmt(x));
  return (
    <table className="duel">
      <tbody>
        {rows.map((r) => {
          if (r.head) return <tr key={r.label} className="duel-head"><td colSpan={3}>{r.label}</td></tr>;
          const better = r.neutral || r.a == null || r.b == null || r.a === r.b ? 0 : (r.a > r.b) !== !!r.low ? -1 : 1;
          return (
            <tr key={r.label}>
              <td className={`num ${better < 0 ? "edge" : ""}`}>
                {r.aRank != null && <span className="duel-rank" title={rankOf ? `${ordinalN(r.aRank)} ${rankOf[0]}` : undefined}>{ordinalN(r.aRank)}</span>}
                {val(r.a, r.aText, r.fmt)}
              </td>
              <td className="duel-label muted small">{r.label}</td>
              <td className={`left ${better > 0 ? "edge" : ""}`}>
                {val(r.b, r.bText, r.fmt)}
                {r.bRank != null && <span className="duel-rank" title={rankOf ? `${ordinalN(r.bRank)} ${rankOf[1]}` : undefined}>{ordinalN(r.bRank)}</span>}
              </td>
            </tr>
          );
        })}
      </tbody>
    </table>
  );
}

export const ordinalN = (n: number) => {
  const s = ["th", "st", "nd", "rd"], v = n % 100;
  return n + (s[(v - 20) % 10] ?? s[v] ?? s[0]!);
};

/** Rank of each team on a stat (1 = best), among `pool`. Ties share the better rank. */
export function rankMap<T extends { id: string }>(pool: T[], get: (t: T) => number | null | undefined, low = false): Map<string, number> {
  const vals = pool.map((t) => [t.id, get(t)] as const).filter((x): x is readonly [string, number] => x[1] != null && Number.isFinite(x[1]));
  vals.sort((x, y) => (low ? x[1] - y[1] : y[1] - x[1]));
  const out = new Map<string, number>();
  vals.forEach(([id, v], i) => out.set(id, i > 0 && v === vals[i - 1]![1] ? out.get(vals[i - 1]![0])! : i + 1));
  return out;
}

// --------------------------------------------------------------------------- colors, win bar, line score

const hex = (c: string | null | undefined) => (c && /^[0-9a-f]{6}$/i.test(c) ? c : null);
const rgb = (c: string) => [0, 2, 4].map((i) => parseInt(c.slice(i, i + 2), 16)) as [number, number, number];
const lum = (c: string) => { const [r, g, b] = rgb(c); return (0.2126 * r + 0.7152 * g + 0.0722 * b) / 255; };
const dist = (a: string, b: string) => { const x = rgb(a), y = rgb(b); return Math.hypot(x[0] - y[0], x[1] - y[1], x[2] - y[2]); };

/** Each team's color for charts: primary unless it vanishes on the dark page (then alternate),
 * and the away team switches to its alternate if the two would look alike. */
export function sideColors(away: SideInfo, home: SideInfo): [string, string] {
  const pick = (t: SideInfo, fallback: string) => {
    const opts = [hex(t.color), hex(t.alt)].filter((c): c is string => !!c && lum(c) > 0.22 && lum(c) < 0.97);
    return opts[0] ?? fallback;
  };
  const h = pick(home, "6fb1fc");
  let a = pick(away, "f9844a");
  if (dist(a, h) < 130) {
    const alts = [hex(away.alt), hex(away.color), "f9844a", "f5f5f5"].filter((c): c is string => !!c && lum(c) > 0.22 && dist(c, h) >= 130);
    a = alts[0] ?? a;
  }
  return [`#${a}`, `#${h}`];
}

/** Text color that reads on a fill. */
const ink = (bg: string) => (lum(bg.slice(1)) > 0.6 ? "#0d1117" : "#ffffff");

function WinBar({ away, home, pHome, ca, ch, label }: { away: SideInfo; home: SideInfo; pHome: number; ca: string; ch: string; label: string }) {
  const pa = 1 - pHome;
  return (
    <div className="winbar-wrap">
      <div className="winbar-label muted small">{label}</div>
      <div className="winbar">
        <div className="wb-seg" style={{ width: `${100 * pa}%`, background: ca, color: ink(ca) }}>
          {pa >= 0.12 && <span><Logo t={away} size={18} />{away.name} {pctTxt(pa)}</span>}
        </div>
        <div className="wb-seg right" style={{ width: `${100 * pHome}%`, background: ch, color: ink(ch) }}>
          {pHome >= 0.12 && <span>{pctTxt(pHome)} {home.name}<Logo t={home} size={18} /></span>}
        </div>
      </div>
      {(pa < 0.12 || pHome < 0.12) && (
        <div className="winbar-under small"><span>{away.name} {pctTxt(pa)}</span><span>{home.name} {pctTxt(pHome)}</span></div>
      )}
    </div>
  );
}

/** Score after the first half: halves for basketball (periods 2), quarters 1-2 for football (periods 4). */
function halfScore(l: { h: number[]; a: number[] }, periods: number): [number, number] {
  const n = periods / 2;
  const sum = (x: number[]) => x.slice(0, n).reduce((s, v) => s + v, 0);
  return [sum(l.a), sum(l.h)];
}

function LineScore({ g }: { g: SchedGame }) {
  const l = g.lines!;
  const n = Math.max(l.h.length, l.a.length);
  const head = (i: number) => (i < g.periods ? (g.periods === 2 ? ["1st", "2nd"][i] : `Q${i + 1}`) : `OT${i - g.periods > 0 ? i - g.periods + 1 : ""}`);
  return (
    <table className="linescore">
      <thead><tr><th className="left" />{Array.from({ length: n }, (_, i) => <th key={i}>{head(i)}</th>)}<th>T</th></tr></thead>
      <tbody>
        {([["a", g.away, g.as], ["h", g.home, g.hs]] as const).map(([k, t, tot]) => (
          <tr key={k}>
            <td className="left"><Logo t={t} size={16} /> {t.name}</td>
            {Array.from({ length: n }, (_, i) => <td key={i}>{l[k][i] ?? ""}</td>)}
            <td><b>{tot}</b></td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

// --------------------------------------------------------------------------- points distribution

/**
 * Projected points for this game: each team's score as a normal curve around its projection.
 * sd is the model's spread on one team's score (the game margin's spread over √2, treating
 * the two scores as independent). Finals mark the actual scores.
 */
export function PointsDist({ away, home, aMean, hMean, sd, aActual, hActual }: {
  away: SideInfo; home: SideInfo; aMean: number; hMean: number; sd: number;
  aActual?: number | null; hActual?: number | null;
}) {
  const [ca, ch] = sideColors(away, home);
  const marks = [aMean, hMean, aActual, hActual].filter((x): x is number => x != null);
  const lo = Math.max(0, Math.floor(Math.min(...marks) - 3 * sd)), hi = Math.ceil(Math.max(...marks) + 3 * sd);
  const W = 460, H = 190, padL = 8, padR = 8, padT = 30, padB = 26;
  const xs = Array.from({ length: 161 }, (_, i) => lo + ((hi - lo) * i) / 160);
  const pdf = (m: number) => xs.map((x) => Math.exp(-0.5 * ((x - m) / sd) ** 2) / (sd * Math.sqrt(2 * Math.PI)));
  const da = pdf(aMean), dh = pdf(hMean);
  const ymax = Math.max(...da, ...dh) * 1.08;
  const X = (x: number) => padL + ((x - lo) / (hi - lo)) * (W - padL - padR);
  const Y = (y: number) => H - padB - (y / ymax) * (H - padT - padB);
  const path = (d: number[]) => `M${X(xs[0]!)},${Y(0)} ` + d.map((y, i) => `L${X(xs[i]!).toFixed(1)},${Y(y).toFixed(1)}`).join(" ") + ` L${X(xs.at(-1)!)},${Y(0)} Z`;
  const step = hi - lo > 80 ? 20 : hi - lo > 40 ? 10 : 5;
  const ticks = Array.from({ length: Math.floor((hi - lo) / step) + 2 }, (_, i) => Math.ceil(lo / step) * step + i * step).filter((t) => t <= hi);
  const anchor = (x: number) => (X(x) > W - 70 ? "end" : X(x) < 70 ? "start" : "middle");
  const mark = (x: number | null | undefined, c: string, label: string, row: number, dashed: boolean) => x == null ? null : (
    <g>
      <line x1={X(x)} x2={X(x)} y1={padT - 4} y2={H - padB} stroke={c} strokeWidth={dashed ? 1.5 : 2.5} strokeDasharray={dashed ? "4 3" : undefined} />
      <text x={X(x)} y={10 + row * 11} fill={c} fontSize={10.5} fontWeight={dashed ? 400 : 700} textAnchor={anchor(x)}>{label}</text>
    </g>
  );
  const final = aActual != null && hActual != null;
  const z80 = 1.2816;
  const range = (m: number) => `${Math.max(0, Math.round(m - z80 * sd))}–${Math.round(m + z80 * sd)}`;
  return (
    <div>
      <svg viewBox={`0 0 ${W} ${H}`} className="pts-dist" role="img" aria-label="Projected points for each team">
        {ticks.map((t) => <g key={t}><line x1={X(t)} x2={X(t)} y1={padT} y2={H - padB} stroke="var(--grid)" strokeWidth={0.6} />
          <text x={X(t)} y={H - 8} fill="var(--lighter)" fontSize={10} textAnchor="middle" opacity={0.7}>{t}</text></g>)}
        <path d={path(da)} fill={ca} fillOpacity={0.22} stroke={ca} strokeWidth={2} />
        <path d={path(dh)} fill={ch} fillOpacity={0.22} stroke={ch} strokeWidth={2} />
        {final ? <>
          {mark(aActual, ca, `${away.name} ${aActual}`, 0, false)}
          {mark(hActual, ch, `${home.name} ${hActual}`, 1, false)}
        </> : <>
          {mark(aMean, ca, `${away.name} ${Math.round(aMean)}`, 0, true)}
          {mark(hMean, ch, `${home.name} ${Math.round(hMean)}`, 1, true)}
        </>}
      </svg>
      <div className="pts-legend small">
        <span><i style={{ background: ca }} />{away.name}: projected {Math.round(aMean)} (80% range {range(aMean)}){final ? `, scored ${aActual}` : ""}</span>
        <span><i style={{ background: ch }} />{home.name}: projected {Math.round(hMean)} (80% range {range(hMean)}){final ? `, scored ${hActual}` : ""}</span>
      </div>
      <p className="muted small">{final ? "Curves: the pre-game projection (by tonight's ratings). Solid lines: the final score." : "Curves: how many points each team is likely to score. Dashed lines: the projection."}</p>
    </div>
  );
}

/** Last few results for a team, newest last. */
export function Form({ games }: { games: { win: boolean | null; label: string }[] }) {
  return (
    <span className="form">
      {games.map((g, i) => <i key={i} className={g.win ? "w" : "l"} title={g.label}>{g.win ? "W" : "L"}</i>)}
    </span>
  );
}

/** Go to a game's preview / recap on the Schedule tab (works from any tab). */
export function openGame(sport: "cbb" | "cfb", gid: string) {
  const h = `${sport}/schedule?g=${gid}`;
  if (window.location.hash.slice(1) === h) window.dispatchEvent(new HashChangeEvent("hashchange"));
  else window.location.hash = h;
}
