import { Fragment, useRef } from "react";

/** Opening Round pairs share one line: fall back to abbreviations when the two names won't fit. */
const PAIR_CHARS = 17;
function pairNames(ts: (Sheet & { abbr?: string })[]): [string, string, Sheet][] {
  const names = ts.map((t) => t?.name ?? "");
  const len = () => names.reduce((a, n) => a + n.length, 0);
  // shorten the longest name first, then the next, until the pair fits
  const order = names.map((n, i) => i).sort((a, b) => names[b]!.length - names[a]!.length);
  for (const i of order) {
    if (len() <= PAIR_CHARS) break;
    const ab = ts[i]?.abbr;
    if (ab && ab.length < names[i]!.length) names[i] = ab;
  }
  return ts.map((t, i) => [t.id, names[i]!, t]);
}
import { gameSides, matchup, regionGameId, type Bracket, type Picks } from "./bracket";
import { FINAL_FOUR } from "./format";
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
  /** heading printed on the bracket (for screenshots) */
  title?: string;
}

function roundOf(id: string) {
  if (id === "CH") return 6;
  if (id.startsWith("FF")) return 5;
  if (id.startsWith("OR")) return 0;
  return Number(id.split("-")[1]);
}

export function BracketView({ u, b, picks = {}, onPick, showProbs, results, note, onTeam, title }: Props) {
  const shotRef = useRef<HTMLDivElement>(null);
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
            {pairNames(side.map((id) => u.byId.get(id) as Sheet & { abbr?: string })).map(([id, label, tt], k) => (
              <Fragment key={id}>
                {k > 0 && <span className="bpair-sep">/</span>}
                <button className={`bpair-team ${picked === id ? "on" : ""}`} title={tt?.name}
                  onClick={() => (onPick ? click(id) : onTeam?.(id))} disabled={!onPick && !onTeam}>
                  <Logo t={tt} size={16} /> {label}
                </button>
              </Fragment>
            ))}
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

  const Region = ({ r }: { r: number }) => {
    const reg = b.regions[r]!;
    return (
      <section className="region">
        <div className="region-rounds">
          {[1, 2, 3, 4].map((k) => (
            <div key={k} className={`rcol r${k}`}>
              <div className="rcol-games">
                {k === 3 && (
                  <header className="region-head">
                    <span className="region-name">{reg.name}</span>
                    {reg.site && <span className="region-site">{reg.site.city.split(",")[0]}</span>}
                    {reg.site && <span className="region-site">{reg.site.days} · {reg.site.dates[0]}</span>}
                  </header>
                )}
                {Array.from({ length: 8 >> (k - 1) }, (_, i) => {
                  const pod = k === 1 && i % 2 === 1 ? reg.pods[(i - 1) / 2] : null;
                  return (
                    <div key={i} className="gwrap">
                      {pod && <div className="pod-tag">{pod.city.split(",")[0]} · {pod.days}</div>}
                      <Game gid={regionGameId(r, k, i)} />
                    </div>
                  );
                })}
              </div>
            </div>
          ))}
        </div>
      </section>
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

      <div className="fullbracket-wrap">
        <div className="fullbracket" ref={shotRef}>
          <div className="fb-title">
            <span>{title ?? "Summit Bracketology"}</span>
            {u.live && <span className="muted"> · {FINAL_FOUR.arena}, {FINAL_FOUR.city}</span>}
          </div>
          {[0, 1].map((side) => (
            <div key={side} className={`fb-side ${side ? "rtl" : "ltr"}`}>
              {b.semis[side]!.map((r) => <Region key={r} r={r} />)}
            </div>
          ))}
          <div className="fb-center">
            <div className="ff-label">Final Four{u.live && <span className="muted"> · {FINAL_FOUR.semis}</span>}</div>
            <Game gid="FF-0" label={semiLabel(0)} />
            <div className="champion">
              <div className="champ-label">Champion</div>
              {champ ? <><Logo t={champ} size={56} /><div className="champ-name">{champ.name}</div></> : <div className="muted">{onPick ? "Pick your way here" : "—"}</div>}
            </div>
            <Game gid="CH" label={`National Championship${u.live ? ` · ${FINAL_FOUR.title}` : ""}`} />
            <Game gid="FF-1" label={semiLabel(1)} />
          </div>
        </div>
      </div>
    </div>
  );
}
