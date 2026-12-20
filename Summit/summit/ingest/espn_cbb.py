"""Men's college basketball ingest from ESPN's public JSON endpoints (no key).

Produces, for one season (ESPN numbering: 2027 = the 2026-27 season):
  teams        one row per D-I team (conference, logo, home state from its home venues)
  games        one row per game with at least one D-I team (finished and scheduled)
  box          one row per team per finished game (team box score, for tempo + four factors)

Opponents outside Division I collapse to team_id "NONDI" (the NET ignores those games).
Finished dates and box scores are cached on disk forever; open dates are re-fetched every run.
"""

from __future__ import annotations

import datetime as dt
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pandas as pd

from summit.ingest.espn_cfb import get_json  # shared http + cache helper

SITE = "https://site.api.espn.com/apis/site/v2/sports/basketball/mens-college-basketball"
WEB = "https://site.web.api.espn.com/apis/v2/sports/basketball/mens-college-basketball"
D1_GROUP = 50
NON_D1 = "NONDI"


def season_dates(season: int) -> list[dt.date]:
    """Early November through Selection Sunday (mid-March) of the season's spring."""
    start, end = dt.date(season - 1, 11, 1), dt.date(season, 3, 15)
    return [start + dt.timedelta(days=i) for i in range((end - start).days + 1)]


# --------------------------------------------------------------------------- teams


def fetch_teams(season: int) -> pd.DataFrame:
    data = get_json(f"{WEB}/standings", {"group": D1_GROUP, "season": season})
    rows = []
    for conf in data.get("children", []):
        for e in conf.get("standings", {}).get("entries", []):
            t = e["team"]
            logos = t.get("logos") or []
            rows.append({
                "team_id": str(t["id"]), "team": t.get("displayName"), "short": t.get("shortDisplayName"),
                "location": t.get("location"), "mascot": t.get("name"), "abbr": t.get("abbreviation"),
                "logo": logos[0]["href"] if logos else None,
                "conf_id": str(conf["id"]), "conf": conf.get("abbreviation"), "conf_name": conf.get("name"),
            })
    return pd.DataFrame(rows).drop_duplicates("team_id")


# --------------------------------------------------------------------------- games


def _parse_event(e: dict, d1: set[str]) -> dict | None:
    c = e["competitions"][0]
    comp = {x["homeAway"]: x for x in c["competitors"]}
    if "home" not in comp or "away" not in comp:
        return None
    ids = {k: str(v["team"]["id"]) for k, v in comp.items()}
    if ids["home"] not in d1 and ids["away"] not in d1:
        return None
    st = e["status"]["type"]
    venue = c.get("venue") or {}
    addr = venue.get("address") or {}
    notes = c.get("notes") or []

    def pts(side):
        s = comp[side].get("score")
        return int(s) if st.get("completed") and s not in (None, "") else None

    return {
        "game_id": str(e["id"]), "date": e["date"],
        "home_id": ids["home"] if ids["home"] in d1 else NON_D1,
        "away_id": ids["away"] if ids["away"] in d1 else NON_D1,
        "home_name": comp["home"]["team"].get("shortDisplayName"),
        "away_name": comp["away"]["team"].get("shortDisplayName"),
        "home_pts": pts("home"), "away_pts": pts("away"),
        "completed": bool(st.get("completed")), "state": st.get("state"),
        "canceled": st.get("name") in ("STATUS_CANCELED", "STATUS_POSTPONED", "STATUS_FORFEIT"),
        "neutral": bool(c.get("neutralSite")), "conf_game": bool(c.get("conferenceCompetition")),
        "season_type": (e.get("season") or {}).get("type"),
        "venue": venue.get("fullName"), "venue_city": addr.get("city"), "venue_state": addr.get("state"),
        "note": notes[0].get("headline") if notes else None,
        "ot": max(0, int((e["status"].get("period") or 2)) - 2) if st.get("completed") else 0,
        **{f"{side}_{k}": comp[side]["team"].get(src) for side in ("home", "away")
           for k, src in (("color", "color"), ("alt_color", "alternateColor"))},
        # points by period ("43,45"), for halftime scores in recaps
        **{f"{side}_lines": ",".join(str(int(x.get("value") or 0)) for x in comp[side].get("linescores") or []) or None
           for side in ("home", "away")},
    }


def fetch_games(season: int, raw: Path, d1: set[str]) -> pd.DataFrame:
    today = dt.date.today()

    def one(day: dt.date) -> list[dict]:
        key = day.strftime("%Y%m%d")
        # Days at least 3 days old are final: cache them forever. Newer days are always re-pulled.
        cache = raw / "scoreboard" / f"{key}.json" if day < today - dt.timedelta(days=2) else None
        data = get_json(f"{SITE}/scoreboard", {"dates": key, "groups": D1_GROUP, "limit": 500}, cache=cache)
        return [r for r in (_parse_event(e, d1) for e in data.get("events", [])) if r]

    with ThreadPoolExecutor(8) as ex:
        rows = [r for day_rows in ex.map(one, season_dates(season)) for r in day_rows]
    g = pd.DataFrame(rows).drop_duplicates("game_id")
    g = g[~g.canceled].sort_values("date").reset_index(drop=True)
    return g


# --------------------------------------------------------------------------- box scores

_STAT = {
    "fieldGoalsMade-fieldGoalsAttempted": ("fgm", "fga"),
    "threePointFieldGoalsMade-threePointFieldGoalsAttempted": ("fg3m", "fg3a"),
    "freeThrowsMade-freeThrowsAttempted": ("ftm", "fta"),
}
_ONE = {"offensiveRebounds": "orb", "defensiveRebounds": "drb", "assists": "ast", "steals": "stl",
        "blocks": "blk", "totalTurnovers": "tov", "fouls": "pf"}


def fetch_box(game_ids: list[str], raw: Path, known: pd.DataFrame | None = None) -> pd.DataFrame:
    """Box rows for finished games. Games already in `known` (last run's parquet) are not re-pulled."""
    if known is not None and not known.empty:
        have = known[known.game_id.isin(game_ids)]
        new = fetch_box([g for g in game_ids if g not in set(have.game_id)], raw)
        return pd.concat([have, new], ignore_index=True) if not new.empty else have.reset_index(drop=True)

    def one(gid: str) -> list[dict]:
        try:
            data = get_json(f"{SITE}/summary", {"event": gid}, cache=raw / "summary" / f"{gid}.json")
        except Exception:
            return []
        out = []
        for t in (data.get("boxscore") or {}).get("teams", []):
            row = {"game_id": gid, "team_id": str(t["team"]["id"])}
            for s in t.get("statistics", []):
                n, v = s.get("name"), s.get("displayValue")
                try:
                    if n in _STAT:
                        a, b = v.split("-")
                        row[_STAT[n][0]], row[_STAT[n][1]] = int(a), int(b)
                    elif n in _ONE:
                        row[_ONE[n]] = int(float(v))
                except (ValueError, AttributeError):
                    pass
            if "fga" in row and "tov" in row:
                out.append(row)
        return out

    with ThreadPoolExecutor(12) as ex:
        rows = [r for rs in ex.map(one, game_ids) for r in rs]
    return pd.DataFrame(rows)


def collect_season(season: int, raw: Path, known_box: pd.DataFrame | None = None
                   ) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    teams = fetch_teams(season)
    d1 = set(teams.team_id)
    games = fetch_games(season, raw, d1)
    done = games[games.completed & (games.home_id != NON_D1) & (games.away_id != NON_D1)]
    box = fetch_box(done.game_id.tolist(), raw, known_box)

    # Home state: where a team plays most of its true home games.
    home = games[~games.neutral & games.venue_state.notna()]
    st = home.groupby("home_id").venue_state.agg(lambda s: s.mode().iat[0])
    city = home.groupby("home_id").venue_city.agg(lambda s: s.mode().iat[0])
    teams["state"] = teams.team_id.map(st)
    teams["city"] = teams.team_id.map(city)
    return teams, games, box
