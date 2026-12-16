"""Paths and shared settings. Bonus Stats reads NBA Killfeed's cached ESPN play-by-play."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PORTFOLIO = ROOT.parent
KILLFEED_ROOT = PORTFOLIO / "NBA_Killfeed"
PROCESSED_DIR = ROOT / "data" / "processed"

if str(KILLFEED_ROOT) not in sys.path:
    sys.path.insert(0, str(KILLFEED_ROOT))

from killfeed.config import SEASONS  # noqa: E402  (re-exported)

__all__ = ["ROOT", "KILLFEED_ROOT", "PROCESSED_DIR", "SEASONS"]
