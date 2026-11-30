from __future__ import annotations

from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / "data"
RAW_DIR = DATA_DIR / "raw"
RAW_GAMES_DIR = RAW_DIR / "games"
PROCESSED_DIR = DATA_DIR / "processed"

# season label -> (first possible game date, last possible game date).
# Preseason and All-Star games inside the window are filtered out by the fetcher.
SEASONS: dict[str, tuple[date, date]] = {
    f"{y}-{str(y + 1)[2:]}": (date(y, 10, 1), date(y + 1, 7, 31)) for y in range(2017, 2027)
}
SEASONS["2019-20"] = (date(2019, 10, 1), date(2020, 10, 15))  # bubble finish
SEASONS["2020-21"] = (date(2020, 12, 1), date(2021, 7, 31))  # December start
