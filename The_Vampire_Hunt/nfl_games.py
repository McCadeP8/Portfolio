"""Read game status, but never fantasy scoring, from the official NFL scoreboard."""

from datetime import datetime
from html.parser import HTMLParser
import json
import re
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import requests

from fantrax_data import REGULAR_SEASON_WEEKS, http_session


NFL_TEAM_CODES = {"AZ": "ARI", "JAC": "JAX", "LA": "LAR", "WSH": "WAS"}


class NFLGamesUnavailable(RuntimeError):
    pass


def team_code(value: str) -> str:
    code = str(value or "").strip().upper()
    return NFL_TEAM_CODES.get(code, code)


class _ScoreboardParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.depth = 0
        self.card: dict | None = None
        self.card_links = 0
        self.games: list[dict] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag == "li":
            if self.card is None:
                self.card = {"teams": [], "text_parts": []}
                self.depth = 1
            else:
                self.depth += 1
            return
        if self.card is None:
            return
        attributes = dict(attrs)
        if tag == "time" and attributes.get("datetime"):
            self.card["kickoff"] = str(attributes["datetime"])
        if tag == "a" and attributes.get("data-analytics"):
            try:
                analytics = json.loads(attributes["data-analytics"] or "{}")
            except json.JSONDecodeError:
                return
            if analytics.get("linkModule") == "Game Card":
                self.card_links += 1
                self.card["state"] = str(analytics.get("gameState") or "SCHEDULED").upper()
                self.card["id"] = str(analytics.get("gameId") or "")
                self.card["url"] = "https://www.nfl.com" + str(attributes.get("href") or "")
        elif tag == "img" and str(attributes.get("alt") or "").endswith("Team Logo"):
            match = re.search(r"/clubs/logos/([A-Z]{2,3})(?:$|[/?])", str(attributes.get("src") or ""))
            if match:
                code = team_code(match.group(1))
                if code not in self.card["teams"]:
                    self.card["teams"].append(code)

    def handle_data(self, data: str) -> None:
        if self.card is not None and data.strip():
            self.card["text_parts"].append(data.strip())

    def handle_endtag(self, tag: str) -> None:
        if tag != "li" or self.card is None:
            return
        self.depth -= 1
        if self.depth == 0:
            if self.card.get("state") and len(self.card["teams"]) == 2:
                self.games.append(self.card)
            self.card = None


def fetch_week_games(season: int, week: int) -> list[dict]:
    """Return all games for a week, failing closed on incomplete markup."""
    if int(week) > REGULAR_SEASON_WEEKS:
        return fetch_playoff_games(season, week)
    response = http_session().get(
        f"https://www.nfl.com/scores/{int(season)}/week-{int(week)}",
        headers={"User-Agent": "Mozilla/5.0 (compatible; VampireHunt/1.0)"},
        timeout=20,
    )
    response.raise_for_status()
    parser = _ScoreboardParser()
    parser.feed(response.text)
    if parser.card_links < 12 or len(parser.games) != parser.card_links:
        raise NFLGamesUnavailable("The NFL week could not be verified completely.")
    teams = [team for game in parser.games for team in game["teams"]]
    if len(set(teams)) != len(teams):
        raise NFLGamesUnavailable("The NFL scoreboard returned duplicate team games.")
    _settle_stale_games(parser.games, season, week)
    return parser.games


ESPN_SCOREBOARD_URL = "https://site.api.espn.com/apis/site/v2/sports/football/nfl/scoreboard"


# Playoff week -> (ESPN postseason week, games in the round). ESPN's fourth
# postseason week is the Pro Bowl, so the Super Bowl is its fifth.
PLAYOFF_ROUNDS = {19: (1, 6), 20: (2, 4), 21: (3, 2), 22: (5, 1)}


def fetch_playoff_games(season: int, week: int) -> list[dict]:
    """Return one playoff round, failing closed until every matchup is set."""
    espn_week, game_count = PLAYOFF_ROUNDS[int(week)]
    response = http_session().get(
        ESPN_SCOREBOARD_URL,
        params={"dates": int(season), "seasontype": 3, "week": espn_week},
        headers={"User-Agent": "Mozilla/5.0 (compatible; VampireHunt/1.0)"},
        timeout=15,
    )
    response.raise_for_status()
    games = []
    for event in response.json().get("events", []):
        competition = (event.get("competitions") or [{}])[0]
        teams = [team_code(c.get("team", {}).get("abbreviation", "")) for c in competition.get("competitors", [])]
        status = competition.get("status") or {}
        status_type = status.get("type") or {}
        name = str(status_type.get("name") or "").upper()
        text_parts = []
        if status_type.get("completed"):
            state = "FINAL"
        elif status_type.get("state") == "pre":
            state = "SCHEDULED"
        elif "HALFTIME" in name:
            state = "HALFTIME"
        else:
            state = "INGAME"
            period = int(status.get("period") or 0)
            text_parts = [f"Q{period}" if 1 <= period <= 4 else "OT", str(status.get("displayClock") or "")]
        games.append({
            "id": str(event.get("id") or ""),
            "teams": teams,
            "state": state,
            "kickoff": event.get("date"),
            "text_parts": text_parts,
            "url": next((link.get("href") for link in event.get("links", []) if link.get("href")), ""),
        })
    teams = [team for game in games for team in game["teams"] if team and team != "TBD"]
    if len(games) != game_count or len(set(teams)) != 2 * game_count:
        raise NFLGamesUnavailable("The playoff matchups for this round are not set yet.")
    return games


def espn_completed_matchups(season: int, week: int) -> set[frozenset[str]]:
    """Team pairs ESPN reports as completed for a regular-season week."""
    response = http_session().get(
        ESPN_SCOREBOARD_URL,
        params={"dates": int(season), "seasontype": 2, "week": int(week)},
        headers={"User-Agent": "Mozilla/5.0 (compatible; VampireHunt/1.0)"},
        timeout=15,
    )
    response.raise_for_status()
    completed = set()
    for event in response.json().get("events", []):
        competition = (event.get("competitions") or [{}])[0]
        if not competition.get("status", {}).get("type", {}).get("completed"):
            continue
        pair = frozenset(team_code(c.get("team", {}).get("abbreviation", "")) for c in competition.get("competitors", []))
        if len(pair) == 2:
            completed.add(pair)
    return completed


def _settle_stale_games(games: list[dict], season: int, week: int) -> None:
    """NFL.com sometimes leaves a finished game stuck on INGAME (no score, no clock)
    for hours. For any game it still shows as unfinished, ask ESPN; if ESPN says the
    game is complete, mark it final. If ESPN is unreachable, keep NFL.com's state."""
    pending = [game for game in games if not str(game.get("state", "")).startswith("FINAL")
               and str(game.get("state", "")).upper() not in {"SCHEDULED", "PREGAME", "PRE"}]
    if not pending:
        return
    try:
        completed = espn_completed_matchups(season, week)
    except Exception:  # noqa: BLE001 - a second opinion is optional
        return
    for game in pending:
        if frozenset(game["teams"]) in completed:
            game["state"] = "FINAL"
            game["settled_by"] = "ESPN"


def games_are_final(games: list[dict]) -> bool:
    return bool(games) and all(str(game.get("state", "")).startswith("FINAL") for game in games)


def followers_left(roster: list[dict], games: list[dict]) -> int:
    """Count rostered followers whose NFL team still has an unresolved game."""
    pending_teams = {
        team for game in games if not str(game.get("state", "")).startswith("FINAL")
        for team in game["teams"]
    }
    return sum(not row.get("stolen") and team_code(row.get("nfl_team", "")) in pending_teams for row in roster)


def game_marker(game: dict | None) -> tuple[str, str]:
    """Return a short, human-readable status and styling key for an NFL game."""
    if not game:
        return "Bye", "bye"
    state = str(game.get("state") or "").upper()
    if state.startswith("FINAL"):
        return "Final", "final"
    if state in {"SCHEDULED", "PREGAME", "PRE"}:
        kickoff = game.get("kickoff")
        if kickoff:
            try:
                eastern = datetime.fromisoformat(str(kickoff).replace("Z", "+00:00")).astimezone(ZoneInfo("America/New_York"))
                hour = eastern.hour % 12 or 12
                time_text = f"{hour}:{eastern.minute:02d}" if eastern.minute else str(hour)
                meridiem = "AM" if eastern.hour < 12 else "PM"
                return f"{eastern:%a} {time_text} {meridiem} ET", "scheduled"
            except (ValueError, TypeError, KeyError, ZoneInfoNotFoundError):
                pass
        return "Scheduled", "scheduled"
    if "HALF" in state:
        return "Halftime", "live"
    parts = [str(part).upper() for part in game.get("text_parts", [])]
    for index, part in enumerate(parts):
        if re.fullmatch(r"Q[1-4]|OT", part):
            clock = next((piece for piece in parts[index + 1:index + 5] if re.fullmatch(r"\d{1,2}:\d{2}", piece)), None)
            return (f"{part} {clock}" if clock else part), "live"
    return "Live", "live"
