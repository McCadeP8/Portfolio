"""Transactions: real-league moves from ESPN, and SBC claims, drops and trades from Fantrax.

Both are public. Each paper shows the moves dated yesterday or today, so a
morning edition covers the day since the last one.
"""

from __future__ import annotations

import json
import urllib.request
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

ESPN = "https://site.api.espn.com/apis/site/v2/sports/{sport}/{league}/transactions?limit=100"
FANTRAX = "https://www.fantrax.com/fxpa/req?leagueId={league}"
SBC_LEAGUE = "xna4w7nnmona530f"
MAX_ITEMS = 18


@dataclass(frozen=True)
class Move:
    day: date
    team: str
    text: str


def _cached(path: Path, refresh: bool, fetch) -> Any:
    if path.exists() and not refresh:
        return json.loads(path.read_text(encoding="utf-8"))
    data = fetch()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data), encoding="utf-8")
    return data


def _open(url: str, payload: dict | None = None) -> Any:
    request = urllib.request.Request(url, data=json.dumps(payload).encode() if payload else None,
                                     headers={"User-Agent": "Mozilla/5.0 (PearsonPress)",
                                              "Content-Type": "application/json"})
    with urllib.request.urlopen(request, timeout=60) as response:
        return json.load(response)


def _window(edition_date: date) -> date:
    """Moves dated yesterday or later; Monday's paper reaches back over the weekend."""

    return edition_date - timedelta(days=3 if edition_date.weekday() == 0 else 1)


def espn_moves(sport: str, league: str, edition_date: date, cache: Path, *, refresh: bool = False) -> list[Move]:
    data = _cached(cache / f"transactions_{league}.json", refresh,
                   lambda: _open(ESPN.format(sport=sport, league=league)))
    since = _window(edition_date)
    moves = []
    for item in data.get("transactions", []):
        try:
            day = datetime.fromisoformat(item["date"].replace("Z", "+00:00")).date()
        except (KeyError, ValueError):
            continue
        if since <= day <= edition_date:
            team = (item.get("team") or {}).get("abbreviation", "")
            moves.append(Move(day, team, str(item.get("description", "")).strip()))
    moves.sort(key=lambda m: (m.team, m.text))
    return moves


def _fantrax_rows(view: str, cache: Path, refresh: bool) -> list[dict[str, Any]]:
    payload = {"msgs": [{"method": "getTransactionDetailsHistory", "data": {
        "leagueId": SBC_LEAGUE, "maxResultsPerPage": "100", "executedOnly": "true",
        "includeDeleted": "false", "view": view, "pageNumber": "1"}}]}
    data = _cached(cache / f"transactions_sbc_{view.lower()}.json", refresh,
                   lambda: _open(FANTRAX.format(league=SBC_LEAGUE), payload))
    return data["responses"][0]["data"].get("table", {}).get("rows", [])


def _fantrax_day(text: str) -> date | None:
    try:
        return datetime.strptime(text, "%a %b %d, %Y, %I:%M%p").date()
    except (TypeError, ValueError):
        return None


def sbc_moves(edition_date: date, cache: Path, *, refresh: bool = False) -> tuple[list[Move], list[Move]]:
    """(claims and drops grouped by team, trades) since yesterday."""

    since = _window(edition_date)
    by_team: dict[str, dict[str, list[str]]] = {}
    for row in _fantrax_rows("CLAIM_DROP", cache, refresh):
        cells = [c.get("content") for c in row.get("cells", [])]
        day = _fantrax_day(cells[1] if len(cells) > 1 else "")
        if day is None or not since <= day <= edition_date:
            continue
        player = row.get("scorer", {}).get("shortName", "")
        kind = "Added" if row.get("transactionCode") == "CLAIM" else "Dropped"
        by_team.setdefault(cells[0], {}).setdefault(kind, []).append(player)
    claims = [Move(edition_date, team, "; ".join(f"{kind} {', '.join(names)}" for kind, names in sorted(kinds.items())))
              for team, kinds in sorted(by_team.items())]

    # Trades: rows share a txSetId; the first row of each set carries the date.
    sets: dict[str, dict[str, Any]] = {}
    for row in _fantrax_rows("TRADE", cache, refresh):
        cells = [c.get("content") for c in row.get("cells", [])]
        entry = sets.setdefault(row.get("txSetId", ""), {"day": None, "gets": {}})
        when = next((_fantrax_day(c) for c in cells if _fantrax_day(c)), None)
        entry["day"] = entry["day"] or when
        if len(cells) >= 2:
            entry["gets"].setdefault(cells[1], []).append(row.get("scorer", {}).get("shortName", ""))
    trades = []
    for entry in sets.values():
        if entry["day"] is None or not since <= entry["day"] <= edition_date:
            continue
        text = "; ".join(f"{team} gets {', '.join(names)}" for team, names in entry["gets"].items())
        trades.append(Move(entry["day"], "TRADE", text))
    return claims, trades
