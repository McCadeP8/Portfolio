from __future__ import annotations

import argparse
import json
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone

import pandas as pd

from .config import CURRENT_SEASON, FIRST_SEASON, PROCESSED_DIR
from .espn import ESPNClient, fetch_coaches, fetch_game, fetch_injuries, fetch_schedule, game_path
from .metrics import build_all
from .transform import process_game


def save(frame: pd.DataFrame, name: str) -> None:
    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
    frame.to_parquet(PROCESSED_DIR / f"{name}.parquet", index=False)


def ingest_season(client: ESPNClient, season: int, workers: int, rebuild: bool, limit: int | None) -> dict:
    is_live = season == CURRENT_SEASON
    path = PROCESSED_DIR / f"team_games_{season}.parquet"
    if not is_live and path.exists() and not rebuild and limit is None:
        print(f"{season}: already complete, skipping")
        return {"season": season, "skipped": True}
    schedule = fetch_schedule(client, season, refresh=is_live)
    finals = [g for g in schedule if g["final"]]
    if limit:
        finals = finals[:limit]
    pending = [g for g in finals if not game_path(season, g["game_id"]).exists()]
    print(f"{season}: {len(finals)} final games, {len(pending)} to download", flush=True)
    failures: list[dict] = []

    def download(game: dict) -> None:
        fetch_game(client, season, game["game_id"])

    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = {pool.submit(download, g): g for g in pending}
        for number, future in enumerate(as_completed(futures), start=1):
            try:
                future.result()
            except Exception as exc:  # keep going; a failed game is retried next run
                failures.append({"game_id": futures[future]["game_id"], "error": str(exc)})
            if number % 200 == 0:
                print(f"  {season}: downloaded {number}/{len(pending)}", flush=True)

    team_rows, player_rows, cell_rows = [], [], []
    for game in finals:
        if not game_path(season, game["game_id"]).exists():
            continue
        try:
            teams, players, cells = process_game(fetch_game(client, season, game["game_id"]), game)
        except Exception as exc:
            failures.append({"game_id": game["game_id"], "error": f"parse: {exc}"})
            continue
        team_rows += teams
        player_rows += players
        cell_rows += cells
    save(pd.DataFrame(team_rows), f"team_games_{season}")
    save(pd.DataFrame(player_rows), f"player_games_{season}")
    save(pd.DataFrame(cell_rows), f"cells_{season}")
    print(f"{season}: processed {len(team_rows) // 2} games, {len(failures)} failures", flush=True)
    return {"season": season, "final_games": len(finals), "failures": failures}


def update_coaches(client: ESPNClient, seasons: list[int]) -> None:
    path = PROCESSED_DIR / "coaches.parquet"
    existing = pd.read_parquet(path) if path.exists() else pd.DataFrame(columns=["season", "team_id", "coach"])
    existing = existing[existing["season"] != CURRENT_SEASON]
    known = set(zip(existing["season"], existing["team_id"]))
    needed = [(s, t) for s in seasons for t in range(1, 31) if (s, t) not in known]

    def fetch(item: tuple[int, int]) -> dict | None:
        try:
            return {"season": item[0], "team_id": item[1], "coach": fetch_coaches(client, *item)}
        except RuntimeError as exc:
            print(f"Coach warning {item}: {exc}")
            return None

    with ThreadPoolExecutor(max_workers=4) as pool:
        rows = [r for r in pool.map(fetch, needed) if r]
    frames = [f for f in (existing, pd.DataFrame(rows)) if not f.empty]
    save(pd.concat(frames, ignore_index=True), "coaches")


def run(seasons: list[int], workers: int = 6, rebuild: bool = False, limit: int | None = None) -> None:
    client = ESPNClient()
    results = [ingest_season(client, s, workers, rebuild, limit) for s in seasons]
    update_coaches(client, list(range(FIRST_SEASON, CURRENT_SEASON + 1)))
    try:
        save(pd.DataFrame(fetch_injuries(client)), "injuries_today")
    except RuntimeError as exc:
        print(f"Injury report warning: {exc}")
    summary = build_all()
    manifest = {"updated_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"), "ingest": results, **summary}
    (PROCESSED_DIR / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(json.dumps(summary, indent=2))
    if any(r.get("failures") for r in results):
        print("Some games failed and will be retried on the next run.")


def main() -> None:
    parser = argparse.ArgumentParser(description="Update NBA State Lab from ESPN.")
    parser.add_argument("--seasons", type=int, nargs="+", default=None, help="ESPN season years, e.g. 2026 2027")
    parser.add_argument("--nightly", action="store_true", help="Only fetch newly final games this season")
    parser.add_argument("--workers", type=int, default=6)
    parser.add_argument("--rebuild", action="store_true", help="Re-parse completed seasons from cache")
    parser.add_argument("--limit", type=int, default=None)
    args = parser.parse_args()
    seasons = [CURRENT_SEASON] if args.nightly else (args.seasons or list(range(FIRST_SEASON, CURRENT_SEASON + 1)))
    run(seasons, args.workers, args.rebuild, args.limit)


if __name__ == "__main__":
    main()
