"""Download nflverse play-by-play and cache a trimmed copy for model fitting.

Source: nflverse-data GitHub releases (one parquet per season).
Output: data/raw/pbp_<season>.parquet (full, git-ignored) and
        data/pbp_trim.parquet (only the columns the fits use).

Usage: python fit/pull_data.py [--seasons 2021 2022 2023 2024 2025]
"""
from __future__ import annotations

import argparse
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
URL = "https://github.com/nflverse/nflverse-data/releases/download/pbp/play_by_play_{season}.parquet"

KEEP = [
    # ids
    "game_id", "play_id", "season", "week", "season_type", "posteam", "defteam", "home_team", "away_team",
    # state
    "qtr", "down", "ydstogo", "yardline_100", "game_seconds_remaining", "half_seconds_remaining",
    "score_differential", "posteam_timeouts_remaining", "defteam_timeouts_remaining", "goal_to_go",
    "posteam_type", "spread_line", "total_line",
    # play
    "play_type", "pass", "rush", "qb_dropback", "qb_scramble", "qb_kneel", "qb_spike", "sack",
    "yards_gained", "air_yards", "yards_after_catch", "complete_pass", "incomplete_pass", "interception",
    "fumble_lost", "touchdown", "pass_touchdown", "rush_touchdown", "out_of_bounds", "penalty",
    "field_goal_result", "kick_distance", "extra_point_result", "two_point_attempt", "two_point_conv_result",
    "timeout", "timeout_team", "no_huddle", "shotgun",
    # players
    "passer_player_id", "passer_player_name", "rusher_player_id", "rusher_player_name",
    "receiver_player_id", "receiver_player_name", "kicker_player_id", "kicker_player_name",
    # outcome
    "result", "wp", "home_wp", "ep", "epa",
]


def pull(seasons: list[int], refresh: bool = False) -> pd.DataFrame:
    RAW.mkdir(parents=True, exist_ok=True)
    frames = []
    for s in seasons:
        path = RAW / f"pbp_{s}.parquet"
        if refresh or not path.exists():
            print(f"downloading {s} ...")
            pd.read_parquet(URL.format(season=s)).to_parquet(path)
        df = pd.read_parquet(path)
        frames.append(df[[c for c in KEEP if c in df.columns]])
        print(f"{s}: {len(df):,} plays")
    out = pd.concat(frames, ignore_index=True)
    out = out[out["season_type"] == "REG"]
    out.to_parquet(ROOT / "data" / "pbp_trim.parquet")
    return out


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--seasons", nargs="+", type=int, default=[2021, 2022, 2023, 2024, 2025])
    ap.add_argument("--refresh", action="store_true")
    a = ap.parse_args()
    df = pull(a.seasons, a.refresh)
    print(f"trimmed regular season: {len(df):,} plays, {df['game_id'].nunique():,} games")
