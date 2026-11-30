from __future__ import annotations

from math import erf, sqrt

import numpy as np
import pandas as pd

from .config import REGULATION_MINUTES

REG_SECONDS = REGULATION_MINUTES * 60
# Personal-foul counts that typically send a player to the bench, by quarter.
FOUL_TROUBLE = {1: 2, 2: 3, 3: 4, 4: 5}
NOT_ON_FLOOR_TYPES = ("Technical", "Timeout", "Ejection", "Substitution", "End ", "Coach")


def period_length(period: int) -> int:
    return 720 if period <= 4 else 300


def period_start(period: int) -> int:
    return 720 * min(period - 1, 4) + 300 * max(period - 5, 0)


def clock_seconds(clock: str) -> float:
    if ":" in str(clock):
        minutes, seconds = str(clock).split(":")
        return int(minutes) * 60 + float(seconds)
    return float(clock or 0)


def elapsed(period: int, clock: str) -> int:
    remaining = min(clock_seconds(clock), period_length(period))
    return int(round(period_start(period) + period_length(period) - remaining))


def parse_minutes(value: object) -> float:
    try:
        return float(str(value).split(":")[0])
    except (TypeError, ValueError):
        return 0.0


def fallback_home_wp(margin: float, second: float) -> float:
    """Normal approximation for games with no ESPN win probability (12-pt game sigma)."""
    remaining = max(REG_SECONDS - second, 1) / REG_SECONDS
    z = margin / (12.0 * sqrt(remaining))
    return 0.5 * (1 + erf(z / sqrt(2)))


def period_first_events(plays: list[dict], roster: set[str]) -> dict[str, dict]:
    """First in-period appearance per player: 'in' (subbed on) or already on the floor."""
    seen: dict[str, dict] = {}
    for play in plays:
        kind = play["type"]
        who = play["who"]
        if kind == "Substitution" and len(who) >= 2:
            if who[0] in roster:
                seen.setdefault(who[0], {"first": "in", "count": 0})["count"] += 1
            if who[1] in roster:
                seen.setdefault(who[1], {"first": "out", "count": 0})["count"] += 1
            continue
        if any(token in kind for token in NOT_ON_FLOOR_TYPES):
            continue
        for player in who:
            if player in roster:
                seen.setdefault(player, {"first": "event", "count": 0})["count"] += 1
    return seen


def period_starters(plays: list[dict], roster: set[str], previous: set[str], minutes: dict[str, float]) -> set[str]:
    """ESPN omits between-period substitutions, so infer who opened each period."""
    seen = period_first_events(plays, roster)
    candidates = [p for p, info in seen.items() if info["first"] != "in"]
    candidates.sort(key=lambda p: (seen[p]["first"] != "out", -seen[p]["count"], -minutes.get(p, 0)))
    lineup = candidates[:5]
    # Anyone who played all period without touching the box score: prefer who was just on.
    fallback = sorted(previous, key=lambda p: -minutes.get(p, 0)) + sorted(minutes, key=lambda p: -minutes[p])
    for player in fallback:
        if len(lineup) >= 5:
            break
        if player not in lineup and seen.get(player, {}).get("first") != "in" and minutes.get(player, 0) > 0:
            lineup.append(player)
    return set(lineup)


def build_on_floor(game: dict, team: dict) -> tuple[list[str], np.ndarray]:
    """Second-by-second on-floor matrix (players x seconds) for one team."""
    roster = {p["id"] for p in team["players"] if not p["dnp"]}
    minutes = {p["id"]: parse_minutes(p["min"]) for p in team["players"] if not p["dnp"]}
    players = sorted(roster)
    index = {p: i for i, p in enumerate(players)}
    periods = sorted({p["period"] for p in game["plays"] if p["period"]})
    total = period_start(max(periods)) + period_length(max(periods)) if periods else REG_SECONDS
    total = max(total, REG_SECONDS)
    grid = np.zeros((len(players), total), dtype=bool)
    previous: set[str] = set()
    for period in periods:
        plays = [p for p in game["plays"] if p["period"] == period]
        floor = period_starters(plays, roster, previous, minutes)
        cursor = period_start(period)
        end = cursor + period_length(period)
        subs = [p for p in plays if p["type"] == "Substitution" and len(p["who"]) >= 2 and p["who"][0] in roster]
        position = 0
        while position < len(subs):
            second = min(elapsed(period, subs[position]["clock"]), end)
            group = []
            while position < len(subs) and min(elapsed(period, subs[position]["clock"]), end) == second:
                group.append(subs[position])
                position += 1
            for player in floor:
                grid[index[player], cursor:second] = True
            # Same-clock subs can be listed in any order, so apply them as a net change.
            coming, going = {s["who"][0] for s in group}, {s["who"][1] for s in group}
            floor = ((floor - (going - coming)) | (coming - going)) & roster
            cursor = max(cursor, second)
        for player in floor:
            grid[index[player], cursor:end] = True
        previous = floor
    return players, grid


def minute_leverage(game: dict) -> tuple[np.ndarray, np.ndarray]:
    """Per-minute leverage (1 at a coin flip, 0 when decided) and home margin at minute start."""
    home_wp = np.full(REGULATION_MINUTES, np.nan)
    margin = np.full(REGULATION_MINUTES, np.nan)
    buckets: dict[int, list[float]] = {}
    for play in game["plays"]:
        if not play["period"] or play["period"] > 4:
            continue
        second = elapsed(play["period"], play["clock"])
        minute = min(second // 60, REGULATION_MINUTES - 1)
        current = (play["home"] or 0) - (play["away"] or 0)
        if np.isnan(margin[minute]):
            margin[minute] = current
        wp = play["wp"] if play["wp"] is not None else fallback_home_wp(current, second)
        buckets.setdefault(minute, []).append(wp)
    for minute, values in buckets.items():
        home_wp[minute] = float(np.mean(values))
    home_wp = pd.Series(home_wp).ffill().fillna(0.5).to_numpy()
    margin = pd.Series(margin).ffill().fillna(0).to_numpy()
    return 1 - np.abs(2 * home_wp - 1), margin


def foul_trouble_minutes(game: dict, player: str) -> np.ndarray:
    """Minutes in which the player's foul count makes sitting them a forced decision."""
    fouls = np.zeros(REGULATION_MINUTES, dtype=int)
    for play in game["plays"]:
        kind = play["type"]
        if (
            "Foul" in kind
            and "Technical" not in kind
            and "Turnover" not in kind
            and play["who"][:1] == [player]
            and play["period"]
            and play["period"] <= 4
        ):
            fouls[min(elapsed(play["period"], play["clock"]) // 60 + 1, REGULATION_MINUTES - 1):] += 1
    limits = np.array([FOUL_TROUBLE[min(m // 12 + 1, 4)] for m in range(REGULATION_MINUTES)])
    return fouls >= limits


def process_game(game: dict, row: dict) -> tuple[list[dict], list[dict], list[dict]]:
    """Return (team-game rows, player-game rows, player-minute cell rows)."""
    leverage, home_margin = minute_leverage(game)
    team_rows, player_rows, cell_rows = [], [], []
    for team in game["teams"]:
        is_home = team["id"] == row["home_id"]
        players, grid = build_on_floor(game, team)
        on_count = grid[:, :REG_SECONDS].sum(axis=0) if grid.size else np.zeros(REG_SECONDS)
        margin = home_margin if is_home else -home_margin
        box = {p["id"]: p for p in team["players"]}
        team_rows.append(
            {
                "game_id": row["game_id"],
                "team_id": team["id"],
                "team": team["abbr"],
                "opp": row["away_abbr"] if is_home else row["home_abbr"],
                "home": is_home,
                "game_date": row["game_date"],
                "game_time": row["game_time"],
                "season": row["season"],
                "season_type": row["season_type"],
                "lineup_5_share": float((on_count == 5).mean()),
                "has_plays": bool(game["plays"]),
                "margin_m43": float(margin[43]),
                "leverage": ",".join(f"{v:.3f}" for v in leverage),
            }
        )
        for player in team["players"]:
            if player["dnp"]:
                player_rows.append(
                    {
                        "game_id": row["game_id"], "team_id": team["id"], "player_id": player["id"],
                        "player": player["name"], "starter": False, "dnp": True, "ejected": False,
                        "box_min": 0.0, "pbp_min": 0.0, "last_on_min": -1, "closing": False,
                    }
                )
        for i, player in enumerate(players):
            seconds = grid[i, :REG_SECONDS]
            on_seconds = np.flatnonzero(seconds)
            cells = seconds.reshape(REGULATION_MINUTES, 60).sum(axis=1) / 60
            trouble = foul_trouble_minutes(game, player)
            player_rows.append(
                {
                    "game_id": row["game_id"], "team_id": team["id"], "player_id": player,
                    "player": box[player]["name"], "starter": box[player]["starter"], "dnp": False,
                    "ejected": box[player]["ejected"], "box_min": parse_minutes(box[player]["min"]),
                    "pbp_min": float(grid[i].sum() / 60),
                    "last_on_min": int(on_seconds[-1] // 60) if len(on_seconds) else -1,
                    "closing": bool(grid[i, REG_SECONDS - 180:REG_SECONDS].mean() >= 0.5),
                }
            )
            cell_rows.append(
                {
                    "game_id": row["game_id"], "team_id": team["id"], "player_id": player,
                    "cells": ",".join(f"{v:.2f}" for v in cells),
                    "foul_trouble": "".join("1" if v else "0" for v in trouble),
                }
            )
    return team_rows, player_rows, cell_rows
