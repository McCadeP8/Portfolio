import { Fragment } from "react";
import { gameSides, matchup, regionGameId, type Bracket, type Picks } from "./bracket";
import { FINAL_FOUR, ROUND_NAMES } from "./format";
import type { Sheet, Universe } from "./types";
import { Logo, pct } from "./ui";

interface Props {
  u: Universe;
  b: Bracket;
  picks?: Picks;
  onPick?: (gameId: string, team: string) => void;
  showProbs?: boolean;
  /** team -> real tournament wins, to mark picks right/wrong */
  results?: Map<string, number>;
  /** extra line under a team (e.g. bid odds) */
  note?: (id: string) => string | null;
  onTeam?: (id: string) => void;
}

function roundOf(id: string) {
  if (id === "CH") return 6;
  if (id.startsWith("FF")) return 5;
  if (id.startsWith("OR")) return 0;
  return Number(id.split("-")[1]);
}

export function BracketView({ u, b, picks = {}, onPick, showProbs, results, note, onTeam }: Props) {
  const seedOf = new Map<string, number>();
  b.regions.forEach((r) => r.byLine.forEach((s) => s?.teams.forEach((t) => seedOf.set(t, s.line))));

  const Line = ({ side, other, gid }: { side: string[]; other: string[]; gid: string }) => {
    const first = side[0]!;
    if (!side.length) return <div className="bslot empty"><span className="bseed" /> <span className="muted">—</span></div>;
    const pair = side.length > 1;
    const picked = picks[gid];
    const t = u.byId.get(first);
    const o = other.length === 1 ? u.byId.get(other[0]!) : undefined;
    const p = !pair && t && o && showProbs ? matchup(t, o, u.sd).p : null;
    const isWin = !pair && picked === first;
    const isLose = !!picked && !side.includes(picked);
    const r = roundOf(gid);
    let mark = "";
    if (results && isWin && r >= 1) mark = (results.get(first) ?? -1) >= r ? "right" : "wrong";
    const click = (id: string) => onPick?.(gid, id);
    if (pair) {
      return (
        <div className={`bslot pair ${isLose ? "lose" : ""}`}>
          <span className="bseed">{seedOf.get(first)}</span>
          <span className="bpair">
            {side.map((id) => {
              const tt = u.byId.get(id) as Sheet;
              return (
                <button key={id} className={`bpair-team ${picked === id ? "on" : ""}`} onClick={() => (onPick ? click(id) : onTeam?.(id))} disabled={!onPick && !onTeam}>
                  <Logo t={tt} size={16} /> {tt?.name}
                </button>
              );
            })}
          </span>
        </div>
      );
    }
    return (
      <div className={`bslot ${isWin ? "win" : ""} ${isLose ? "lose" : ""} ${mark} ${onPick ? "pickable" : ""}`}
        onClick={() => (onPick ? click(first) : onTeam?.(first))}>
        <span className="bseed">{seedOf.get(first)}</span>
        <Logo t={t} size={20} />
        <span className="bname">
          {t?.name}
          {note && note(first) && <span className="bnote">{note(first)}</span>}
        </span>
        {p !== null && <span className="bprob">{pct(p)}</span>}
        {mark === "right" && <span className="bmark">✓</span>}
        {mark === "wrong" && <span className="bmark">✗</span>}
      </div>
    );
  };

  const Game = ({ gid, label }: { gid: string; label?: string }) => {
    const [a, c] = gameSides(b, gid, picks);
    return (
      <div className="bgame">
        {label && <div className="bgame-tag">{label}</div>}
        <Line side={a} other={c} gid={gid} />
        <Line side={c} other={a} gid={gid} />
      </div>
    );
  };

  const semiLabel = (i: number) => b.semis[i]!.map((r) => b.regions[r]!.name).join(" vs ");
  const champ = picks["CH"] ? u.byId.get(picks["CH"]) : undefined;

  return (
    <div className="bview">
      {b.opening.length > 0 && (
        <section className="opening">
          <h3>Opening Round <span className="muted">· {b.opening.length} games{u.live ? " · winners join the 64-team bracket" : " (First Four)"}</span></h3>
          <div className="opening-grid">
            {b.opening.map((g) => (
              <Game key={g.key} gid={g.key}
                label={`${b.regions[g.region]!.name} ${g.slot.line} · ${g.slot.kind === "auto" ? "AQ" : "At-large"}${g.site ? ` · ${g.site.city.split(",")[0]} ${g.date}` : ""}`} />
            ))}
          </div>
        </section>
      )}

      <div className="regions">
        {b.regions.map((reg, r) => (
          <section key={reg.name} className="region">
            <header className="region-head">
              <span className="region-name">{reg.name}</span>
              {reg.site && <span className="region-site">{reg.site.city} · {reg.site.arena} · {reg.site.dates.join(" & ")}</span>}
            </header>
            <div className="region-rounds">
              {[1, 2, 3, 4].map((k) => (
                <div key={k} className={`rcol r${k}`}>
                  <div className="rcol-head">{ROUND_NAMES[k - 1]}</div>
                  <div className="rcol-games">
                    {Array.from({ length: 8 >> (k - 1) }, (_, i) => {
                      const pod = k === 1 && i % 2 === 0 ? reg.pods[i / 2] : null;
                      return (
                        <Fragment key={i}>
                          {pod && <div className="pod-tag">{pod.city.split(",")[0]} · {pod.days} {pod.dates[0]}</div>}
                          <Game gid={regionGameId(r, k, i)} />
                        </Fragment>
                      );
                    })}
                  </div>
                </div>
              ))}
            </div>
          </section>
        ))}
      </div>

      <section className="finalfour">
        <h3>Final Four{u.live && <span className="muted"> · {FINAL_FOUR.arena}, {FINAL_FOUR.city} · {FINAL_FOUR.semis} & {FINAL_FOUR.title}</span>}</h3>
        <div className="ff-grid">
          <Game gid="FF-0" label={semiLabel(0)} />
          <div className="ff-center">
            <Game gid="CH" label="National Championship" />
            <div className="champion">
              <div className="champ-label">Champion</div>
              {champ ? <><Logo t={champ} size={56} /><div className="champ-name">{champ.name}</div></> : <div className="muted">{onPick ? "Pick your way here" : "—"}</div>}
            </div>
          </div>
          <Game gid="FF-1" label={semiLabel(1)} />
        </div>
      </section>
    </div>
  );
}
