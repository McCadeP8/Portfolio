import { useMemo, useState } from "react";
import type { Ctx } from "../CbbApp";
import { liveUniverse } from "../data";
import { makeBracket } from "../grade";
import { seedLines } from "../bracket";
import { BracketView } from "../BracketView";
import type { LiveTeam, Universe } from "../types";
import { Logo, RankChip, SeedDist, TeamTag, Toggle, pct, rec, sgn } from "../ui";
import { TeamModal } from "./SheetsTab";

type Mode = "projected" | "today";

export function bubble(u: Universe, order: string[], autos: Record<string, string>) {
  const champs = new Set(Object.values(autos));
  const inField = new Set(order);
  const al = order.filter((t) => !champs.has(t));
  const playAl = u.format.play_al;
  const lastIn = al.slice(-4).reverse();
  const lastByes = al.slice(0, al.length - playAl).slice(-4).reverse();
  const out = [...u.teams].filter((t) => !inField.has(t.id)).sort((a, b) => b.sel - a.sel).map((t) => t.id);
  return { lastByes, lastIn, firstOut: out.slice(0, 4), nextOut: out.slice(4, 8) };
}

export function BracketologyTab({ ctx }: { ctx: Ctx }) {
  const [mode, setMode] = useState<Mode>("projected");
  const [open, setOpen] = useState<string | null>(null);
  const uProj = ctx.universe("live")!;
  const uToday = useMemo(() => liveUniverse(ctx.live, "today"), [ctx.live]);
  const u = mode === "projected" ? uProj : uToday;
  const order = u.modelOrder;
  const autos = u.autos;
  const champs = useMemo(() => new Set(Object.values(autos)), [autos]);
  const b = useMemo(() => makeBracket(u, order, autos), [u, order, autos]);
  const slots = useMemo(() => seedLines(order, champs, u.format.play_auto, u.format.play_al), [order, champs, u]);
  const seedOf = new Map<string, number>();
  slots.forEach((s) => s.teams.forEach((t) => seedOf.set(t, s.line)));
  const bub = useMemo(() => bubble(u, order, autos), [u, order, autos]);
  const T = (id: string) => u.byId.get(id) as LiveTeam;

  const confBids = useMemo(() => {
    const m = new Map<string, number>();
    order.forEach((t) => m.set(T(t).conf, (m.get(T(t).conf) ?? 0) + 1));
    return [...m.entries()].filter(([, n]) => n > 1).sort((a, b) => b[1] - a[1]);
  }, [order]); // eslint-disable-line react-hooks/exhaustive-deps

  const BubbleList = ({ title, ids, cls }: { title: string; ids: string[]; cls: string }) => (
    <div className={`bubble-col ${cls}`}>
      <h4>{title}</h4>
      {ids.map((id) => {
        const t = T(id);
        return (
          <button key={id} className="bubble-team" onClick={() => setOpen(id)}>
            <Logo t={t} size={22} />
            <span className="bt-name">{t.name}<span className="muted"> {t.conf}</span></span>
            <span className="bt-stat">NET {t.net} · {rec(t.w, t.l)}</span>
            <span className="bt-odds">{pct(t.proj.bid)}</span>
          </button>
        );
      })}
    </div>
  );

  return (
    <div>
      <div className="controls">
        <h2>{mode === "projected" ? "Projected Selection Sunday bracket" : "If the season ended today"}</h2>
        <Toggle value={mode} onChange={setMode} options={[["projected", "Projected (Mar 14)"], ["today", "As of today"]]} />
      </div>
      <p className="hint">
        {mode === "projected"
          ? <>The rest of the season and all 32 conference tournaments played {ctx.live.sims.toLocaleString()} times. Each simulated Selection Sunday, the committee model picks and seeds a 76-team field, with a little noise for how the real committee might differ, so the bid odds add up to 7,600%. This bracket uses the average résumé across those simulations; the projected conference champions get the auto bids.</>
          : <>Today's résumés, with each conference's current leader taking the auto bid. Early in the season this is a snapshot, not a forecast.</>}
        {" "}Click any team to open its team sheet.
      </p>

      <div className="bubble-grid">
        <BubbleList title="Last four byes" ids={bub.lastByes} cls="safe" />
        <BubbleList title="Last four in" ids={bub.lastIn} cls="in" />
        <BubbleList title="First four out" ids={bub.firstOut} cls="out" />
        <BubbleList title="Next four out" ids={bub.nextOut} cls="far" />
      </div>

      <BracketView u={u} b={b} onTeam={setOpen} />

      {b.issues.length > 0 && <p className="hint mt">Bracketing notes: {b.issues.join(" ")}</p>}

      <div className="two-col mt">
        <div className="panel">
          <h3>Seed list (S-curve)</h3>
          <div className="table-wrap">
            <table className="rankings seedlist">
              <thead>
                <tr><th>#</th><th>Seed</th><th className="left">Team</th><th>Record</th><th>NET</th><th>WAB</th><th>Q1</th><th>Bid</th><th>Avg seed</th><th>Seed odds</th></tr>
              </thead>
              <tbody>
                {order.map((id, i) => {
                  const t = T(id);
                  const s = seedOf.get(id)!;
                  const prevSeed = i > 0 ? seedOf.get(order[i - 1]!) : s;
                  const pi = slots.find((x) => x.teams.includes(id))?.playin;
                  return (
                    <tr key={id} className={`team-row ${s !== prevSeed ? "line-break" : ""}`} onClick={() => setOpen(id)}>
                      <td className="num">{i + 1}</td>
                      <td className="num seed-cell">{s}{pi ? <sup title="Opening Round">OR</sup> : null}</td>
                      <td className="team-cell"><TeamTag t={t} sub={<>{t.conf}{champs.has(id) && <span className="aq" title="Projected auto bid"> ★ AQ</span>}</>} /></td>
                      <td className="num">{mode === "projected" ? rec(t.proj.w, t.proj.l) : rec(t.w, t.l)}</td>
                      <td className="num"><RankChip r={mode === "projected" ? t.proj.net : t.net} /></td>
                      <td className="num">{sgn(mode === "projected" ? t.proj.wab : t.wab)}</td>
                      <td className="num">{mode === "projected" ? rec(t.proj.q1w, t.proj.q1l) : rec(t.q1w, t.q1l)}</td>
                      <td className="num">{pct(t.proj.bid)}</td>
                      <td className="num">{t.proj.avgSeed?.toFixed(1) ?? "–"}</td>
                      <td><SeedDist lines={t.proj.lines} bid={t.proj.bid} team={t} /></td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </div>
        <div className="side-stack">
          <div className="panel">
            <h3>Bids by conference</h3>
            <table className="field-table">
              <tbody>
                {confBids.map(([c, n]) => (
                  <tr key={c}><td className="left">{c}</td><td><span className="bar" style={{ width: n * 14 }} /> <b>{n}</b></td></tr>
                ))}
              </tbody>
            </table>
            <p className="muted small">Plus {32 - confBids.length} one-bid conferences.</p>
          </div>
          <div className="panel">
            <h3>Auto-bid races</h3>
            <p className="muted small">Odds to win the conference tournament (from the simulations).</p>
            <div className="races">
              {Object.entries(ctx.live.projected.champOdds).sort((a, b) => a[0].localeCompare(b[0])).map(([c, odds]) => (
                <div key={c} className="race">
                  <span className="race-conf">{c}</span>
                  {Object.entries(odds).slice(0, 3).map(([id, p]) => (
                    <span key={id} className="race-team" onClick={() => setOpen(id)}><Logo t={T(id)} size={16} />{T(id)?.name} <b>{pct(p)}</b></span>
                  ))}
                </div>
              ))}
            </div>
          </div>
        </div>
      </div>
      {open && <TeamModal u={u} id={open} ctx={ctx} onClose={() => setOpen(null)} onTeam={setOpen} />}
    </div>
  );
}
