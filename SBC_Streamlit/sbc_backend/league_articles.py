"""League desk articles for the site's Articles feed.

Pearson Press's league desk (``pearson-press league-desk``, run nightly by
``.github/workflows/league-desk.yml``) writes AI articles to
``data_snapshots/league_articles.json``. The feed shows them beside the articles typed
into the league's Google Sheet. Set an article's ``status`` to ``hidden`` in the JSON to
take it down.
"""

from __future__ import annotations

import json
import os
from pathlib import Path

import pandas as pd

STORE = Path(os.environ.get("SBC_LEAGUE_ARTICLES_PATH")  # a preview copy, for local testing
             or Path(__file__).resolve().parents[1] / "data_snapshots" / "league_articles.json")
COLUMNS = ["Date", "Author", "Headline", "Body", "Kicker", "Deck", "Teams"]


def load_league_articles(path: Path = STORE) -> pd.DataFrame:
    """Published league desk articles in the feed's columns (Body: one paragraph per line)."""

    if not path.exists():
        return pd.DataFrame(columns=COLUMNS)
    try:
        articles = json.loads(path.read_text(encoding="utf-8")).get("articles", [])
    except (OSError, ValueError):
        return pd.DataFrame(columns=COLUMNS)
    rows = [
        {
            "Date": str(a.get("date", "")),
            "Author": str(a.get("byline") or a.get("author") or "SBC League Desk"),
            "Headline": str(a.get("headline", "")).strip(),
            "Body": "\n".join(str(p).strip() for p in a.get("paragraphs", []) if str(p).strip()),
            "Kicker": str(a.get("kicker", "")),
            "Deck": str(a.get("deck", "")),
            "Teams": ",".join(str(t) for t in a.get("teams", [])),
        }
        for a in articles
        if a.get("status", "published") == "published" and str(a.get("headline", "")).strip()
    ]
    return pd.DataFrame(rows, columns=COLUMNS)


def merge_articles(sheet: pd.DataFrame, desk: pd.DataFrame) -> pd.DataFrame:
    """The sheet's articles plus the desk's, every column present; a headline in both shows once."""

    frames = []
    for frame in (sheet, desk):
        frame = frame.copy()
        for column in COLUMNS:
            if column not in frame.columns:
                frame[column] = ""
        frames.append(frame[COLUMNS].astype(str))
    sheet, desk = frames
    desk = desk[~desk["Headline"].str.strip().isin(set(sheet["Headline"].str.strip()))]
    merged = pd.concat([sheet, desk], ignore_index=True)
    return merged[merged["Headline"].str.strip().ne("")].reset_index(drop=True)
