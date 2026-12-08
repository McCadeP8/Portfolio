"""The one article store both outlets read.

``SBC_Streamlit/data_snapshots/league_articles.json`` is committed to the repo by the
league desk workflow. The SBC site merges it into its Articles feed
(``functions.get_articles``); Pearson Press downloads it and prints new pieces in the
SBC section of the next edition.

Each article::

    {"id": "2026-12-08-power-rankings-after-period-13", "date": "2026-12-08",
     "type": "power_rankings", "event_key": "power_rankings-2027-p13",
     "author": "Dee Vance", "byline": "Dee Vance, By the Numbers", "persona": "vance",
     "kicker": "Power Rankings", "headline": "...", "deck": "...", "paragraphs": ["..."],
     "teams": ["Lansing", "Vancouver"], "model": "claude-sonnet-5-5", "cost_usd": 0.04,
     "status": "published", "created_at": "2026-12-08T14:02:11"}

Set ``status`` to ``hidden`` to pull an article from both outlets.
"""

from __future__ import annotations

import json
import re
import urllib.request
from datetime import date
from pathlib import Path
from typing import Any

from pearson_press.league_desk.facts import SBC_ROOT

STORE = SBC_ROOT / "data_snapshots" / "league_articles.json"
LEDGER = SBC_ROOT / "data_snapshots" / "league_desk_costs.csv"
RAW_URL = ("https://raw.githubusercontent.com/McCadeP8/Portfolio/main/SBC_Streamlit/"
           "data_snapshots/league_articles.json")


class ArticleStore:
    def __init__(self, path: Path = STORE) -> None:
        self.path = path

    def all(self) -> list[dict[str, Any]]:
        if not self.path.exists():
            return []
        data = json.loads(self.path.read_text(encoding="utf-8"))
        return list(data.get("articles", []))

    def published(self) -> list[dict[str, Any]]:
        return [a for a in self.all() if a.get("status", "published") == "published"]

    def add(self, article: dict[str, Any]) -> None:
        articles = self.all()
        ids = {a["id"] for a in articles}
        base, n = article["id"], 2
        while article["id"] in ids:
            article["id"] = f"{base}-{n}"
            n += 1
        articles.append(article)
        articles.sort(key=lambda a: (a["date"], a.get("created_at", "")))
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps({"articles": articles}, indent=1, ensure_ascii=False) + "\n",
                             encoding="utf-8")

    def history(self) -> list[dict[str, Any]]:
        """What the planner needs: every article ever written, hidden ones included."""

        return [{"date": a["date"], "type": a.get("type", ""), "event_key": a.get("event_key", "")}
                for a in self.all()]

    def recent_headlines(self, limit: int = 8) -> list[dict[str, str]]:
        return [{"date": a["date"], "type": a.get("type", ""), "headline": a["headline"]}
                for a in self.published()[-limit:]]


def slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:60]


def fetch_articles(cache_dir: Path, *, refresh: bool = False, url: str = RAW_URL) -> list[dict[str, Any]]:
    """Published articles for Pearson Press: the copy on GitHub (current even when this
    checkout is not pulled), cached per edition, else the local store."""

    path = cache_dir / "league_articles.json"
    if refresh or not path.exists():
        try:
            request = urllib.request.Request(url, headers={"User-Agent": "PearsonPress/1.0"})
            with urllib.request.urlopen(request, timeout=30) as response:
                data = response.read()
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
        except Exception:
            if not STORE.exists():
                return []
            path = STORE
    return ArticleStore(path).published()


def unprinted(articles: list[dict[str, Any]], edition_date: date, printed_file: Path) -> list[dict[str, Any]]:
    """League desk articles this edition should print: written since the last edition and not
    already printed in an earlier one. Rebuilding an edition reprints its own articles."""

    printed: dict[str, str] = {}
    if printed_file.exists():
        printed = json.loads(printed_file.read_text(encoding="utf-8"))
    out = []
    for article in articles:
        day = date.fromisoformat(article["date"])
        if not 0 <= (edition_date - day).days <= 2:
            continue
        where = printed.get(article["id"])
        if where is None or where == edition_date.isoformat():
            out.append(article)
    return out


def mark_printed(articles: list[dict[str, Any]], edition_date: date, printed_file: Path) -> None:
    printed: dict[str, str] = {}
    if printed_file.exists():
        printed = json.loads(printed_file.read_text(encoding="utf-8"))
    for article in articles:
        printed.setdefault(article["id"], edition_date.isoformat())
    printed_file.parent.mkdir(parents=True, exist_ok=True)
    printed_file.write_text(json.dumps(printed, indent=1), encoding="utf-8")
