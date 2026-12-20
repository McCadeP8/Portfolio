import { useMemo } from "react";
import { openGame } from "../schedule/Schedule";
import type { LiveTeam, LogGame, Sheet, Universe } from "./types";
import { CfpPath, Logo, RankChip, SeedOdds, f1, pct, rec, sgn } from "./ui";

export function useRanks(u: Universe) {
  return useMemo(() => {
    const keys: [keyof Sheet, boolean][] = [["adjo", true], ["adjd", false], ["power", true], ["ypp", true], ["d_ypp", false],
      ["adj_ypp", true], ["adj_dypp", false], ["ypa", true], ["d_ypa", false], ["ypr", true], ["d_ypr", false],
      ["third", true], ["d_third", false], ["tomargin", true], ["pen", false], ["top", true]];
    const out = new Map<string, Map<string, number>>();
    for (const [k, high] of keys) {
      const m = new Map<string, number>();
      [...u.teams].filter((t) => t[k] != null).sort((a, b) => (high ? (b[k] as number) - (a[k] as number) : (a[k] as number) - (b[k] as number)))
        .forEach((t, i) => m.set(t.id, i + 1));
      out.set(k as string, m);
    }
    return (k: string, id: string) => out.get(k)?.get(id) ?? null;
  }, [u]);
}

const dateFmt = (s: string) => new Date(s).toLocaleDateString("en-US", { month: "short", day: "numeric" });

function GameRow({ g, u, onTeam }: { g: LogGame; u: Universe; onTeam?: (id: string) => void }) {
  const o = g.opp ? u.byId.get(g.opp) : undefined;
  return (
    <div className={`ts-game ${g.win === true ? "w" : g.win === false ? "l" : "f"}${g.gid ? " clickable" : ""}`}
      onClick={g.gid ? () => openGame("cfb", g.gid!) : undefined}
      title={[g.note, g.gid ? (g.done ? "Open the recap" : "Open the preview") : null].filter(Boolean).join(" · ") || undefined}>
      <span className="ts-loc">{g.loc === "H" ? "vs" : g.loc === "A" ? "@" : "N"}</span>
      {o ? <span className="ts-opp" onClick={g.gid ? undefined : () => onTeam?.(o.id)}><Logo t={o} size={14} />{o.name} <span className="muted">{o.idx}</span></span>
        : <span className="ts-opp muted">{g.oppName}</span>}
      <span className="ts-res">
        {g.done ? `${g.win ? "W" : "L"} ${g.pf}-${g.pa}` : g.winProb != null ? `${dateFmt(g.date)} · ${pct(g.winProb)}` : dateFmt(g.date)}
      </span>
    </div>
  );
}

/** The next game, big, plus the few after it. */
function NextUp({ g, after, u, onTeam }: { g: LogGame; after: LogGame[]; u: Universe; onTeam?: (id: string) => void }) {
  const o = g.opp ? u.byId.get(g.opp) : undefined;
  const where = g.loc === "H" ? "Home" : g.loc === "A" ? "Away" : "Neutral site";
  return (
    <div className="nextup">
      <div className="nu-main">
        <div className="nu-label">Next up</div>
        <div className="nu-game" onClick={() => (g.gid ? openGame("cfb", g.gid) : o && onTeam?.(o.id))}>
          <span className="nu-date">{new Date(g.date).toLocaleDateString("en-US", { weekday: "short", month: "short", day: "numeric" })}</span>
          <span className="nu-vs">{g.loc === "A" ? "at" : "vs"}</span>
          <Logo t={o} size={40} />
          <span className="nu-opp">
            <b>{o?.name ?? g.oppName}</b>
            <span className="muted small">{o ? <>Summit Index {o.idx} · {rec(o.w, o.l)} · </> : null}{where}{g.note ? ` · ${g.note}` : ""}</span>
          </span>
          <span className={`nu-quad q${g.quad}`}>Q{g.quad}</span>
          {g.winProb != null && <span className="nu-prob"><b>{pct(g.winProb)}</b><span className="muted small">to win</span></span>}
        </div>
      </div>
      {after.length > 0 && (
        <div className="nu-after">
          <div className="nu-label">After that</div>
          {after.map((x, i) => {
            const oo = x.opp ? u.byId.get(x.opp) : undefined;
            return (
              <div key={i} className="nu-row" onClick={() => (x.gid ? openGame("cfb", x.gid) : oo && onTeam?.(oo.id))}>
                <span className="muted">{dateFmt(x.date)}</span>
                <span>{x.loc === "A" ? "@" : x.loc === "N" ? "N" : "vs"}</span>
                <Logo t={oo} size={16} /><span className="nu-row-name">{oo?.name ?? x.oppName}</span>
                <span className={`nu-quad sm q${x.quad}`}>Q{x.quad}</span>
                {x.winProb != null && <b>{pct(x.winProb)}</b>}
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}

export function TeamSheet({ u, id, weeks, onCompare, onTeam, inCompare }: {
  u: Universe; id: string; weeks: number[]; onCompare?: (id: string) => void; onTeam?: (id: string) => void; inCompare?: boolean;
}) {
  const t = u.byId.get(id)!;
  const live = u.live ? (t as LiveTeam) : null;
  const rank = useRanks(u);
  const log = useMemo(() => u.log(id), [u, id]);
  const played = log.filter((g) => g.done && !g.post);
  const post = log.filter((g) => g.post && g.done);
  const future = log.filter((g) => !g.done).sort((a, b) => a.date.localeCompare(b.date));
  const byQ = [1, 2, 3, 4].map((q) => played.filter((g) => g.quad === q));
  const futQ = [1, 2, 3, 4].map((q) => future.filter((g) => g.quad === q));
  const next = future[0];
  const n = u.teams.length;
  const seed = u.actual?.seeds.get(id);
  const champ = Object.entries(u.champs).find(([, x]) => x === id)?.[0];

  return (
    <div className="tsheet">
      <div className="ts-head">
        <Logo t={t} size={64} />
        <div className="ts-title">
          <div className="ts-name">{t.name}{seed && <span className="ts-seed">#{seed} seed</span>}</div>
          <div className="ts-sub">{t.full} · {t.conf}{champ && u.champsFixed && <span className="aq"> ★ {champ} champion</span>}{t.venue && <> · {t.venue}{t.city ? `, ${t.city}` : ""}</>}</div>
          <div className="ts-recs">
            <span><b>{rec(t.w, t.l)}</b> on selection day</span>
            {live && (live.ow !== t.w || live.ol !== t.l) && <span><b>{rec(live.ow, live.ol)}</b> overall</span>}
            <span><b>{rec(t.cw, t.cl)}</b> conf</span>
            <span><b>{rec(t.rnw, t.rnl)}</b> road/neutral</span>
            <span><b>{rec(t.t25w, t.t25l)}</b> vs top 25</span>
          </div>
        </div>
        <div className="ts-cfp">
          <span className="muted small">Committee rank</span>
          <b>{t.cfp ? `#${t.cfp}` : "NR"}</b>
          <CfpPath path={t.path} weeks={weeks} />
        </div>
        {onCompare && <button className={`btn ${inCompare ? "on" : ""}`} onClick={() => onCompare(id)}>{inCompare ? "✓ In compare" : "+ Compare"}</button>}
      </div>

      <div className="ts-metrics">
        <div className="m"><span>Summit Index</span><RankChip r={t.idx} n={n} /></div>
        <div className="m"><span>Power</span><RankChip r={t.pow_rank} n={n} /><em>{sgn(t.power)}</em></div>
        <div className="m"><span>WAB</span><RankChip r={t.wab_rank} n={n} /><em>{sgn(t.wab, 2)}</em></div>
        <div className="m"><span>SOR</span><RankChip r={t.sor_rank} n={n} /></div>
        <div className="m"><span>SOS</span><RankChip r={t.sos_rank} n={n} /></div>
        <div className="m"><span>Non-con SOS</span><RankChip r={t.ncsos_rank} n={n} /></div>
        <div className="m"><span>Q1</span><b>{rec(t.q1w, t.q1l)}</b><em>top 10 {rec(t.t10w, t.t10l)}</em></div>
        <div className="m"><span>Q2</span><b>{rec(t.q2w, t.q2l)}</b></div>
        <div className="m"><span>Q3</span><b>{rec(t.q3w, t.q3l)}</b></div>
        <div className="m"><span>Q4</span><b>{rec(t.q4w, t.q4l)}</b><em>{t.fcsw + t.fcsl ? `FCS ${rec(t.fcsw, t.fcsl)}` : ""}</em></div>
      </div>

      {live && live.proj.field > 0 && live.proj.field < 1 && (
        <div className="ts-proj">
          <div><span className="muted">Playoff odds</span> <b>{pct(live.proj.field)}</b></div>
          <div><span className="muted">Bye</span> <b>{pct(live.proj.bye)}</b></div>
          <div><span className="muted">Projected</span> <b>{rec(live.proj.w, live.proj.l)}</b></div>
          <div className="ts-dist"><span className="muted">Seed odds</span><SeedOdds seeds={live.proj.seeds} field={live.proj.field} /></div>
        </div>
      )}

      <div className="ts-adv">
        <table className="adv-table">
          <thead><tr><th /><th>Adj. points</th><th>Yds/play</th><th>Adj. yds/play</th><th>Yds/pass</th><th>Yds/rush</th><th>3rd down</th></tr></thead>
          <tbody>
            <tr>
              <td className="left">Offense</td>
              <td>{f1(t.adjo)} <RankChip r={rank("adjo", id)} n={n} /></td>
              <td>{f1(t.ypp, 2)} <RankChip r={rank("ypp", id)} n={n} /></td>
              <td>{f1(t.adj_ypp, 2)} <RankChip r={rank("adj_ypp", id)} n={n} /></td>
              <td>{f1(t.ypa, 2)} <RankChip r={rank("ypa", id)} n={n} /></td>
              <td>{f1(t.ypr, 2)} <RankChip r={rank("ypr", id)} n={n} /></td>
              <td>{pct(t.third, 1)} <RankChip r={rank("third", id)} n={n} /></td>
            </tr>
            <tr>
              <td className="left">Defense</td>
              <td>{f1(t.adjd)} <RankChip r={rank("adjd", id)} n={n} /></td>
              <td>{f1(t.d_ypp, 2)} <RankChip r={rank("d_ypp", id)} n={n} /></td>
              <td>{f1(t.adj_dypp, 2)} <RankChip r={rank("adj_dypp", id)} n={n} /></td>
              <td>{f1(t.d_ypa, 2)} <RankChip r={rank("d_ypa", id)} n={n} /></td>
              <td>{f1(t.d_ypr, 2)} <RankChip r={rank("d_ypr", id)} n={n} /></td>
              <td>{pct(t.d_third, 1)} <RankChip r={rank("d_third", id)} n={n} /></td>
            </tr>
          </tbody>
        </table>
        <div className="muted small">
          {t.ypp == null ? "Box-score stats are only kept for the live season. " : <>Turnover margin {sgn(t.tomargin ?? 0, 2)}/game · {f1(t.pen)} penalties/game · {f1(t.top)} min possession · {pct(t.pass_rate)} pass plays. </>}
          Adjusted numbers are per game vs an average FBS team, corrected for opponent and venue.
        </div>
      </div>

      <div className="ts-quads">
        {byQ.map((gs, i) => {
          const fut = futQ[i]!;
          const exp = fut.reduce((a, g) => a + (g.winProb ?? 0), 0);
          return (
            <div key={i} className={`quad q${i + 1}`}>
              <div className="quad-head">Quadrant {i + 1} <b>{rec(gs.filter((g) => g.win).length, gs.filter((g) => !g.win).length)}</b></div>
              {gs.map((g, j) => <GameRow key={j} g={g} u={u} onTeam={onTeam} />)}
              {fut.length > 0 && <>
                <div className="quad-sub">Still to play · {fut.length} <span className="muted">(≈{exp.toFixed(1)} wins)</span></div>
                {fut.map((g, j) => <GameRow key={`f${j}`} g={g} u={u} onTeam={onTeam} />)}
              </>}
            </div>
          );
        })}
        {(next || post.length > 0) && (
          <div className="quad other">
            {next && <NextUp g={next} after={future.slice(1, 8)} u={u} onTeam={onTeam} />}
            {post.length > 0 && <div className="quad-head nu-sep">After selection</div>}
            {post.map((g, j) => <GameRow key={j} g={g} u={u} onTeam={onTeam} />)}
          </div>
        )}
      </div>
    </div>
  );
}
