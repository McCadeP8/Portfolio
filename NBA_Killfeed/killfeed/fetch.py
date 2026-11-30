"""Download raw ESPN play-by-play for every NBA game in the configured seasons.

Each game is cached as a compact gzip JSON in data/raw/games/ so the job is
resumable and the nightly update only pulls games it has not seen.
"""
from __future__ import annotations

import gzip
import json
import os
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

import requests

from .config import RAW_GAMES_DIR, RAW_DIR, SEASONS

SCOREBOARD_URL = "https://site.api.espn.com/apis/site/v2/sports/basketball/nba/scoreboard"
SUMMARY_URL = "https://site.api.espn.com/apis/site/v2/sports/basketball/nba/summary"
CORE_PLAYS_URL = "https://sports.core.api.espn.com/v2/sports/basketball/leagues/nba/events/{gid}/competitions/{gid}/plays"
HEADERS = {"User-Agent": "Mozilla/5.0"}
SEASON_TYPE_LABELS = {2: "Regular Season", 3: "Playoffs", 5: "Play-In"}


def fetch_json(url: str, retries: int = 5, **params: Any) -> dict[str, Any]:
    last: Exception | None = None
    for attempt in range(1, retries + 1):
        try:
            response = requests.get(url, params=params, headers=HEADERS, timeout=40)
            response.raise_for_status()
            return response.json()
        except Exception as exc:  # noqa: BLE001 - retry any transport error
            last = exc
            time.sleep(1.5 * attempt)
    raise RuntimeError(f"failed {url} {params}: {last}")


def _days(start: date, end: date):
    cur = start
    while cur <= end:
        yield cur
        cur += timedelta(days=1)


def season_game_index(season: str, start: date, end: date) -> list[dict[str, Any]]:
    """Every completed NBA game (regular season, play-in, playoffs) in a window."""
    end = min(end, date.today())
    games: dict[str, dict[str, Any]] = {}
    with ThreadPoolExecutor(max_workers=8) as pool:
        boards = list(pool.map(lambda d: fetch_json(SCOREBOARD_URL, dates=f"{d:%Y%m%d}", limit=100), _days(start, end)))
    for data in boards:
        for event in data.get("events", []):
            comp = event["competitions"][0]
            if not comp.get("status", {}).get("type", {}).get("completed"):
                continue
            stype = int(event.get("season", {}).get("type", 0))
            if stype not in SEASON_TYPE_LABELS:
                continue
            teams = {c["homeAway"]: c for c in comp["competitors"]}
            if not all(1 <= int(c["team"]["id"]) <= 30 for c in teams.values()):
                continue  # All-Star / exhibition squads
            row: dict[str, Any] = {
                "game_id": str(event["id"]),
                "season": season,
                "season_type": SEASON_TYPE_LABELS[stype],
                "game_date": event["date"][:10],
                "start_utc": event["date"],
            }
            for side in ("home", "away"):
                c = teams[side]
                row[f"{side}_id"] = str(c["team"]["id"])
                row[f"{side}_abbr"] = c["team"].get("abbreviation")
                row[f"{side}_name"] = c["team"].get("displayName")
                row[f"{side}_color"] = c["team"].get("color")
                row[f"{side}_alt_color"] = c["team"].get("alternateColor")
                row[f"{side}_score"] = int(float(c.get("score") or 0))
            games[row["game_id"]] = row
    return list(games.values())


def compact_game(meta: dict[str, Any], summary: dict[str, Any]) -> dict[str, Any]:
    plays = []
    for p in summary.get("plays", []):
        parts = [x.get("athlete", {}).get("id") for x in p.get("participants", [])]
        parts += [None] * (3 - len(parts))
        plays.append(
            [
                int(p.get("sequenceNumber") or 0),
                int(p.get("type", {}).get("id") or 0),
                p.get("type", {}).get("text"),
                p.get("text"),
                int(p.get("period", {}).get("number") or 0),
                p.get("clock", {}).get("displayValue"),
                p.get("team", {}).get("id"),
                int(p.get("scoreValue") or 0),
                bool(p.get("scoringPlay")),
                bool(p.get("shootingPlay")),
                int(p.get("pointsAttempted") or 0),
                int(p.get("awayScore") or 0),
                int(p.get("homeScore") or 0),
                parts[0],
                parts[1],
                parts[2],
                p.get("wallclock"),
            ]
        )
    athletes = []
    for team_block in summary.get("boxscore", {}).get("players", []):
        tid = str(team_block.get("team", {}).get("id"))
        for group in team_block.get("statistics", []):
            for a in group.get("athletes", []):
                ath = a.get("athlete", {})
                athletes.append(
                    [str(ath.get("id")), ath.get("displayName"), tid, (ath.get("headshot") or {}).get("href")]
                )
    return {"meta": meta, "plays": plays, "athletes": athletes}


def _ref_id(obj: dict[str, Any] | None, marker: str) -> str | None:
    ref = (obj or {}).get("$ref", "")
    if marker not in ref:
        return (obj or {}).get("id")
    return ref.split(marker)[1].split("?")[0].split("/")[0]


def core_summary(game_id: str) -> dict[str, Any]:
    """Rebuild a summary-shaped payload from the core API (plays only, no box score)."""
    plays: list[dict[str, Any]] = []
    page = 1
    while True:
        data = fetch_json(CORE_PLAYS_URL.format(gid=game_id), limit=300, page=page)
        for item in data.get("items", []):
            item["team"] = {"id": _ref_id(item.get("team"), "/teams/")}
            item["participants"] = [
                {"athlete": {"id": _ref_id(x.get("athlete"), "/athletes/")}} for x in (item.get("participants") or []) if x
            ]
            plays.append(item)
        if page >= int(data.get("pageCount") or 1):
            break
        page += 1
    return {"plays": plays}


def game_path(game_id: str) -> Path:
    return RAW_GAMES_DIR / f"{game_id}.json.gz"


def fetch_game(meta: dict[str, Any]) -> str:
    try:
        summary = fetch_json(SUMMARY_URL, retries=2, event=meta["game_id"])
    except RuntimeError:
        summary = core_summary(meta["game_id"])  # some playoff games 404 on the summary endpoint
    game = compact_game(meta, summary)
    if len(game["plays"]) < 150:
        raise RuntimeError(f"{meta['game_id']} only has {len(game['plays'])} plays")
    with gzip.open(game_path(meta["game_id"]), "wt", encoding="utf-8") as fh:
        json.dump(game, fh, separators=(",", ":"))
    return meta["game_id"]


PLAY_COLS = ["seq", "type_id", "type", "text", "period", "clock", "team", "score_value", "scoring", "shooting",
             "pts_att", "away", "home", "p1", "p2", "p3"]


def pack_path(season: str) -> Path:
    return RAW_DIR / f"plays_{season}.parquet"


def season_index(season: str) -> list[dict[str, Any]]:
    cache = RAW_DIR / f"index_{season}.json"
    return json.loads(cache.read_text()) if cache.exists() else []


def is_finished(season: str) -> bool:
    return SEASONS[season][1] < date.today() - timedelta(days=30)


def has_raw(season: str) -> bool:
    return pack_path(season).exists() or any(game_path(g["game_id"]).exists() for g in season_index(season))


def load_loose(meta: dict[str, Any]) -> dict[str, Any] | None:
    path = game_path(meta["game_id"])
    if not path.exists():
        return None
    with gzip.open(path, "rt", encoding="utf-8") as fh:
        return json.load(fh)


def pack_season(season: str) -> None:
    """Fold a finished season's ~1,300 per-game files into two parquet files, then delete them."""
    import pandas as pd

    plays, athletes, paths = [], [], []
    for meta in season_index(season):
        game = load_loose(meta)
        if game is None:
            continue
        gid = meta["game_id"]
        plays += [[gid] + row[:16] for row in game["plays"]]
        athletes += [[gid] + row for row in game["athletes"]]
        paths.append(game_path(gid))
    if not plays:
        return
    df = pd.DataFrame(plays, columns=["game_id"] + PLAY_COLS)
    df.to_parquet(pack_path(season), compression="zstd", index=False)
    pd.DataFrame(athletes, columns=["game_id", "player_id", "player", "team_id", "headshot"]).to_parquet(
        RAW_DIR / f"athletes_{season}.parquet", compression="zstd", index=False)
    for path in paths:
        path.unlink()
    print(f"packed {season}: {len(paths)} games, {len(df):,} plays")


def iter_games(season: str):
    """Yield every cached game of a season, from the season pack or the per-game files."""
    index = season_index(season)
    if pack_path(season).exists():
        import pandas as pd

        metas = {g["game_id"]: g for g in index}
        plays = pd.read_parquet(pack_path(season))
        ath = pd.read_parquet(RAW_DIR / f"athletes_{season}.parquet")
        ath_by = {gid: grp.drop(columns="game_id").values.tolist() for gid, grp in ath.groupby("game_id", sort=False)}
        plays = plays.astype(object).where(plays.notna(), None)
        for gid, grp in plays.groupby("game_id", sort=False):
            rows = [r + [None] for r in grp.drop(columns="game_id").values.tolist()]
            yield {"meta": metas[gid], "plays": rows, "athletes": ath_by.get(gid, [])}
        return
    for meta in index:
        game = load_loose(meta)
        if game is not None:
            yield game


def run(workers: int = 8, refresh_days: int = 3) -> None:
    RAW_GAMES_DIR.mkdir(parents=True, exist_ok=True)
    todo: list[dict[str, Any]] = []
    cutoff = (date.today() - timedelta(days=refresh_days)).isoformat()
    # On a machine without the raw archive (the GitHub Actions nightly job), only
    # the live season is fetched; finished seasons keep their committed outputs.
    current_only = os.environ.get("KILLFEED_CURRENT_ONLY") == "1"
    for season, (start, end) in SEASONS.items():
        if pack_path(season).exists():
            continue  # finished and packed: nothing new can appear
        if current_only and is_finished(season):
            continue
        cache = RAW_DIR / f"index_{season}.json"
        if is_finished(season) and cache.exists():
            games = json.loads(cache.read_text())
        else:
            games = season_game_index(season, start, end)
            cache.write_text(json.dumps(games))
        print(f"{season}: {len(games)} completed games")
        todo += [g for g in games if not game_path(g["game_id"]).exists() or g["game_date"] >= cutoff]
    print(f"fetching {len(todo)} games")
    failed = []
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = {pool.submit(fetch_game, g): g for g in todo}
        for i, fut in enumerate(as_completed(futures), 1):
            try:
                fut.result()
            except Exception as exc:  # noqa: BLE001
                failed.append(futures[fut]["game_id"])
                print("  FAILED", exc)
            if i % 100 == 0:
                print(f"  {i}/{len(todo)}  {datetime.now():%H:%M:%S}", flush=True)
    print(f"done, {len(failed)} failed: {failed[:20]}")
    if not failed:
        for season in SEASONS:
            if is_finished(season) and not pack_path(season).exists():
                pack_season(season)


if __name__ == "__main__":
    run()
