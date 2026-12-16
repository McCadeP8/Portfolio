"""Nightly data pull.

    python -m summit.pipeline                 # football (CFP committee) + men's basketball (bracketology)
    python -m summit.pipeline --sport cbb     # just basketball
    python -m summit.pipeline --season 2026   # a specific CFB season
"""

from __future__ import annotations

import argparse
import datetime as dt
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"

def current_cfb_season(today: dt.date | None = None) -> int:
    today = today or dt.date.today()
    return today.year if today.month >= 7 else today.year - 1  # bowls/CFP in Jan count as last season

def run_cfb(season: int) -> None:
    """Pull the season from ESPN and build the playoff-committee site data (summit.cfb.build)."""
    from summit.cfb import build as cfb_build
    cfb_build.run(season)

def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--season", type=int, default=None, help="CFB season")
    ap.add_argument("--sport", choices=["all", "cfb", "cbb"], default="all")
    args = ap.parse_args()
    failed = False
    if args.sport in ("all", "cfb"):
        try:
            run_cfb(args.season or current_cfb_season())
        except Exception as e:  # one sport failing shouldn't stop the other
            print(f"CFB update failed: {e!r}")
            failed = True
    if args.sport in ("all", "cbb"):
        try:
            from summit.cbb import build as cbb_build
            cbb_build.run()
        except Exception as e:
            print(f"CBB update failed: {e!r}")
            failed = True
    if failed:
        raise SystemExit(1)

if __name__ == "__main__":
    main()
