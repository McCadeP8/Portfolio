"""2026 NFL regular-season schedule with dates and kickoff times -> params/schedule_2026.json.

Source: nflverse/nfldata games.csv. Kickoff times there are US Eastern.

Usage: python fit/pull_schedule.py [--season 2026]
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
URL = "https://github.com/nflverse/nfldata/raw/master/data/games.csv"

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--season", type=int, default=2026)
    season = ap.parse_args().season
    g = pd.read_csv(URL)
    g = g[(g["season"] == season) & (g["game_type"] == "REG")].sort_values(["week", "gameday", "gametime", "game_id"])
    num = lambda v: None if pd.isna(v) else int(v)
    games = [{
        "id": r.game_id, "week": int(r.week), "date": r.gameday, "weekday": r.weekday, "time_et": r.gametime,
        "away": r.away_team, "home": r.home_team, "neutral": r.location == "Neutral", "stadium": r.stadium,
        "actual": None if pd.isna(r.home_score) else {"away": num(r.away_score), "home": num(r.home_score)},
    } for r in g.itertuples()]
    out = ROOT / "params" / f"schedule_{season}.json"
    out.write_text(json.dumps({"season": season, "tz": "America/New_York", "games": games}, indent=1))
    weeks = g.groupby("week").size()
    print(f"{len(games)} games, weeks {weeks.index.min()}-{weeks.index.max()}, games/week {weeks.min()}-{weeks.max()}")
