import { useMemo } from "react";
import { gameProb, shapeFor, siteMap, sides, type GameId, type Odds, type Picks } from "./playoff";
import type { Universe } from "./types";
import { Logo, pct } from "./ui";

const dfmt = (s: string | null) => (s ? new Date(s).toLocaleDateString("en-US", { month: "short", day: "numeric" }) : "");

export function PlayoffBracket({ u, field, picks, onPick, results, showProbs, odds, onTeam }: {
  u: Universe; field: string[]; picks?: Picks; onPick?: (g: GameId, team: string) => void;
  /** real winners, to mark picks right/wrong */
  results?: Picks; showProbs?: boolean;
  odds?: Map<string, Odds>;
  onTeam?: (id: string) => void;
}) {
  const sh = shapeFor(u.fmt);
  const sites = useMemo(() => siteMap(sh, field, u.sites, u.byId), [sh, field, u]);
  const winners: Picks = picks ?? results ?? {};
  const champ = winners.F;

  const Slot = ({ g, team, seed, other, p, bye }: { g: GameId; team: string | null; seed: number | null; other: string | null; p: number | null; bye?: boolean }) => {
    const t = team ? u.byId.get(team) : undefined;
    if (!t) return <div className="bslot empty"><span className="bseed" /><span className="bname">{bye ? "" : "TBD"}</span></div>;
    const picked = winners[g];
    const state = picked ? (picked === team ? "win" : "lose") : "";
    let mark = "";
    if (picks && results && picked === team && results[g]) mark = results[g] === team ? "right" : "wrong";
    const can = !!onPick && !!other;
    return (
      <div className={`bslot ${state} ${mark} ${can ? "pickable" : ""}`} onClick={() => (can ? onPick!(g, team!) : onTeam?.(team!))}>
        <span className="bseed">{seed}</span>
        <Logo t={t} size={18} />
        <span className="bname">{t.name}{bye && <span className="bnote">first-round bye</span>}</span>
        {mark && <span className="bmark">{mark === "right" ? "✓" : "✗"}</span>}
        {showProbs && p != null && <span className="bprob">{pct(p)}</span>}
      </div>
    );
  };

  return (
    <div className={`cfp-bracket r${sh.rounds.length}`}>
      {sh.rounds.map((c) => (
        <div key={c.name} className="cfp-col">
          <div className="rcol-head">{c.name}</div>
          <div className="cfp-games">
            {c.games.map((g) => {
              const s = sides(sh, field, g, winners);
              const site = sites.get(g);
              const pa = showProbs ? gameProb(sh, g, s, u.byId, u.sd, u.hca) : null;
              const bye = sh.round[g] === 2;
              return (
                <div key={g} className={`bgame cfp-game ${g === "F" ? "title-game" : ""}`}>
                  {site && <div className="bgame-tag" title={site.place}>{site.name} · {dfmt(site.date)}</div>}
                  <Slot g={g} team={s.a} seed={s.seedA} other={s.b} p={pa} bye={bye} />
                  <Slot g={g} team={s.b} seed={s.seedB} other={s.a} p={pa == null ? null : 1 - pa} />
                </div>
              );
            })}
          </div>
        </div>
      ))}
      <div className="cfp-col champ-col">
        <div className="rcol-head">Champion</div>
        <div className="cfp-champ">
          {champ ? <><Logo t={u.byId.get(champ)} size={56} /><b>{u.byId.get(champ)?.name}</b></> : <span className="muted">🏆</span>}
          {odds && !champ && (
            <div className="title-odds">
              <div className="muted small">Title odds</div>
              {[...odds.entries()].sort((a, b) => b[1].title - a[1].title).slice(0, 5).map(([id, o]) => (
                <div key={id} className="race-team" onClick={() => onTeam?.(id)}><Logo t={u.byId.get(id)} size={16} />{u.byId.get(id)?.name} <b>{pct(o.title)}</b></div>
              ))}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
