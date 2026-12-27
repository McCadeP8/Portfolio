"""Who actually played in each 2025 game: the starting QB and every skill player who touched the ball.

The calibration can replay this availability, so engine accuracy is tested apart from the injury model.
Output: data/sim/avail_<season>.json  {game_id: {team: {qb, active: [ids]}}}
Usage: python calibration/build_avail.py [--season 2025]
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--season", type=int, default=2025)
    season = ap.parse_args().season
    d = pd.read_parquet(ROOT / "data" / "raw" / f"pbp_{season}.parquet")
    d = d[(d["season_type"] == "REG") & d["play_type"].isin(["pass", "run"])]
    out: dict = {}
    for (gid, team), g in d.groupby(["game_id", "posteam"]):
        qb = g.loc[g["qb_dropback"] == 1, "passer_player_id"].value_counts()
        ids = set(g["rusher_player_id"].dropna()) | set(g["receiver_player_id"].dropna())
        out.setdefault(gid, {})[team] = {"qb": qb.index[0] if len(qb) else None, "active": sorted(ids)}
    p = ROOT / "data" / "sim" / f"avail_{season}.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(out))
    print(len(out), "games ->", p)
