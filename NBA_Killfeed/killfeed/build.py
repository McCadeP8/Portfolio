"""Raw play-by-play -> processed parquet tables the dashboard reads.

    python -m killfeed.build            # rebuild what changed
    python -m killfeed.build --fetch    # pull new games from ESPN first
    python -m killfeed.build --all      # force every season

Storage layout (ten seasons is ~12,500 games and ~2.5M possessions):

  data/raw/            git-ignored. Finished seasons are packed into one parquet
                       of plays per season; only the live season keeps per-game files.
  data/processed/
    games / players / teams .parquet        small, whole history
    season=YYYY-YY/events.parquet           every achievement, typed and zstd-compressed
    season=YYYY-YY/possessions.parquet      score after every possession (game-flow chart)
    season=YYYY-YY/player_games.parquet, team_games.parquet
    alltime_counts.parquet                  medals per entity x achievement x tier x season
    records.parquet                         top single instances per achievement, all-time

The app loads one season at a time and reads the all-time tables for the record
book, so it never has to hold ten seasons of events in memory. A finished
season is only re-parsed when the parser or the achievement catalog changes.
"""
from __future__ import annotations

import hashlib
import json
import sys
from collections import defaultdict
from datetime import date, timedelta
from pathlib import Path
from typing import Any

import pandas as pd

from . import fetch
from .achievements import CATALOG, TIER_XP, detect_game
from .config import PROCESSED_DIR, SEASONS
from .possessions import parse_game

ZSTD = dict(compression="zstd", index=False)
RECORDS_PER_ACH = 25


def code_hash() -> str:
    here = Path(__file__).parent
    blob = b"".join((here / f).read_bytes() for f in ("possessions.py", "achievements.py", "build.py"))
    # Same hash on Windows (CRLF checkout) and Linux (LF), so the nightly job does
    # not mistake a line-ending difference for a code change.
    return hashlib.md5(blob.replace(b"\r\n", b"\n")).hexdigest()


def season_dir(season: str) -> Path:
    return PROCESSED_DIR / f"season={season}"


def build_season(season: str) -> dict[str, Any]:
    games, poss_rows, events, team_games, player_games = [], [], [], [], []
    players: dict[str, dict[str, Any]] = {}
    teams: dict[str, dict[str, Any]] = {}
    skipped: list[str] = []

    for n, game in enumerate(fetch.iter_games(season), 1):
        meta = game["meta"]
        gid = int(meta["game_id"])
        try:
            poss, plays = parse_game(game)
        except Exception:  # noqa: BLE001 - a feed too broken to walk
            skipped.append(meta["game_id"])
            continue
        home, away = meta["home_id"], meta["away_id"]
        pts = defaultdict(int)
        for r in plays:
            pts[r["team_id"]] += r["points"]
        if not poss or pts[home] != meta["home_score"] or pts[away] != meta["away_score"]:
            skipped.append(meta["game_id"])  # ESPN feed does not add up to the final score
            continue

        start = pd.Timestamp(meta["start_utc"]).tz_convert("America/New_York")
        game_date = start.strftime("%Y-%m-%d")
        winner = home if meta["home_score"] > meta["away_score"] else away
        games.append(
            dict(game_id=gid, season=season, season_type=meta["season_type"], game_date=game_date,
                 home_id=home, away_id=away, home_abbr=meta["home_abbr"], away_abbr=meta["away_abbr"],
                 home_score=meta["home_score"], away_score=meta["away_score"], winner_id=winner,
                 periods=max(p["end_period"] for p in poss))
        )
        for side in ("home", "away"):
            tid = meta[f"{side}_id"]
            teams[tid] = dict(team_id=tid, abbr=meta[f"{side}_abbr"], name=meta[f"{side}_name"],
                              color="#" + (meta[f"{side}_color"] or "333333"),
                              alt_color="#" + (meta[f"{side}_alt_color"] or "999999"), last_date=game_date)
        names = {}
        for pid, name, tid, headshot in game["athletes"]:
            names[pid] = name
            prev = players.get(pid)
            if prev is None or game_date >= prev["last_date"]:
                players[pid] = dict(player_id=pid, player=name, team_id=tid, headshot=headshot, last_date=game_date)

        for p in poss:
            poss_rows.append((gid, p["end_elapsed"], p["home_score"], p["away_score"]))

        for e in detect_game(meta, poss, plays, names):
            e["game_id"] = gid
            events.append(e)

        for tid, opp in ((home, away), (away, home)):
            own = [p for p in poss if p["team_id"] == tid]
            team_games.append(
                dict(game_id=gid, team_id=tid, opp_id=opp, is_home=tid == home, win=tid == winner,
                     pts=pts[tid], opp_pts=pts[opp], poss=len(own))
            )

        line: dict[tuple[str, str], dict[str, int]] = defaultdict(lambda: defaultdict(int))
        for r in plays:
            tid, pid, kind = r["team_id"], r["player_id"], r["kind"]
            defense = away if tid == home else home
            if pid:
                s = line[(tid, pid)]
                s["pts"] += r["points"]
                if kind in ("2PT", "3PT"):
                    s["fga"] += 1
                    s["fgm"] += int(r["made"])
                    if kind == "3PT":
                        s["fg3a"] += 1
                        s["fg3m"] += int(r["made"])
                elif kind in ("FT", "TECH_FT"):
                    s["fta"] += 1
                    s["ftm"] += int(r["made"])
                elif kind == "TOV":
                    s["tov"] += 1
                elif kind in ("OREB", "DREB"):
                    s["reb"] += 1
            if r["assist_id"]:
                line[(tid, r["assist_id"])]["ast"] += 1
            if r["steal_id"]:
                line[(defense, r["steal_id"])]["stl"] += 1
            if r["block_id"]:
                line[(defense, r["block_id"])]["blk"] += 1
        for (tid, pid), s in line.items():
            row = dict(game_id=gid, team_id=tid, player_id=pid, win=tid == winner)
            for k in ("pts", "fgm", "fga", "fg3m", "fg3a", "ftm", "fta", "reb", "ast", "stl", "blk", "tov"):
                row[k] = s.get(k, 0)
            player_games.append(row)
        if n % 400 == 0:
            print(f"    {season}: parsed {n}", flush=True)

    out = season_dir(season)
    out.mkdir(parents=True, exist_ok=True)
    ev = pd.DataFrame(events)
    ev["xp"] = ev["tier"].map(TIER_XP).astype("int16")
    order = {a["key"]: i for i, a in enumerate(CATALOG)}
    ev["_o"] = ev["ach"].map(order)
    ev = ev.sort_values(["game_id", "elapsed", "_o"], na_position="last").drop(columns=["_o", "scope"])
    ev = ev.astype({"tier": "int8", "value": "float32", "period": "float32", "clock": "float32",
                    "end_period": "float32", "end_clock": "float32", "elapsed": "float32"})
    ev.to_parquet(out / "events.parquet", **ZSTD)
    pos = pd.DataFrame(poss_rows, columns=["game_id", "end_elapsed", "home_score", "away_score"]).astype(
        {"end_elapsed": "float32", "home_score": "int16", "away_score": "int16"})
    pos.to_parquet(out / "possessions.parquet", row_group_size=20_000, **ZSTD)
    tg = pd.DataFrame(team_games).astype({"pts": "int16", "opp_pts": "int16", "poss": "int16"})
    tg.to_parquet(out / "team_games.parquet", **ZSTD)
    pg = pd.DataFrame(player_games)
    stat_cols = [c for c in pg.columns if c not in ("game_id", "team_id", "player_id", "win")]
    pg = pg.astype({c: "int16" for c in stat_cols})
    pg.to_parquet(out / "player_games.parquet", **ZSTD)
    info = dict(season=season, games=len(games), skipped=skipped, possessions=len(poss_rows), events=len(ev),
                medals=int((ev["tier"] > 0).sum()))
    (out / "season.json").write_text(json.dumps(dict(info=info, games=games, players=list(players.values()),
                                                     teams=list(teams.values()))))
    print(f"  {season}: {len(games)} games, {len(poss_rows):,} possessions, {info['medals']:,} medals, "
          f"skipped {len(skipped)}", flush=True)
    return info


def combine() -> None:
    """Whole-history tables built from the per-season outputs."""
    games, players, teams, infos, counts, records = [], {}, {}, [], [], []
    scope = {a["key"]: a["scope"] for a in CATALOG}
    scope["race_to"] = "team"
    for season in SEASONS:
        path = season_dir(season) / "season.json"
        if not path.exists():
            continue
        blob = json.loads(path.read_text())
        infos.append(blob["info"])
        games += blob["games"]
        for p in blob["players"]:
            if p["player_id"] not in players or p["last_date"] >= players[p["player_id"]]["last_date"]:
                # keep a headshot if an older season had one and this one does not
                p["headshot"] = p["headshot"] or players.get(p["player_id"], {}).get("headshot")
                players[p["player_id"]] = p
        for t in blob["teams"]:
            if t["team_id"] not in teams or t["last_date"] >= teams[t["team_id"]]["last_date"]:
                teams[t["team_id"]] = t
        ev = pd.read_parquet(season_dir(season) / "events.parquet")
        ev["season"] = season
        ev["entity_id"] = [p if scope[a] == "player" else t for a, t, p in zip(ev["ach"], ev["team_id"], ev["player_id"])]
        med = ev[ev["tier"] > 0]
        c = med.groupby(["ach", "entity_id", "season", "tier"]).agg(n=("xp", "size"), xp=("xp", "sum")).reset_index()
        counts.append(c)
        best = ev[ev["ach"] != "race_to"].sort_values("value", ascending=False).groupby("ach").head(RECORDS_PER_ACH)
        records.append(best)

    g = pd.DataFrame(games).sort_values(["game_date", "game_id"])
    g.to_parquet(PROCESSED_DIR / "games.parquet", **ZSTD)
    pd.DataFrame(players.values()).drop(columns="last_date").to_parquet(PROCESSED_DIR / "players.parquet", **ZSTD)
    t = pd.DataFrame(teams.values()).drop(columns="last_date").sort_values("name")
    t["logo"] = "https://a.espncdn.com/i/teamlogos/nba/500/" + t["abbr"].str.lower() + ".png"
    t.to_parquet(PROCESSED_DIR / "teams.parquet", **ZSTD)
    pd.concat(counts).to_parquet(PROCESSED_DIR / "alltime_counts.parquet", **ZSTD)
    rec = pd.concat(records).sort_values("value", ascending=False).groupby("ach").head(RECORDS_PER_ACH)
    rec = rec.merge(g[["game_id", "game_date", "home_id", "away_id"]], on="game_id")
    rec.to_parquet(PROCESSED_DIR / "records.parquet", **ZSTD)
    skipped = [s for i in infos for s in i["skipped"]]
    (PROCESSED_DIR / "build_info.json").write_text(json.dumps(dict(
        built=pd.Timestamp.now().isoformat(timespec="seconds"), code=code_hash(), games=len(g),
        skipped_games=skipped, last_game_date=g["game_date"].max(), seasons=[i["season"] for i in infos],
        possessions=sum(i["possessions"] for i in infos), medals=sum(i["medals"] for i in infos)), indent=1))
    print(f"built {len(g):,} games across {len(infos)} seasons; {len(skipped)} garbled games skipped")


def build(force: bool = False) -> None:
    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
    info_path = PROCESSED_DIR / "build_info.json"
    old = json.loads(info_path.read_text()) if info_path.exists() else {}
    if old.get("code") != code_hash():
        force = True  # parser or catalog changed: every season is stale
    today = date.today()
    for season, (_start, end) in SEASONS.items():
        finished = end < today - timedelta(days=30)
        done = (season_dir(season) / "season.json").exists()
        if done and finished and not force:
            continue
        if not fetch.has_raw(season):
            continue
        build_season(season)
    combine()


if __name__ == "__main__":
    if "--fetch" in sys.argv:
        fetch.run()
    build(force="--all" in sys.argv)
