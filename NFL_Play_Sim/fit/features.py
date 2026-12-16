"""Hand-built features shared by every fit.

Every model is a plain logistic regression on these features, so the TypeScript
engine can rebuild them with the same formulas and just multiply coefficients.
Keep each formula here and in engine/features.ts in step.

Game state fields (all from the offense's point of view):
  down, ydstogo, yardline_100 (yards to opponent goal), score_differential,
  game_seconds_remaining, half_seconds_remaining, posteam_timeouts_remaining,
  defteam_timeouts_remaining, is_home
"""
from __future__ import annotations

import numpy as np
import pandas as pd


def _base(df: pd.DataFrame) -> dict[str, pd.Series]:
    sd = df["score_differential"].clip(-28, 28) / 7.0          # score in touchdowns
    t = df["game_seconds_remaining"] / 3600.0                   # 1 at kickoff, 0 at the end
    late = (1 - t) ** 2                                         # grows through the 4th quarter
    h = df["half_seconds_remaining"]
    return {"sd": sd, "t": t, "late": late, "h": h}


def playcall_features(df: pd.DataFrame) -> pd.DataFrame:
    """Pass (1) vs run (0) on 1st-3rd down (and 4th-down go attempts)."""
    b = _base(df)
    ytg = np.log1p(df["ydstogo"].clip(1, 30))
    yl = df["yardline_100"] / 100.0
    two_min = (b["h"] <= 120).astype(float)
    return pd.DataFrame({
        "down2": (df["down"] == 2).astype(float),
        "down3": (df["down"] == 3).astype(float),
        "down4": (df["down"] == 4).astype(float),
        "log_ytg": ytg,
        "down3_log_ytg": (df["down"] >= 3) * ytg,
        "yl": yl,
        "yl2": yl ** 2,
        "goal_to_go": df["goal_to_go"].fillna(0).astype(float),
        "sd": b["sd"],
        "sd_late": b["sd"] * b["late"],          # game script: trailing late -> throw, leading late -> run
        "two_min": two_min,
        "two_min_sd": two_min * b["sd"],
        "t": b["t"],
    })


def fourth_features(df: pd.DataFrame) -> pd.DataFrame:
    """4th down: go / punt / field goal."""
    b = _base(df)
    yl = df["yardline_100"] / 100.0
    fg_dist = df["yardline_100"] + 17                         # snap 7 yds back + 10 yd end zone
    return pd.DataFrame({
        "log_ytg": np.log1p(df["ydstogo"].clip(1, 30)),
        "yl": yl,
        "yl2": yl ** 2,
        "fg_range": (fg_dist <= 58).astype(float),
        "fg_dist_over_40": (fg_dist - 40).clip(lower=0) / 10.0,
        "sd": b["sd"],
        "trail_late": (b["sd"] < 0) * b["late"] * (-b["sd"]).clip(upper=3),
        "lead_late": (b["sd"] > 0) * b["late"],
        "need_td_late": ((df["score_differential"] < -3) & (df["score_differential"] >= -8)).astype(float) * b["late"],
        "two_min": (b["h"] <= 120).astype(float),
        "t": b["t"],
    })

