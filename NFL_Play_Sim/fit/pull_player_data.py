"""Download nflverse weekly player stats, injury reports and snap counts.

Used by the calibration (real weekly fantasy points to compare against) and by the
injury and usage models.

Output: data/raw/{stats_player_week,injuries,snap_counts}_<season>.parquet (git-ignored)
Usage: python fit/pull_player_data.py [--seasons 2021 2022 2023 2024 2025]
"""
from __future__ import annotations

import argparse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
BASE = "https://github.com/nflverse/nflverse-data/releases/download"
FILES = {
    "stats_player_week": "stats_player/stats_player_week_{s}.parquet",
    "injuries": "injuries/injuries_{s}.parquet",
    "snap_counts": "snap_counts/snap_counts_{s}.parquet",
}

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--seasons", type=int, nargs="+", default=[2021, 2022, 2023, 2024, 2025])
    RAW.mkdir(parents=True, exist_ok=True)
    for s in ap.parse_args().seasons:
        for name, path in FILES.items():
            out = RAW / f"{name}_{s}.parquet"
            if out.exists():
                continue
            urllib.request.urlretrieve(f"{BASE}/{path.format(s=s)}", out)
            print("downloaded", out.name, f"{out.stat().st_size / 1e6:.1f} MB")
