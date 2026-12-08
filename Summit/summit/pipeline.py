"""Nightly data pull.

    python -m summit.pipeline                 # current CFB season
    python -m summit.pipeline --season 2026
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
from pathlib import Path

from summit.ingest import espn_cfb

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"


def current_cfb_season(today: dt.date | None = None) -> int:
    today = today or dt.date.today()
    return today.year if today.month >= 7 else today.year - 1  # bowls/CFP in Jan count as last season


def run_cfb(season: int) -> dict:
    raw = DATA / "raw" / "espn_cfb"
    teams, games, team_games = espn_cfb.collect_season(season, raw)

    DATA.mkdir(exist_ok=True)
    teams.to_parquet(DATA / f"teams_cfb_{season}.parquet", index=False)
    games.to_parquet(DATA / f"games_cfb_{season}.parquet", index=False)
    team_games.to_parquet(DATA / f"team_games_cfb_{season}.parquet", index=False)
    games.to_csv(DATA / f"games_cfb_{season}.csv", index=False)  # easy eyeballing

    export_site_json(season, teams, games)

    done = games[games.completed]
    summary = {
        "run_at": dt.datetime.now().isoformat(timespec="seconds"),
        "season": season,
        "fbs_teams": int(teams.is_fbs.sum()),
        "games_total": len(games),
        "games_final": len(done),
        "games_vs_fcs": int(((games.home_id == "FCS") | (games.away_id == "FCS")).sum()),
        "final_with_close_spread": int(done.get("spread_home_close").notna().sum()) if "spread_home_close" in done else 0,
        "final_with_box_stats": int(team_games.game_id.nunique()) if not team_games.empty else 0,
        "last_final": done.start_utc.max() if len(done) else None,
    }
    (DATA / f"last_run_cfb_{season}.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(json.dumps(summary, indent=2))
    return summary


SITE_DATA = ROOT / "web" / "public" / "data"

CONF_SHORT = {
    "Southeastern Conference": "SEC", "Big Ten Conference": "Big Ten", "Big 12 Conference": "Big 12",
    "Atlantic Coast Conference": "ACC", "Pac-12 Conference": "Pac-12", "American Conference": "American",
    "Mountain West Conference": "MWC", "Sun Belt Conference": "Sun Belt", "Conference USA": "C-USA",
    "Mid-American Conference": "MAC", "FBS Independents": "Ind", "FCS": "FCS",
}


def export_site_json(season: int, teams, games) -> None:
    """Compact JSON the web app loads: teams + every game (final and upcoming)."""
    def clean(v):
        return None if v is None or (isinstance(v, float) and v != v) else v

    team_rows = [{
        "id": r.team_id, "name": r.short_name, "full": r.team, "abbr": r.abbr,
        "mascot": clean(r.mascot),
        # ESPN's dark-background variant (black logos are unreadable on our dark theme).
        "logoDark": f"https://a.espncdn.com/i/teamlogos/ncaa/500-dark/{r.team_id}.png" if r.is_fbs else None,
        "conf": CONF_SHORT.get(r.conference, r.conference_abbr), "confName": r.conference,
        "confId": r.conference_id,
        "div": clean(r.division), "logo": clean(r.logo), "fbs": bool(r.is_fbs),
    } for r in teams.itertuples()]

    game_rows = []
    for r in games.itertuples():
        game_rows.append({
            "id": r.game_id, "date": r.start_utc, "week": clean(r.week), "type": r.season_type,
            "done": bool(r.completed), "neutral": bool(r.neutral_site), "conf": bool(r.conference_game),
            "home": r.home_id, "away": r.away_id,
            "homeName": r.home_name, "awayName": r.away_name,
            "hs": clean(r.home_pts), "as": clean(r.away_pts),
            "note": clean(r.notes), "spread": clean(getattr(r, "spread_home_close", None)),
            "total": clean(getattr(r, "total_close", None)),
        })
    SITE_DATA.mkdir(parents=True, exist_ok=True)
    payload = {"season": season, "updated": dt.datetime.now().isoformat(timespec="minutes"),
               "teams": team_rows, "games": game_rows}
    (SITE_DATA / f"cfb_{season}.json").write_text(json.dumps(payload, separators=(",", ":")), encoding="utf-8")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--season", type=int, default=None)
    args = ap.parse_args()
    run_cfb(args.season or current_cfb_season())


if __name__ == "__main__":
    main()
