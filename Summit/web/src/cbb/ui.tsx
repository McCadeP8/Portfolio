import { useState, type ReactNode } from "react";
import type { ModelFeature, Sheet } from "./types";

/** ESPN logo: dark-background variant first, then the regular one on a light tile. */
type LogoTeam = { espn?: string | null; logo?: string | null };

export function Logo({ t, size = 24 }: { t: LogoTeam | undefined; size?: number }) {
  const srcs = [
    t?.espn ? `https://a.espncdn.com/i/teamlogos/ncaa/500-dark/${t.espn}.png` : null,
    t?.espn ? `https://a.espncdn.com/i/teamlogos/ncaa/500/${t.espn}.png` : t?.logo ?? null,
  ].filter(Boolean) as string[];
  const [i, setI] = useState(0);
  if (!srcs.length || i >= srcs.length) return <span className="logo-ph" style={{ width: size, height: size }} />;
  return (
    <img src={srcs[i]} alt="" width={size} height={size} loading="lazy"
      className={i > 0 ? "light-tile" : undefined}
      style={{ width: size, height: size, objectFit: "contain", flexShrink: 0 }} onError={() => setI(i + 1)} />
  );
}

export function TeamTag({ t, size = 22, sub, blind }: { t: (LogoTeam & { name: string }) | undefined; size?: number; sub?: ReactNode; blind?: string }) {
  if (!t) return <span className="muted">TBD</span>;
  return (
    <span className="tteam">
      {blind ? <span className="blind-dot" style={{ width: size, height: size }}>{blind}</span> : <Logo t={t} size={size} />}
      <span className="tteam-text">
        <span className="tteam-name">{blind ? `Team ${blind}` : t.name}</span>
        {sub !== undefined && <span className="tteam-sub">{sub}</span>}
      </span>
    </span>
  );
}

export const rec = (w: number, l: number) => `${Math.round(w)}-${Math.round(l)}`;
export const pct = (x: number | null | undefined, d = 0) => (x == null ? "–" : `${(100 * x).toFixed(d)}%`);
export const sgn = (x: number, d = 1) => (x >= 0 ? "+" : "−") + Math.abs(x).toFixed(d);
export const ordinal = (n: number) => {
  const s = ["th", "st", "nd", "rd"], v = n % 100;
  return n + (s[(v - 20) % 10] || s[v] || s[0]!);
};

/** Rank chip tinted from green (best) to red (worst) over a 1..N scale. */
export function RankChip({ r, n = 365, title }: { r: number | null | undefined; n?: number; title?: string }) {
  if (r == null) return <span className="muted">–</span>;
  const p = Math.min(1, Math.max(0, (r - 1) / (n - 1)));
  const hue = 140 * (1 - p) ** 1.6;
  return <span className="rank-chip" title={title} style={{ background: `hsla(${hue}, 60%, 42%, 0.55)` }}>{Math.round(r)}</span>;
}

/** Seed-line distribution (1..16, then "out") as a tiny bar chart. */
export function SeedDist({ lines, bid }: { lines: number[]; bid: number }) {
  const max = Math.max(...lines, 1 - bid, 0.01);
  return (
    <span className="seeddist" title={lines.map((p, i) => `${i + 1}: ${pct(p)}`).join(" · ") + ` · out: ${pct(1 - bid)}`}>
      {lines.map((p, i) => <i key={i} style={{ height: `${(100 * p) / max}%`, background: `hsl(${200 + i * 5}, 70%, ${60 - i}%)` }} />)}
      <i className="out" style={{ height: `${(100 * (1 - bid)) / max}%` }} />
    </span>
  );
}

/** Why the model ranks a team where it does: weight × standardized feature, per feature. */
export function Contributions({ features, z, which, zOther, labels }: {
  features: ModelFeature[]; z: number[]; which: "w_sel" | "w_seed"; zOther?: number[]; labels?: [string, string];
}) {
  const rows = features.map((f, i) => ({ f, v: f[which] * ((z[i] ?? 0) - (zOther ? zOther[i] ?? 0 : 0)) }))
    .sort((a, b) => Math.abs(b.v) - Math.abs(a.v));
  const max = Math.max(...rows.map((r) => Math.abs(r.v)), 0.5);
  return (
    <div className="contrib">
      {labels && <div className="contrib-head"><span>◀ favors {labels[1]}</span><span>favors {labels[0]} ▶</span></div>}
      {rows.map(({ f, v }) => (
        <div key={f.key} className="contrib-row" title={f.desc}>
          <span className="contrib-label">{f.label}</span>
          <span className="contrib-track">
            <span className={`contrib-bar ${v >= 0 ? "pos" : "neg"}`}
              style={{ width: `${(50 * Math.abs(v)) / max}%`, [v >= 0 ? "left" : "right"]: "50%" } as React.CSSProperties} />
          </span>
          <span className={`contrib-val ${v >= 0 ? "pos" : "neg"}`}>{sgn(v, 2)}</span>
        </div>
      ))}
    </div>
  );
}

export const sigmoid = (x: number) => 1 / (1 + Math.exp(-x));

export function Toggle<T extends string>({ value, options, onChange }: { value: T; options: [T, string][]; onChange: (v: T) => void }) {
  return (
    <span className="toggle">
      {options.map(([v, l]) => <button key={v} className={v === value ? "on" : ""} onClick={() => onChange(v)}>{l}</button>)}
    </span>
  );
}
