"""Build Bonus Stats tables from NBA Killfeed's cached ESPN play-by-play.

    python -m bonus.build            # rebuild seasons whose code or data changed
    python -m bonus.build --all      # rebuild every season with raw data
    python -m bonus.build --fetch    # pull new games first (Killfeed fetcher), then build

Writes data/processed/season=YYYY-YY/{segments,team_state,player_games,fouls,games}.parquet,
plus players.parquet, teams.parquet and build_info.json.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
from concurrent.futures import ProcessPoolExecutor
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd

from .config import PROCESSED_DIR, ROOT, SEASONS
from killfeed import fetch  # noqa: E402  (path set by config)

TABLES = ("segments", "team_state", "player_games", "fouls", "games")
INFO = PROCESSED_DIR / "build_info.json"


def code_hash() -> str:
    h = hashlib.md5()
    for name in ("parse.py", "rules.py", "build.py"):
        h.update((ROOT / "bonus" / name).read_bytes())
    return h.hexdigest()


def season_dir(season: str) -> Path:
    return PROCESSED_DIR / f"season={season}"


def build_season(season: str) -> dict:
    from .parse import parse_game

    out = {k: [] for k in TABLES}
    players: dict[str, tuple] = {}
    teams: dict[str, tuple] = {}
    skipped = []
    for game in fetch.iter_games(season):
        meta = game["meta"]
        try:
            res = parse_game(game)
        except Exception as exc:  # noqa: BLE001 - one bad feed should not stop a season
            skipped.append(meta["game_id"])
            print(f"  skip {meta['game_id']}: {exc}", flush=True)
            continue
        g = res["game"]
        if g["pbp_home"] != g["home_score"] or g["pbp_away"] != g["away_score"] or not res["player_games"]:
            skipped.append(meta["game_id"])
            continue
        for k in ("segments", "team_state", "player_games", "fouls"):
            out[k] += res[k]
        out["games"].append(g)
        for side in ("home", "away"):
            teams[str(meta[f"{side}_id"])] = (meta[f"{side}_abbr"], meta[f"{side}_name"], meta.get(f"{side}_color"), meta.get(f"{side}_alt_color"), meta["game_date"])
        for a in game["athletes"]:
            players[str(a[0])] = (a[1], str(a[2]), a[3] if len(a) > 3 else None, meta["game_date"])

    d = season_dir(season)
    d.mkdir(parents=True, exist_ok=True)
    frames = {k: pd.DataFrame(v) for k, v in out.items()}
    f = frames["fouls"]
    if len(f):
        f["value"] = f["value"].astype("float32")
        for c in ("clock",):
            f[c] = f[c].astype("float32")
    for k, df in frames.items():
        for c in df.columns:
            if df[c].dtype == "float64":
                df[c] = df[c].astype("float32")
        df.to_parquet(d / f"{k}.parquet", compression="zstd", index=False)

    games = frames["games"]
    reg = games[games.season_type == "Regular Season"] if len(games) else games
    info = {
        "season": season,
        "games": int(len(games)),
        "skipped": skipped,
        "sideout_n": int(games.sideout_n.sum()) if len(games) else 0,
        "sideout_pts": int(games.sideout_pts.sum()) if len(games) else 0,
        "forced_pen": int(games.forced_pen.sum()) if len(games) else 0,
        "missing_ft": int(games.missing_ft.sum()) if len(games) else 0,
        "lineup_flags": int(games.lineup_flags.sum()) if len(games) else 0,
        "bonus_trips": int(f.trip.sum()) if len(f) else 0,
        "last_game_date": str(games.game_date.max()) if len(games) else None,
        "reg_games": int(len(reg)),
    }
    print(f"{season}: {info['games']} games, {info['bonus_trips']} bonus trips, {len(skipped)} skipped", flush=True)
    return {"info": info, "players": players, "teams": teams}


def points_per_win(seasons: list[str]) -> dict:
    """Fit wins on point differential over every completed 82-game team-season (regular season)."""
    rows = []
    for s in seasons:
        p = season_dir(s) / "games.parquet"
        if not p.exists():
            continue
        g = pd.read_parquet(p)
        if g.empty:
            continue
        g = g[g.season_type == "Regular Season"]
        for side, opp in (("home", "away"), ("away", "home")):
            rows.append(pd.DataFrame({"season": s, "team": g[f"{side}_id"], "diff": g[f"{side}_score"] - g[f"{opp}_score"],
                                      "win": (g[f"{side}_score"] > g[f"{opp}_score"]).astype(int)}))
    df = pd.concat(rows)
    ts = df.groupby(["season", "team"]).agg(gp=("win", "size"), w=("win", "sum"), diff=("diff", "sum")).reset_index()
    ts = ts[ts.gp >= 60]
    x = ts["diff"] / ts.gp * 82
    y = ts.w / ts.gp * 82
    slope, intercept = np.polyfit(x, y, 1)
    r = float(np.corrcoef(x, y)[0, 1])
    return {"wins_per_point": float(slope), "points_per_win": float(1 / slope), "intercept": float(intercept), "r": r, "team_seasons": int(len(ts))}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--fetch", action="store_true")
    ap.add_argument("--season", action="append")
    args = ap.parse_args()

    if args.fetch:
        cwd = os.getcwd()
        fetch.run()
        os.chdir(cwd)

    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
    prev = json.loads(INFO.read_text()) if INFO.exists() else {}
    h = code_hash()
    todo = []
    for s in SEASONS:
        if args.season and s not in args.season:
            continue
        if not fetch.has_raw(s):
            continue
        missing = not all((season_dir(s) / f"{t}.parquet").exists() for t in TABLES)
        if args.all or args.season or missing or prev.get("code") != h or not fetch.is_finished(s):
            todo.append(s)
    print(f"building {todo}", flush=True)

    with ProcessPoolExecutor(max_workers=min(len(todo), max(1, (os.cpu_count() or 2) - 1)) or 1) as pool:
        results = list(pool.map(build_season, todo)) if todo else []

    # players / teams: merge into existing tables so seasons built elsewhere keep their rows
    pl_path, tm_path = PROCESSED_DIR / "players.parquet", PROCESSED_DIR / "teams.parquet"
    players = pd.read_parquet(pl_path) if pl_path.exists() else pd.DataFrame(columns=["player_id", "player", "team_id", "headshot", "last_date"])
    teams = pd.read_parquet(tm_path).drop(columns="logo", errors="ignore") if tm_path.exists() else pd.DataFrame(columns=["team_id", "abbr", "name", "color", "alt_color", "last_date"])
    for res in results:
        p = pd.DataFrame([(k, *v) for k, v in res["players"].items()], columns=players.columns)
        t = pd.DataFrame([(k, *v) for k, v in res["teams"].items()], columns=teams.columns)
        players = pd.concat([players, p]).sort_values("last_date").drop_duplicates("player_id", keep="last")
        teams = pd.concat([teams, t]).sort_values("last_date").drop_duplicates("team_id", keep="last")
    teams["logo"] = "https://a.espncdn.com/i/teamlogos/nba/500/" + teams["abbr"].str.lower() + ".png"
    teams["color"] = teams["color"].fillna("3E92CC").map(lambda c: c if str(c).startswith("#") else f"#{c}")
    teams["alt_color"] = teams["alt_color"].fillna("C3DDFD").map(lambda c: c if str(c).startswith("#") else f"#{c}")
    players.to_parquet(pl_path, compression="zstd", index=False)
    teams.to_parquet(tm_path, compression="zstd", index=False)

    seasons_info = prev.get("seasons", {})
    for res in results:
        seasons_info[res["info"]["season"]] = res["info"]
    built = sorted(s for s in seasons_info if (season_dir(s) / "games.parquet").exists())
    info = {
        "built": datetime.now().isoformat(timespec="seconds"),
        "code": h,
        "seasons": {s: seasons_info[s] for s in built},
        "fit": points_per_win([s for s in built if fetch.is_finished(s)] or built),
    }
    INFO.write_text(json.dumps(info, indent=1))
    print(f"done. points per win {info['fit']['points_per_win']:.1f} (r={info['fit']['r']:.3f})")


if __name__ == "__main__":
    sys.exit(main())
