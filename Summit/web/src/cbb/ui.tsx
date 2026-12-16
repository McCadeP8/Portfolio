import { useState, type ReactNode } from "react";
import { createPortal } from "react-dom";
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

/** Big labeled bar chart for a probability distribution (seed lines, conference seeds, ...). */
export function DistChart({ values, labels, colors, height = 260 }: { values: number[]; labels: string[]; colors?: string[]; height?: number }) {
  const max = Math.max(...values, 0.01);
  const n = values.length;
  const W = 720, H = height, top = 24, bottom = 28, gap = 6;
  const bw = (W - gap * (n + 1)) / n;
  return (
    <svg className="distchart" viewBox={`0 0 ${W} ${H}`} role="img">
      {[0.25, 0.5, 0.75, 1].map((f) => (
        <line key={f} x1={0} x2={W} y1={top + (H - top - bottom) * (1 - f)} y2={top + (H - top - bottom) * (1 - f)} className="dc-grid" />
      ))}
      {values.map((v, i) => {
        const h = ((H - top - bottom) * v) / max;
        const x = gap + i * (bw + gap);
        return (
          <g key={i}>
            <rect x={x} y={H - bottom - h} width={bw} height={Math.max(h, v > 0 ? 1 : 0)} rx={3} fill={colors?.[i] ?? "var(--light)"} />
            {v >= 0.005 && <text x={x + bw / 2} y={H - bottom - h - 6} className="dc-val">{v >= 0.995 ? ">99" : v < 0.01 ? "<1" : Math.round(100 * v)}%</text>}
            <text x={x + bw / 2} y={H - 8} className="dc-lab">{labels[i]}</text>
          </g>
        );
      })}
    </svg>
  );
}

const lineColor = (i: number) => `hsl(${200 + i * 5}, 70%, ${60 - i}%)`;

/** Seed-line distribution (1..16, then "out") as a tiny bar chart. Click to blow it up. */
export function SeedDist({ lines, bid, team }: { lines: number[]; bid: number; team?: LogoTeam & { name: string } }) {
  const [open, setOpen] = useState(false);
  const max = Math.max(...lines, 1 - bid, 0.01);
  const avg = bid > 0 ? lines.reduce((a, p, i) => a + p * (i + 1), 0) / Math.max(lines.reduce((a, p) => a + p, 0), 1e-9) : null;
  return (
    <>
      <span className="seeddist zoomable" title="Click to enlarge"
        onClick={(e) => { e.stopPropagation(); setOpen(true); }}>
        {lines.map((p, i) => <i key={i} style={{ height: `${(100 * p) / max}%`, background: lineColor(i) }} />)}
        <i className="out" style={{ height: `${(100 * (1 - bid)) / max}%` }} />
      </span>
      {open && createPortal(
        <div className="modal-back" onClick={(e) => { e.stopPropagation(); setOpen(false); }}>
          <div className="modal zoom-modal" onClick={(e) => e.stopPropagation()}>
            <button className="modal-x" onClick={() => setOpen(false)}>×</button>
            <h3 className="zoom-title">{team && <TeamTag t={team} size={30} />} <span>Seed-line odds</span></h3>
            <p className="muted small">
              In the field {pct(bid)}{avg !== null && <> · average seed {avg.toFixed(1)}</>} · most likely: {lines.indexOf(Math.max(...lines)) + 1} seed ({pct(Math.max(...lines))})
            </p>
            <DistChart values={[...lines, 1 - bid]} labels={[...lines.map((_, i) => String(i + 1)), "Out"]}
              colors={[...lines.map((_, i) => lineColor(i)), "var(--neg)"]} />
          </div>
        </div>, document.body)}
    </>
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
