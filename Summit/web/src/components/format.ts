import type { Record3 } from "../engine/rating";

export const fmtRating = (x: number) => (x >= 0 ? "+" : "−") + Math.abs(x).toFixed(1);
export const fmtRec = (r: Record3) => `${r.w}-${r.l}`;
