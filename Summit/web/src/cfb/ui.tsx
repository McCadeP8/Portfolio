import type { ModelFeature as CbbFeature } from "../cbb/types";
import { Contributions as CbbContributions, pct } from "../cbb/ui";
import type { ModelFeature } from "./types";

export { Logo, RankChip, TeamTag, Toggle, ordinal, pct, rec, sgn, sigmoid } from "../cbb/ui";

/** The committee's weekly ranking of one team, as a little line (top = #1). */
export function CfpPath({ path, weeks, w = 92, h = 26 }: { path: (number | null)[] | null; weeks: number[]; w?: number; h?: number }) {
  if (!path || !path.some((x) => x != null)) return <span className="muted small">unranked</span>;
  const n = path.length;
  const X = (i: number) => (n === 1 ? w / 2 : (i * (w - 8)) / (n - 1) + 4);
  const Y = (r: number | null) => (r == null ? h - 2 : 2 + ((r - 1) * (h - 6)) / 24);
  const pts = path.map((r, i) => `${X(i)},${Y(r)}`).join(" ");
  const last = path[n - 1];
  return (
    <svg width={w} height={h} className="cfp-path" aria-label="Committee rank by week">
      <title>{path.map((r, i) => `Wk ${weeks[i] ?? i + 1}: ${r ?? "NR"}`).join(" · ")}</title>
      <line x1={0} x2={w} y1={Y(12.5)} y2={Y(12.5)} className="cut" />
      <polyline points={pts} fill="none" />
      {path.map((r, i) => <circle key={i} cx={X(i)} cy={Y(r)} r={i === n - 1 ? 3 : 1.8} className={r == null ? "nr" : ""} />)}
      {last != null && <text x={w - 2} y={Math.min(h - 2, Y(last) + 3)} textAnchor="end">{last}</text>}
    </svg>
  );
}

/** Seed odds (1..field size, then out) as a tiny bar chart. */
export function SeedOdds({ seeds, field }: { seeds: number[]; field: number }) {
  const max = Math.max(...seeds, 1 - field, 0.01);
  return (
    <span className="seeddist" title={seeds.map((p, i) => `${i + 1}: ${pct(p)}`).join(" · ") + ` · out: ${pct(1 - field)}`}>
      {seeds.map((p, i) => <i key={i} style={{ height: `${(100 * p) / max}%`, background: `hsl(${i < (seeds.length >= 24 ? 8 : 4) ? 140 : 200 + i * 6}, 65%, ${58 - i}%)` }} />)}
      <i className="out" style={{ height: `${(100 * (1 - field)) / max}%` }} />
    </span>
  );
}

export function Contributions({ features, z, zOther, labels, extra }: {
  features: ModelFeature[]; z: number[]; zOther?: number[]; labels?: [string, string]; extra?: { label: string; v: number };
}) {
  const f: CbbFeature[] = features.map((x) => ({ ...x, w_sel: x.w, w_seed: x.w }));
  if (extra && extra.v) f.push({ key: "h2h", label: extra.label, desc: "head-to-head result this season", mean: 0, sd: 1, w_sel: extra.v, w_seed: extra.v });
  const za = extra && extra.v ? [...z, 1] : z;
  const zb = zOther ? (extra && extra.v ? [...zOther, 0] : zOther) : undefined;
  return <CbbContributions features={f} z={za} zOther={zb} which="w_seed" labels={labels} />;
}

export const POWER5 = ["SEC", "Big Ten", "Big 12", "ACC"];
export const f1 = (x: number | null | undefined, d = 1) => (x == null ? "–" : x.toFixed(d));
