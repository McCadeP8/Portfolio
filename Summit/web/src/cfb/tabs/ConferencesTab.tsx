import { useEffect, useMemo, useState } from "react";
import type { Ctx } from "../CfbApp";
import { matchup } from "../playoff";
import type { LiveTeam } from "../types";
import { DistChart } from "../../cbb/ui";
import { Logo, POWER5, RankChip, TeamTag, f1, pct, rec } from "../ui";
import { TeamModal } from "./SheetsTab";

const confFromHash = () => new URLSearchParams(window.location.hash.split("?")[1] ?? "").get("c");

export function ConferencesTab({ ctx }: { ctx: Ctx }) {
  const { live } = ctx;
  const u = ctx.universe("live")!;
  const members = useMemo(() => {
    const m = new Map<string, LiveTeam[]>();
    for (const t of live.teams) if (t.conf !== "Ind") m.set(t.conf, [...(m.get(t.conf) ?? []), t]);
    return m;
  }, [live]);
  const confs = useMemo(() => [...members.keys()].sort((a, b) => strength(b) - strength(a)), [members]); // eslint-disable-line react-hooks/exhaustive-deps
  function strength(c: string) {
    const ts = members.get(c) ?? [];
    return ts.reduce((a, t) => a + t.power, 0) / Math.max(ts.length, 1);
  }
  const bids = (c: string) => (members.get(c) ?? []).reduce((a, t) => a + (live.selected ? (u.actual?.field.includes(t.id) ? 1 : 0) : t.proj.field), 0);

  const [conf, setConf] = useState<string>(() => { const c = confFromHash(); return c && members.has(c) ? c : confs[0]!; });
  const [open, setOpen] = useState<string | null>(null);
  useEffect(() => { window.location.hash = `cfb/conferences?c=${encodeURIComponent(conf)}`; }, [conf]);
  useEffect(() => {
    const on = () => { const c = confFromHash(); if (c && members.has(c)) setConf(c); };
    window.addEventListener("hashchange", on);
    return () => window.removeEventListener("hashchange", on);
  }, [members]);

  const teams = members.get(conf) ?? [];
  const ids = new Set(teams.map((t) => t.id));
  const confGames = live.games.filter((g) => g.c && ids.has(g.h) && ids.has(g.a) && !g.post);
  const left = (id: string) => confGames.filter((g) => !g.done && (g.h === id || g.a === id));
  const expLeft = (id: string) => left(id).reduce((a, g) => {
    const me = u.byId.get(id), o = u.byId.get(g.h === id ? g.a : g.h);
    return me && o ? a + matchup(me, o, live.sd, g.n ? 0 : g.h === id ? live.hca : -live.hca).p : a;
  }, 0);
  const pctOf = (t: LiveTeam) => (t.cw + t.cl ? t.cw / (t.cw + t.cl) : 0.5);
  const standings = [...teams].sort((a, b) => pctOf(b) - pctOf(a) || b.cw - a.cw || a.pow_rank - b.pow_rank);
  const champ = live.champs[conf] ? u.byId.get(live.champs[conf]!) : undefined;
  const titleOdds = (t: LiveTeam) => t.proj.title ?? (live.champs[conf] === t.id ? 1 : 0);
  const favorites = [...teams].sort((a, b) => titleOdds(b) - titleOdds(a));
  const fav = favorites[0];
  const titleGame = live.games.find((g) => !g.post && /championship/i.test(g.note ?? "") && ids.has(g.h) && ids.has(g.a));
  const anyLeft = confGames.some((g) => !g.done);
  const titleGames = u.fmt.titleGames;

  // non-conference record against other FBS teams, all conferences
  const nonConf = useMemo(() => {
    const m = new Map<string, [number, number]>();
    const confOf = new Map(live.teams.map((t) => [t.id, t.conf]));
    for (const g of live.games) {
      if (!g.done || g.c || g.hs == null || g.as == null) continue;
      const ch = confOf.get(g.h), ca = confOf.get(g.a);
      if (!ch || !ca || ch === ca) continue;
      const hw = g.hs > g.as;
      for (const [c, w] of [[ch, hw], [ca, !hw]] as const) {
        const r = m.get(c) ?? [0, 0];
        r[w ? 0 : 1] += 1;
        m.set(c, r);
      }
    }
    return m;
  }, [live]);

  return (
    <div>
      <div className="controls">
        <h2>Conferences</h2>
        <select value={conf} onChange={(e) => setConf(e.target.value)}>
          {confs.map((c) => <option key={c} value={c}>{c}</option>)}
        </select>
      </div>
      <div className="conf-chips">
        {confs.map((c) => (
          <button key={c} className={`chip ${c === conf ? "on" : ""}`} onClick={() => setConf(c)}>
            {c} <span className="muted">{live.selected ? bids(c) : bids(c).toFixed(1)}</span>
          </button>
        ))}
      </div>
      <p className="hint">Chip numbers are {live.selected ? "playoff teams in the real field" : "expected playoff teams across the season simulations"}.
        {titleGames ? " Through 2026 each conference's top two meet in a championship game for the automatic bid."
          : " From 2027 there are no conference championship games: the regular-season champion takes the automatic bid."}</p>

      <div className="conf-head panel">
        <div>
          <div className="conf-name">{conf}</div>
          <div className="muted small">{teams.length} teams · {POWER5.includes(conf) ? "power conference" : "Group of Six"} · average power {f1(strength(conf))}
            {nonConf.get(conf) && ` · ${rec(...nonConf.get(conf)!)} against other FBS conferences`}</div>
          {titleGame && <div className="muted small">{titleGame.note}: {titleGame.done ? `${u.byId.get(titleGame.h)?.name} ${titleGame.hs}, ${u.byId.get(titleGame.a)?.name} ${titleGame.as}` : "not played yet"}</div>}
        </div>
        <div className="conf-kpis">
          <div><span className="muted">{champ ? "Champion" : "Title favorite"}</span>
            <b className="kpi-team"><Logo t={champ ?? fav} size={20} />{(champ ?? fav)?.name}{!champ && fav ? ` ${pct(titleOdds(fav))}` : ""}</b></div>
          <div><span className="muted">{live.selected ? "In the playoff" : "Expected bids"}</span><b>{live.selected ? bids(conf) : bids(conf).toFixed(1)}</b></div>
          <div><span className="muted">Top CFP team</span>
            {(() => { const t = [...teams].filter((x) => x.cfp).sort((a, b) => a.cfp! - b.cfp!)[0]; return <b className="kpi-team">{t ? <><Logo t={t} size={20} />{t.name} #{t.cfp}</> : "none ranked"}</b>; })()}</div>
        </div>
      </div>

      <div className="table-wrap mt">
        <table className="rankings conf-table">
          <thead>
            <tr>
              <th>#</th><th className="left">Team</th><th>Conf</th><th>Overall</th><th>CFP</th><th>Power</th><th>SOR</th>
              {anyLeft && <><th>Conf games left</th><th>Expected wins left</th></>}{live.sims > 0 && <th>Proj conf</th>}
              <th>Conference title</th><th>{live.selected ? "Playoff seed" : "CFP bid"}</th>
            </tr>
          </thead>
          <tbody>
            {standings.map((t, i) => (
              <tr key={t.id} className="team-row" onClick={() => setOpen(t.id)}>
                <td className="num">{i + 1}</td>
                <td className="team-cell"><TeamTag t={t} size={20} /></td>
                <td className="num"><b>{rec(t.cw, t.cl)}</b></td>
                <td className="num">{rec(t.ow, t.ol)}</td>
                <td className="num">{t.cfp ? <RankChip r={t.cfp} n={25} /> : <span className="muted">—</span>}</td>
                <td className="num">{t.power >= 0 ? "+" : ""}{f1(t.power)} <RankChip r={t.pow_rank} n={136} /></td>
                <td className="num"><RankChip r={t.sor_rank} n={136} /></td>
                {anyLeft && <><td className="num">{left(t.id).length}</td><td className="num">{f1(expLeft(t.id))}</td></>}
                {live.sims > 0 && <td className="num">{t.proj.cw != null ? `${f1(t.proj.cw)}-${f1(t.proj.cl ?? 0)}` : "—"}</td>}
                <td className="num"><b>{live.champs[conf] === t.id ? "Won" : champ ? <span className="muted">—</span> : pct(titleOdds(t))}</b></td>
                <td className="num">{live.selected ? (t.actual ? `No. ${t.actual.seed}` : <span className="muted">—</span>) : pct(t.proj.field)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      {!champ && favorites.some((t) => titleOdds(t) > 0) && (
        <div className="panel mt">
          <h3>Who wins the {conf}</h3>
          <DistChart values={favorites.slice(0, 10).map(titleOdds)} labels={favorites.slice(0, 10).map((t) => t.abbr || t.name)} height={200} />
        </div>
      )}

      <div className="panel mt">
        <h3>Conference strength</h3>
        <div className="table-wrap">
          <table className="rankings">
            <thead>
              <tr><th className="left">Conference</th><th>Teams</th><th>Avg power</th><th>Non-conf vs FBS</th><th>CFP-ranked</th>
                <th>{live.selected ? "Playoff teams" : "Expected bids"}</th><th className="left">Best team</th><th className="left">{Object.keys(live.champs).length ? "Champion" : "Title favorite"}</th></tr>
            </thead>
            <tbody>
              {confs.map((c) => {
                const ts = members.get(c)!;
                const best = [...ts].sort((a, b) => a.pow_rank - b.pow_rank)[0]!;
                const ch = live.champs[c] ? u.byId.get(live.champs[c]!) : [...ts].sort((a, b) => titleOdds(b) - titleOdds(a))[0];
                const nc = nonConf.get(c);
                return (
                  <tr key={c} className={`team-row ${c === conf ? "on" : ""}`} onClick={() => setConf(c)}>
                    <td className="left"><b>{c}</b></td>
                    <td className="num">{ts.length}</td>
                    <td className="num">{f1(strength(c))}</td>
                    <td className="num">{nc ? `${rec(...nc)} (${pct(nc[0] / Math.max(nc[0] + nc[1], 1))})` : "—"}</td>
                    <td className="num">{ts.filter((t) => t.cfp).length}</td>
                    <td className="num">{live.selected ? bids(c) : bids(c).toFixed(1)}</td>
                    <td className="left"><TeamTag t={best} size={18} /></td>
                    <td className="left"><TeamTag t={ch} size={18} /></td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </div>

      {open && <TeamModal u={u} id={open} ctx={ctx} season="live" onClose={() => setOpen(null)} onTeam={setOpen} />}
    </div>
  );
}
