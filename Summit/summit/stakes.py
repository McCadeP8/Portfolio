"""Win/lose splits for upcoming games, shared by both sports' season sims."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

STAKE_DAYS = 7      # games this many days past the next game day get win/lose splits
STAKE_MIN = 15      # fewest sims on one side of a result before a split is reported
RECAP_DAYS = 10     # finished games keep their box score and pre-game stakes this long
STAKE_Z = 2.0       # a win/lose gap smaller than this many standard errors is reported as no change


def _split(x: np.ndarray, won: np.ndarray, is_seed: bool) -> dict[str, float | None]:
    """Mean of x in the sims where the team wins vs loses. Seeds count only sims where the team
    is in the field. A gap within sampling noise is reported as the pooled mean on both sides,
    so a long-shot side effect doesn't read as a real swing."""
    keep = x > 0 if is_seed else np.ones(len(x), dtype=bool)
    w, l = x[won & keep], x[~won & keep]
    out: dict[str, float | None] = {"w": float(w.mean()) if len(w) >= STAKE_MIN else None,
                                    "l": float(l.mean()) if len(l) >= STAKE_MIN else None}
    if out["w"] is not None and out["l"] is not None:
        se = x[keep].std() * np.sqrt(1 / len(w) + 1 / len(l))
        if abs(out["w"] - out["l"]) < STAKE_Z * se:
            out["w"] = out["l"] = float(x[keep].mean())
    return out


def game_stakes(f: pd.DataFrame, home_win: np.ndarray, ti: dict, conf_arr: np.ndarray,
                shares: dict[str, np.ndarray], seeds: dict[str, np.ndarray], champ: dict[str, np.ndarray]) -> dict:
    """What each upcoming game is worth: every team's odds in the sims where it wins vs where it loses.

    shares: name -> S x n 0/1 (or share) matrices (bid, first place...), reported as a mean.
    seeds: name -> S x n seed matrices (0 = not in), reported as the mean seed when in.
    champ: conference -> S vector of the winning team's index (conference tournament title)."""
    out: dict[str, dict] = {}
    if f.empty:
        return out
    days = f.day.to_numpy()
    for k in np.flatnonzero(days <= days.min() + STAKE_DAYS):
        hw = home_win[:, k]
        row = {}
        for side, team, won in (("h", f.home.iat[k], hw), ("a", f.away.iat[k], ~hw)):
            i = ti[team]
            ch = champ.get(conf_arr[i])
            split: dict[str, dict | None] = {
                res: ({} if m.sum() >= STAKE_MIN else None) for res, m in (("w", won), ("l", ~won))}
            metrics = {name: (mat[:, i], False) for name, mat in shares.items()}
            metrics |= {name: (mat[:, i], True) for name, mat in seeds.items()}
            if ch is not None:
                metrics["champ"] = ((ch == i).astype(float), False)
            for name, (x, is_seed) in metrics.items():
                for res, val in _split(x, won, is_seed).items():
                    if split[res] is not None:
                        split[res][name] = val
            row[side] = split
        out[str(f.gid.iat[k])] = row
    return out


def recent_done(ids: pd.Series, dates: pd.Series, done: pd.Series) -> list[str]:
    """Ids of games finished in the last RECAP_DAYS (dates are ISO strings)."""
    cutoff = (pd.Timestamp.now(tz="UTC") - pd.Timedelta(days=RECAP_DAYS)).isoformat()[:10]
    m = done.fillna(False).astype(bool) & (dates.astype(str) >= cutoff)
    return ids[m].astype(str).tolist()


def _round_stakes(st: dict) -> dict:
    return {gid: {side: {res: (None if v is None else {k: (None if x is None else round(x, 3)) for k, x in v.items()})
                         for res, v in split.items()} for side, split in row.items()} for gid, row in st.items()}


def carry_stakes(path: Path, fresh: dict, done_ids: list[str]) -> dict:
    """Tonight's stakes for upcoming games, plus last run's stakes for games finished since
    (a recap can then say what was on the line)."""
    out = _round_stakes(fresh)
    try:
        prev = json.loads(path.read_text(encoding="utf-8")).get("stakes", {})
    except (OSError, ValueError):
        prev = {}
    for gid in done_ids:
        if gid in prev and gid not in out:
            out[gid] = prev[gid]
    return out


def team_colors(games: pd.DataFrame) -> dict[str, tuple[str | None, str | None]]:
    """Each team's ESPN primary and alternate color (hex, no #), from its latest game that has one."""
    out: dict[str, tuple[str | None, str | None]] = {}
    for side in ("home", "away"):
        if f"{side}_color" not in games:
            continue
        g = games.dropna(subset=[f"{side}_color"])
        for tid, c, a in zip(g[f"{side}_id"], g[f"{side}_color"], g[f"{side}_alt_color"]):
            out[str(tid)] = (c, a)
    return out


def lines_of(s: object) -> list[int] | None:
    """'10,0,7,3' -> [10, 0, 7, 3]."""
    if not isinstance(s, str) or not s:
        return None
    try:
        return [int(float(x)) for x in s.split(",")]
    except ValueError:
        return None
