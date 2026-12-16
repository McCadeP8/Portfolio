import { useMemo, useState } from "react";
import type { Ctx } from "../CfbApp";
import { liveUniverse } from "../data";
import { PlayoffBracket } from "../PlayoffBracket";
import { FORMAT_12, FORMAT_24, bracketOdds, buildField, fullOrder, realWinners, shapeFor } from "../playoff";
import { withFormat } from "../grade";
import type { LiveTeam } from "../types";
import { CfpPath, Logo, RankChip, SeedOdds, TeamTag, Toggle, pct, rec, sgn } from "../ui";
import { TeamModal } from "./SheetsTab";

type Mode = "committee" | "model" | "projected";

export function PlayoffTab({ ctx }: { ctx: Ctx }) {
  const L = ctx.live;
  const modes: [Mode, string][] = [];
  if (L.selected) modes.push(["committee", "The real bracket"]);
  modes.push(["model", L.selected ? "Summit model's bracket" : "If the season ended today"]);
  if (L.sims > 0) modes.push(["projected", "Projected (selection day)"]);
  const [mode, setMode] = useState<Mode>(modes[0]![0]);
  const [open, setOpen] = useState<string | null>(null);
  const uProj = ctx.universe("live")!;
  const uToday = useMemo(() => liveUniverse(L, "today"), [L]);
  const native = uToday.fmt.teams as 12 | 24;
  const [teams, setTeams] = useState<12 | 24>(native);
  const preview = teams !== native;
  const u = withFormat(mode === "projected" ? uProj : uToday, teams === 24 ? FORMAT_24 : FORMAT_12);
  const sh = shapeFor(u.fmt);
  const T = (id: string) => u.byId.get(id) as LiveTeam;

  const order = mode === "committee"
    ? [...u.actual!.final.entries()].sort((a, b) => a[1] - b[1]).map(([t]) => t)
    : mode === "projected" ? L.projected.order : L.today.order;
  const champs = mode === "committee" || mode === "model" ? (L.selected ? L.champs : L.today.champs) : L.projected.champs;
  const champSet = new Set(Object.values(champs));
  const builtField = mode === "committee" ? u.actual!.field : mode === "projected" ? L.projected.field : L.today.field;
  const field = useMemo(() => (preview ? buildField(fullOrder(order, u.teams), champSet, "2025", u.fmt) : builtField),
    [preview, order, builtField, u]); // eslint-disable-line react-hooks/exhaustive-deps
  const results = useMemo(() => (mode === "committee" && !preview ? realWinners(sh, field, u.sites) : {}), [mode, preview, sh, field, u.sites]);
  const odds = useMemo(() => bracketOdds(sh, field, u.byId, u.sd, u.hca, results), [sh, field, u, results]);
  const modelRank = new Map(L.today.order.map((t, i) => [t, i + 1]));

  const autos = order.filter((t) => champSet.has(t)).slice(0, 5);
  const atLarge = field.filter((t) => !autos.includes(t));
  const out = order.filter((t) => !field.includes(t)).slice(0, 4);
  const byes = field.slice(0, u.fmt.byes);

  const Col = ({ title, ids, cls, stat }: { title: string; ids: string[]; cls: string; stat: (id: string) => string }) => (
    <div className={`bubble-col ${cls}`}>
      <h4>{title}</h4>
      {ids.map((id) => {
        const t = T(id);
        return (
          <button key={id} className="bubble-team" onClick={() => setOpen(id)}>
            <Logo t={t} size={22} />
            <span className="bt-name">{t.name}<span className="muted"> {t.conf}</span></span>
            <span className="bt-stat">{t.cfp ? `CFP #${t.cfp}` : "unranked"} · {rec(t.w, t.l)}</span>
            <span className="bt-odds">{stat(id)}</span>
          </button>
        );
      })}
    </div>
  );

  // where the model and the committee disagree most (top 25 either way)
  const disagree = useMemo(() => {
    if (!u.actual) return [];
    const ids = new Set([...u.actual.final.keys(), ...L.today.order.slice(0, 25)]);
    return [...ids].map((id) => ({ id, c: u.actual!.final.get(id) ?? 26, m: modelRank.get(id) ?? 41 }))
      .sort((a, b) => Math.abs(b.c - b.m) - Math.abs(a.c - a.m)).slice(0, 6);
  }, [u, L]); // eslint-disable-line react-hooks/exhaustive-deps

  const confBids = useMemo(() => {
    const m = new Map<string, number>();
    field.forEach((t) => m.set(T(t).conf, (m.get(T(t).conf) ?? 0) + 1));
    return [...m.entries()].sort((a, b) => b[1] - a[1]);
  }, [field]); // eslint-disable-line react-hooks/exhaustive-deps

  const modelHits = L.selected ? L.today.field.filter((t) => u.actual!.seeds.has(t)).length : null;

  return (
    <div>
      <div className="controls">
        <h2>{mode === "committee" ? `The ${L.season} College Football Playoff` : mode === "projected" ? "Projected playoff field" : L.selected ? "The Summit Committee's bracket" : "If the season ended today"}</h2>
        <Toggle value={mode} onChange={setMode} options={modes} />
        <Toggle value={String(teams) as "12" | "24"} onChange={(v) => setTeams(Number(v) as 12 | 24)}
          options={[["12", native === 12 ? "12 teams" : "12 teams (old rules)"], ["24", native === 24 ? "24 teams" : "24 teams (preview)"]]} />
      </div>
      {preview && <p className="hint">
        Preview: this season's résumés under the {teams}-team format ({u.fmt.champs} highest-ranked conference champions + {u.fmt.teams - u.fmt.champs} at-large, seeds 1-{u.fmt.byes} get byes).
        {teams === 24 ? " The field comes straight from the same ranking; campus first round (9 v 24, 10 v 23 ... 16 v 17), byes host nothing and meet the winners in round two. Bowl sites are not set yet." : ""}
        {mode === "projected" && " Playoff and seed odds in the table are still for the real format."}
      </p>}
      <p className="hint">
        {mode === "committee" && <>The committee's final top 25 and the {u.fmt.teams}-team bracket {preview ? "today's ranking would make" : "it produced"}. Percentages are win odds for each game and title odds from {""}
          8,000 simulations with Summit power ratings (first round at the higher seed's stadium).{modelHits != null && <> The Summit model, which never saw this ranking, had <b>{modelHits} of {native}</b> teams right.</>}</>}
        {mode === "model" && <>What the Summit Committee model would have done with the same résumés: rank everyone, take the five highest-ranked conference champions plus the {u.fmt.teams - 5} best others, and seed straight down the ranking.</>}
        {mode === "projected" && <>The rest of the season{uToday.fmt.titleGames === false ? "" : " and the conference title games"} played {L.sims.toLocaleString()} times. Each simulated selection day, the committee model ranks the teams and the CFP rules pick the field.</>}
        {" "}Click any team for its résumé.
      </p>

      <div className="bubble-grid">
        <Col title="First-round byes" ids={byes} cls="safe" stat={(id) => pct(odds.get(id)?.title)} />
        <Col title="Conference champions in" ids={autos} cls="in" stat={(id) => `#${field.indexOf(id) + 1}`} />
        <Col title="Last at-larges in" ids={atLarge.slice(-4).reverse()} cls="in" stat={(id) => `#${field.indexOf(id) + 1}`} />
        <Col title="First out" ids={out} cls="out" stat={(id) => (mode === "projected" ? pct(T(id).proj.field) : T(id).cfp ? `#${T(id).cfp}` : "NR")} />
      </div>

      <PlayoffBracket u={u} field={field} results={mode === "committee" ? results : undefined} showProbs odds={odds} onTeam={setOpen} />

      <div className="two-col mt">
        <div className="panel">
          <h3>{mode === "committee" ? "The committee's final top 25" : "Top 25"}</h3>
          <div className="table-wrap">
            <table className="rankings seedlist">
              <thead>
                <tr><th>#</th><th>Seed</th><th className="left">Team</th><th>W-L</th>{mode === "committee" ? <th title="Summit model's rank">Model</th> : <th title="Committee rank">CFP</th>}
                  <th>Weekly</th><th>Index</th><th>SOR</th><th>WAB</th><th>Top 25</th>{mode === "projected" ? <><th>Playoff</th><th>Seed odds</th></> : <th>Title</th>}</tr>
              </thead>
              <tbody>
                {order.slice(0, 25).map((id, i) => {
                  const t = T(id);
                  const s = field.indexOf(id) + 1;
                  const other = mode === "committee" ? modelRank.get(id) : t.cfp;
                  return (
                    <tr key={id} className={`team-row ${i === u.fmt.teams ? "line-break" : ""}`} onClick={() => setOpen(id)}>
                      <td className="num">{i + 1}</td>
                      <td className="num seed-cell">{s > 0 ? s : <span className="muted">–</span>}</td>
                      <td className="team-cell"><TeamTag t={t} sub={<>{t.conf}{champSet.has(id) && <span className="aq"> ★ champ</span>}</>} /></td>
                      <td className="num">{mode === "projected" ? rec(t.proj.w, t.proj.l) : rec(t.w, t.l)}</td>
                      <td className="num">{other ?? <span className="muted">–</span>}{other && other !== i + 1 && <span className="delta muted" title={other > i + 1 ? "ranks them lower" : "ranks them higher"}>{other > i + 1 ? "▼" : "▲"}</span>}</td>
                      <td><CfpPath path={t.path} weeks={L.weeks} w={70} h={20} /></td>
                      <td className="num"><RankChip r={t.idx} n={136} /></td>
                      <td className="num"><RankChip r={t.sor_rank} n={136} /></td>
                      <td className="num">{sgn(t.wab, 1)}</td>
                      <td className="num">{rec(t.t25w, t.t25l)}</td>
                      {mode === "projected"
                        ? <><td className="num">{pct(t.proj.field)}</td><td><SeedOdds seeds={t.proj.seeds} field={t.proj.field} /></td></>
                        : <td className="num">{s > 0 ? pct(odds.get(id)?.title, 1) : ""}</td>}
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </div>
        <div className="side-stack">
          {disagree.length > 0 && mode !== "projected" && (
            <div className="panel">
              <h3>Model vs committee</h3>
              <p className="muted small">Biggest gaps between the committee's ranking and the Summit model's (blind to the committee's list).</p>
              <table className="field-table">
                <thead><tr><th className="left">Team</th><th>CFP</th><th>Model</th></tr></thead>
                <tbody>
                  {disagree.map((d) => (
                    <tr key={d.id} className="team-row" onClick={() => setOpen(d.id)}>
                      <td className="team-cell"><TeamTag t={T(d.id)} size={18} /></td>
                      <td>{d.c > 25 ? "NR" : d.c}</td><td>{d.m > 40 ? "40+" : d.m}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
          <div className="panel">
            <h3>Conference champions</h3>
            <table className="field-table">
              <tbody>
                {Object.entries(champs).sort((a, b) => (order.indexOf(a[1]) + 999 * +(order.indexOf(a[1]) < 0)) - (order.indexOf(b[1]) + 999 * +(order.indexOf(b[1]) < 0))).map(([c, id]) => (
                  <tr key={c} className="team-row" onClick={() => setOpen(id)}>
                    <td className="left race-conf">{c}</td>
                    <td className="team-cell"><TeamTag t={T(id)} size={18} /></td>
                    <td>{field.includes(id) ? <span className="pos">in · #{field.indexOf(id) + 1}</span> : <span className="muted">out</span>}</td>
                  </tr>
                ))}
              </tbody>
            </table>
            <p className="muted small">Only the five highest-ranked champions get in automatically.</p>
          </div>
          <div className="panel">
            <h3>Bids by conference</h3>
            <table className="field-table">
              <tbody>
                {confBids.map(([c, n]) => <tr key={c}><td className="left">{c}</td><td><span className="bar" style={{ width: n * 18 }} /> <b>{n}</b></td></tr>)}
              </tbody>
            </table>
          </div>
          {mode === "projected" && Object.keys(L.projected.champOdds).length > 0 && (
            <div className="panel">
              <h3>{uToday.fmt.titleGames === false ? "Conference title races" : "Title-game races"}</h3>
              <div className="races">
                {Object.entries(L.projected.champOdds).map(([c, o]) => (
                  <div key={c} className="race"><span className="race-conf">{c}</span>
                    {Object.entries(o).slice(0, 3).map(([id, p]) => <span key={id} className="race-team" onClick={() => setOpen(id)}><Logo t={T(id)} size={16} />{T(id)?.name} <b>{pct(p)}</b></span>)}
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>
      </div>
      {open && <TeamModal u={u} id={open} ctx={ctx} season="live" onClose={() => setOpen(null)} onTeam={setOpen} />}
    </div>
  );
}
