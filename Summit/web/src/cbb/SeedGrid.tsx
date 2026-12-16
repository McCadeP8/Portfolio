import { Fragment } from "react";
import type { Slot } from "./bracket";
import type { Universe } from "./types";
import { Logo } from "./ui";

/** The whole field on one screen: 16 seed lines, four teams each, Opening Round pairs shown as "A / B". */
export function SeedGrid({ u, slots, autos, title }: { u: Universe; slots: Slot[]; autos: Set<string>; title?: string }) {
  const lines = Array.from({ length: 16 }, (_, i) => slots.filter((s) => s.line === i + 1));
  const name = (id: string) => (
    <span className="sg-team" key={id}>
      <Logo t={u.byId.get(id)} size={18} />
      <span>{u.byId.get(id)?.name ?? id}</span>
      {autos.has(id) && <span className="sg-aq" title="Automatic bid">★</span>}
    </span>
  );
  return (
    <div className="seedgrid">
      <div className="sg-title">{title ?? "Seed list"} <span className="muted">· ★ automatic bid · “/” Opening Round game</span></div>
      {lines.map((ss, i) => (
        <div key={i} className={`sg-row ${i % 2 ? "odd" : ""}`}>
          <span className="sg-line">{i + 1}</span>
          {ss.map((s) => (
            <span key={s.slot} className={`sg-cell ${s.playin ? "playin" : ""}`}>
              {s.teams.map((t, k) => <Fragment key={t}>{k > 0 && <span className="sg-slash">/</span>}{name(t)}</Fragment>)}
            </span>
          ))}
        </div>
      ))}
    </div>
  );
}
