from __future__ import annotations

import gzip
import json
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import requests

from .config import ESPN_CORE, ESPN_SITE, PLAYOFFS, RAW_DIR, REGULAR


class ESPNClient:
    def __init__(self, min_interval: float = 0.08, retries: int = 5) -> None:
        self.session = requests.Session()
        self.session.headers["User-Agent"] = "Mozilla/5.0 NBA-State-Lab"
        self.min_interval = min_interval
        self.retries = retries
        self._lock = threading.Lock()
        self._last = 0.0

    def get_json(self, url: str, allow_empty: bool = False) -> dict:
        error: Exception | None = None
        for attempt in range(self.retries):
            with self._lock:
                wait = self.min_interval - (time.monotonic() - self._last)
                if wait > 0:
                    time.sleep(wait)
                self._last = time.monotonic()
            try:
                response = self.session.get(url, timeout=40)
                if response.status_code == 200 and allow_empty and not response.content:
                    return {}
                if response.status_code == 200:
                    return response.json()
                error = RuntimeError(f"HTTP {response.status_code}")
            except (requests.RequestException, ValueError) as exc:
                error = exc
            time.sleep(1.5 * (attempt + 1))
        raise RuntimeError(f"{url}: {error}")


def write_gz(path: Path, payload: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(".tmp")
    with gzip.open(temp, "wt", encoding="utf-8") as handle:
        json.dump(payload, handle, separators=(",", ":"))
    temp.replace(path)


def read_gz(path: Path) -> dict:
    with gzip.open(path, "rt", encoding="utf-8") as handle:
        return json.load(handle)


def game_path(season: int, game_id: str) -> Path:
    return RAW_DIR / str(season) / "games" / f"{game_id}.json.gz"


def parse_schedule_event(event: dict) -> dict | None:
    """Reduce a team-schedule event to a schedule row."""
    season_type = event.get("seasonType", {}).get("type")
    if season_type not in (REGULAR, PLAYOFFS):
        return None
    competition = event["competitions"][0]
    sides = {c["homeAway"]: c for c in competition["competitors"]}
    status = competition["status"]["type"]
    return {
        "game_id": str(event["id"]),
        "game_date": event["date"][:10],
        "game_time": event["date"],
        "season": int(event["season"]["year"]),
        "season_type": int(season_type),
        "final": bool(status.get("completed")),
        "state": status["name"],
        "home_id": int(sides["home"]["team"]["id"]),
        "away_id": int(sides["away"]["team"]["id"]),
        "home_abbr": sides["home"]["team"]["abbreviation"],
        "away_abbr": sides["away"]["team"]["abbreviation"],
    }


def fetch_schedule(client: ESPNClient, season: int, refresh: bool) -> list[dict]:
    """Discover a season's games. Past seasons are cached; the live one is refetched.

    Uses team schedules because the daily scoreboard returns empty bodies for some
    dates that had games (10/26/2026, for one).
    """
    path = RAW_DIR / str(season) / "schedule.json.gz"
    if path.exists() and not refresh:
        return read_gz(path)["games"]

    def fetch_team(item: tuple[int, int]) -> list[dict]:
        url = f"{ESPN_SITE}/teams/{item[0]}/schedule?season={season}&seasontype={item[1]}"
        return client.get_json(url, allow_empty=True).get("events", [])

    requests_needed = [(team, kind) for team in range(1, 31) for kind in (REGULAR, PLAYOFFS)]
    rows: dict[str, dict] = {}
    with ThreadPoolExecutor(max_workers=6) as pool:
        for events in pool.map(fetch_team, requests_needed):
            for event in events:
                row = parse_schedule_event(event)
                if row:
                    rows[row["game_id"]] = row
    games = sorted(rows.values(), key=lambda r: (r["game_time"], r["game_id"]))
    write_gz(path, {"games": games})
    return games


def trim_summary(summary: dict) -> dict:
    """Keep only what the model needs; a full ESPN summary is far larger."""
    teams = []
    for side in summary["boxscore"]["players"]:
        block = side["statistics"][0]
        labels = block.get("labels", [])
        minute_index = labels.index("MIN") if "MIN" in labels else 0
        players = []
        for row in block["athletes"]:
            stats = row.get("stats") or []
            players.append(
                {
                    # Some two-way players come through with no ESPN id.
                    "id": str(row["athlete"].get("id") or f"anon-{row['athlete'].get('shortName', '')}"),
                    "name": row["athlete"].get("displayName") or row["athlete"].get("shortName", ""),
                    "starter": bool(row.get("starter")),
                    "dnp": bool(row.get("didNotPlay")) or not stats,
                    "ejected": bool(row.get("ejected")),
                    "min": stats[minute_index] if stats else None,
                }
            )
        teams.append({"id": int(side["team"]["id"]), "abbr": side["team"]["abbreviation"], "players": players})
    probabilities = {str(w["playId"]): w.get("homeWinPercentage") for w in summary.get("winprobability") or []}
    plays = []
    for play in summary.get("plays") or []:
        plays.append(
            {
                "id": str(play.get("id")),
                "type": play.get("type", {}).get("text", ""),
                "period": play.get("period", {}).get("number"),
                "clock": play.get("clock", {}).get("displayValue", "0:00"),
                "away": play.get("awayScore"),
                "home": play.get("homeScore"),
                "who": [str(p["athlete"]["id"]) for p in play.get("participants", []) if "athlete" in p],
                "wp": probabilities.get(str(play.get("id"))),
            }
        )
    return {"teams": teams, "plays": plays}


def fetch_game(client: ESPNClient, season: int, game_id: str, refresh: bool = False) -> dict:
    path = game_path(season, game_id)
    if path.exists() and not refresh:
        return read_gz(path)
    trimmed = trim_summary(client.get_json(f"{ESPN_SITE}/summary?event={game_id}"))
    write_gz(path, trimmed)
    return trimmed


def fetch_coaches(client: ESPNClient, season: int, team_id: int) -> str:
    listing = client.get_json(f"{ESPN_CORE}/seasons/{season}/teams/{team_id}/coaches?limit=10")
    names = []
    for item in listing.get("items", []):
        coach = client.get_json(item["$ref"].replace("http://", "https://"))
        names.append(f"{coach.get('firstName', '')} {coach.get('lastName', '')}".strip())
    return " / ".join(names) or "Unknown"


def fetch_injuries(client: ESPNClient) -> list[dict]:
    """Today's report, context only. ESPN serves no historical injury report."""
    rows = []
    for team in client.get_json(f"{ESPN_SITE}/injuries").get("injuries", []):
        for injury in team.get("injuries", []):
            rows.append(
                {
                    "team_id": int(team.get("id", 0)),
                    "player": injury.get("athlete", {}).get("displayName", ""),
                    "status": injury.get("status", ""),
                    "detail": (injury.get("details") or {}).get("type", ""),
                    "updated": str(injury.get("date", ""))[:10],
                }
            )
    return rows
