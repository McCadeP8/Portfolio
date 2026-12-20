import { useMemo } from "react";
import { openGame } from "../schedule/Schedule";
import type { LiveTeam, LogGame, Sheet, Universe } from "./types";
import { Logo, RankChip, SeedDist, pct, rec, sgn } from "./ui";

/** Rank of a stat across all teams (1 = best). */
export function useRanks(u: Universe) {
  return useMemo(() => {
    const keys: [keyof Sheet, boolean][] = [["adjo", true], ["adjd", false], ["adjt", true], ["efg", true], ["tovr", false],
      ["orbr", true], ["ftr", true], ["d_efg", false], ["d_tovr", true], ["d_orbr", false], ["d_ftr", false], ["par3", true], ["d_par3", false]];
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
      onClick={g.gid ? () => openGame("cbb", g.gid!) : undefined} title={g.gid ? (g.done ? "Open the recap" : "Open the preview") : undefined}>
      <span className="ts-loc">{g.loc === "H" ? "vs" : g.loc === "A" ? "@" : "N"}</span>
      {o ? <span className="ts-opp" onClick={g.gid ? undefined : () => onTeam?.(o.id)}><Logo t={o} size={14} />{o.name} <span className="muted">{o.net}</span></span>
        : <span className="ts-opp muted">{g.oppName}</span>}
      {g.q1a && <span className="q1a" title="Quadrant 1-A">A</span>}
      <span className="ts-res">
        {g.done ? `${g.win ? "W" : "L"} ${g.pf}-${g.pa}` : g.winProb != null ? `${dateFmt(g.date)} · ${pct(g.winProb)}` : dateFmt(g.date)}
      </span>
    </div>
  );
}

/** The next game, big, plus the few after it. */
export function NextUp({ g, after, u, onTeam }: { g: LogGame; after: LogGame[]; u: Universe; onTeam?: (id: string) => void }) {
  const o = g.opp ? u.byId.get(g.opp) : undefined;
  const where = g.loc === "H" ? "Home" : g.loc === "A" ? "Away" : "Neutral";
  return (
    <div className="nextup">
      <div className="nu-main">
        <div className="nu-label">Next up</div>
        <div className="nu-game" onClick={() => (g.gid ? openGame("cbb", g.gid) : o && onTeam?.(o.id))}>
          <span className="nu-date">{new Date(g.date).toLocaleDateString("en-US", { weekday: "short", month: "short", day: "numeric" })}</span>
          <span className="nu-vs">{g.loc === "A" ? "at" : "vs"}</span>
          <Logo t={o} size={40} />
          <span className="nu-opp">
            <b>{o?.name ?? g.oppName}</b>
            <span className="muted small">{o ? <>NET {o.net} · {rec(o.w, o.l)} · </> : null}{where}{g.conf ? " · conference" : ""}{g.note ? ` · ${g.note}` : ""}</span>
          </span>
          {g.quad && <span className={`nu-quad q${g.quad}`}>Q{g.quad}{g.q1a ? "-A" : ""}</span>}
          {g.winProb != null && <span className="nu-prob"><b>{pct(g.winProb)}</b><span className="muted small">to win</span></span>}
        </div>
      </div>
      {after.length > 0 && (
        <div className="nu-after">
          <div className="nu-label">After that</div>
          {after.map((x, i) => {
            const oo = x.opp ? u.byId.get(x.opp) : undefined;
            return (
              <div key={i} className="nu-row" onClick={() => (x.gid ? openGame("cbb", x.gid) : oo && onTeam?.(oo.id))}>
                <span className="muted">{new Date(x.date).toLocaleDateString("en-US", { month: "short", day: "numeric" })}</span>
                <span>{x.loc === "A" ? "@" : x.loc === "N" ? "N" : "vs"}</span>
                <Logo t={oo} size={16} /><span className="nu-row-name">{oo?.name ?? x.oppName}</span>
                {x.quad && <span className={`nu-quad sm q${x.quad}`}>Q{x.quad}</span>}
                {x.winProb != null && <b>{pct(x.winProb)}</b>}
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}

export function TeamSheet({ u, id, onCompare, onTeam, inCompare }: {
  u: Universe; id: string; onCompare?: (id: string) => void; onTeam?: (id: string) => void; inCompare?: boolean;
}) {
  const t = u.byId.get(id)!;
  const live = (u.live ? (t as LiveTeam) : null);
  const rank = useRanks(u);
  const log = useMemo(() => u.log(id), [u, id]);
  const played = log.filter((g) => g.done);
  const future = log.filter((g) => !g.done).sort((a, b) => a.date.localeCompare(b.date));
  const byQ = [1, 2, 3, 4].map((q) => played.filter((g) => g.quad === q));
  const futQ = [1, 2, 3, 4].map((q) => future.filter((g) => g.quad === q));
  const nonD1 = played.filter((g) => g.quad === null);
  const futNonD1 = future.filter((g) => g.quad === null);
  const next = future[0];
  const n = u.teams.length;

  return (
    <div className="tsheet">
      <div className="ts-head">
        <Logo t={t} size={64} />
        <div className="ts-title">
          <div className="ts-name">{t.name}</div>
          <div className="ts-sub">{(t as LiveTeam).full ?? t.name} · {t.conf}</div>
          <div className="ts-recs">
            {live && <span><b>{rec(live.ow, live.ol)}</b> overall</span>}
            <span><b>{rec(t.w, t.l)}</b> vs D-I</span>
            <span><b>{rec(t.cw, t.cl)}</b> conf</span>
            <span><b>{rec(t.rnw, t.rnl)}</b> road/neutral</span>
          </div>
        </div>
        {onCompare && <button className={`btn ${inCompare ? "on" : ""}`} onClick={() => onCompare(id)}>{inCompare ? "✓ In compare" : "+ Compare"}</button>}
      </div>

      <div className="ts-metrics">
        <div className="m"><span>Summit NET</span><RankChip r={t.net} n={n} /></div>
        <div className="m"><span>Efficiency</span><RankChip r={t.em_rank} n={n} /><em>{sgn(t.adjem)}</em></div>
        <div className="m"><span>WAB</span><RankChip r={t.wab_rank} n={n} /><em>{sgn(t.wab, 2)}</em></div>
        <div className="m"><span>SOR</span><RankChip r={t.sor_rank} n={n} /></div>
        <div className="m"><span>SOS</span><RankChip r={t.sos_rank} n={n} /></div>
        <div className="m"><span>Non-con SOS</span><RankChip r={t.ncsos_rank} n={n} /></div>
        <div className="m"><span>Q1</span><b>{rec(t.q1w, t.q1l)}</b><em>Q1-A {rec(t.q1aw, t.q1al)}</em></div>
        <div className="m"><span>Q2</span><b>{rec(t.q2w, t.q2l)}</b></div>
        <div className="m"><span>Q3</span><b>{rec(t.q3w, t.q3l)}</b></div>
        <div className="m"><span>Q4</span><b>{rec(t.q4w, t.q4l)}</b></div>
      </div>

      {live && (
        <div className="ts-proj">
          <div><span className="muted">Bid odds</span> <b>{pct(live.proj.bid)}</b></div>
          <div><span className="muted">Auto bid</span> <b>{pct(live.proj.auto)}</b></div>
          <div><span className="muted">Avg seed</span> <b>{live.proj.avgSeed ? live.proj.avgSeed.toFixed(1) : "–"}</b></div>
          <div><span className="muted">Opening Round</span> <b>{pct(live.proj.playin)}</b></div>
          <div><span className="muted">Projected</span> <b>{rec(live.proj.w, live.proj.l)}</b> · Q1 {rec(live.proj.q1w, live.proj.q1l)}</div>
          <div className="ts-dist"><span className="muted">Seed line odds <span className="small">(click to enlarge)</span></span><SeedDist lines={live.proj.lines} bid={live.proj.bid} team={live} /></div>
        </div>
      )}

      <div className="ts-adv">
        <table className="adv-table">
          <thead><tr><th /><th>Adj. Eff</th><th>eFG%</th><th>TO%</th><th>OR%</th><th>FT Rate</th><th>3PA Rate</th></tr></thead>
          <tbody>
            <tr>
              <td className="left">Offense</td>
              <td>{t.adjo.toFixed(1)} <RankChip r={rank("adjo", id)} n={n} /></td>
              <td>{pct(t.efg, 1)} <RankChip r={rank("efg", id)} n={n} /></td>
              <td>{pct(t.tovr, 1)} <RankChip r={rank("tovr", id)} n={n} /></td>
              <td>{pct(t.orbr, 1)} <RankChip r={rank("orbr", id)} n={n} /></td>
              <td>{pct(t.ftr, 1)} <RankChip r={rank("ftr", id)} n={n} /></td>
              <td>{pct(t.par3, 1)}</td>
            </tr>
            <tr>
              <td className="left">Defense</td>
              <td>{t.adjd.toFixed(1)} <RankChip r={rank("adjd", id)} n={n} /></td>
              <td>{pct(t.d_efg, 1)} <RankChip r={rank("d_efg", id)} n={n} /></td>
              <td>{pct(t.d_tovr, 1)} <RankChip r={rank("d_tovr", id)} n={n} /></td>
              <td>{pct(t.d_orbr, 1)} <RankChip r={rank("d_orbr", id)} n={n} /></td>
              <td>{pct(t.d_ftr, 1)} <RankChip r={rank("d_ftr", id)} n={n} /></td>
              <td>{pct(t.d_par3, 1)}</td>
            </tr>
          </tbody>
        </table>
        <div className="muted small">Tempo {t.adjt.toFixed(1)} possessions/40 (rank {rank("adjt", id)}). Efficiency is points per 100 possessions, adjusted for opponent and venue.</div>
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
        {(next || nonD1.length > 0 || futNonD1.length > 0) && (
          <div className="quad other">
            {next && <NextUp g={next} after={future.slice(1, 8)} u={u} onTeam={onTeam} />}
            {(nonD1.length > 0 || futNonD1.length > 0) && <>
              <div className="quad-head nu-sep">Non-D-I <b>{rec(nonD1.filter((g) => g.win).length, nonD1.filter((g) => !g.win).length)}</b></div>
              {nonD1.map((g, j) => <GameRow key={j} g={g} u={u} />)}
              {futNonD1.map((g, j) => <GameRow key={`f${j}`} g={g} u={u} />)}
            </>}
          </div>
        )}
      </div>
    </div>
  );
}
