"""College Football Playoff history from ESPN: every FBS game, the committee's weekly rankings,
the final ranking, the official seeds (12-team era) and the playoff results.

Everything is cached under data/raw/espn_cfb, so after the first pull a rebuild is instant.

A season's "selection day" is the release date of the committee's final ranking. The résumé the
committee saw is every game played before that moment (regular season + conference title games).
"""

from __future__ import annotations

import re
from pathlib import Path

import pandas as pd

from summit.ingest import espn_cfb as E

ROOT = Path(__file__).resolve().parents[2]
RAW = ROOT / "data" / "raw" / "espn_cfb"
SEASONS = [2021, 2022, 2023, 2024, 2025]
CFP_RANKING, CFP_SEEDS = 21, 22

CONF_SHORT = {
    "Southeastern Conference": "SEC", "Big Ten Conference": "Big Ten", "Big 12 Conference": "Big 12",
    "Atlantic Coast Conference": "ACC", "Pac-12 Conference": "Pac-12", "American Conference": "American",
    "American Athletic Conference": "American", "Mountain West Conference": "MWC", "Sun Belt Conference": "Sun Belt",
    "Conference USA": "C-USA", "Mid-American Conference": "MAC", "FBS Independents": "Ind", "FCS": "FCS",
}
POWER = {"SEC", "Big Ten", "Big 12", "ACC", "Pac-12"}  # Pac-12 counts as power only through 2023


def conf_short(name: str | None, abbr: str | None = None) -> str:
    return CONF_SHORT.get(name or "", abbr or name or "?")


def is_power(conf: str, season: int) -> bool:
    return conf in POWER and not (conf == "Pac-12" and season >= 2024)


# --------------------------------------------------------------------------- games + teams


def season_teams(season: int) -> pd.DataFrame:
    t = E.fetch_fbs_teams(season, cache=RAW / "standings" / f"{season}.json")
    t = t[t.is_fbs].copy()
    t["conf"] = [conf_short(c, a) for c, a in zip(t.conference, t.conference_abbr)]
    return t.reset_index(drop=True)


def season_games(season: int, fbs: set[str]) -> pd.DataFrame:
    """Every game with an FBS team (regular + postseason), parsed from cached scoreboards."""
    rows = []
    for st, wk in E.fetch_calendar(season):
        for e in E.fetch_week(season, st, wk, RAW):
            r = E.parse_event(e, fbs)
            if r:
                rows.append(r)
    g = pd.DataFrame(rows).drop_duplicates("game_id")
    return g.sort_values(["start_utc", "game_id"]).reset_index(drop=True)


# --------------------------------------------------------------------------- committee rankings


def _id_from_ref(ref: str) -> str:
    m = re.search(r"/teams/(\d+)", ref)
    return m.group(1) if m else ""


def _ranking_weeks(season: int, which: int, refresh: bool = False) -> list[str]:
    j = E.get_json(f"{E.CORE}/seasons/{season}/rankings/{which}", cache=RAW / "rankings" / f"{season}_{which}_index.json",
                   refresh=refresh)
    return [r["$ref"] for r in j.get("rankings", [])]


def _ranking(ref: str, season: int, which: int) -> dict:
    m = re.search(r"types/(\d+)/weeks/(\d+)", ref)
    key = f"{season}_{which}_{m.group(1)}_{m.group(2)}" if m else f"{season}_{which}_x"
    j = E.get_json(ref.split("?")[0], cache=RAW / "rankings" / f"{key}.json")
    return {"date": j.get("date"), "week": int(m.group(2)) if m else None,
            "ranks": [(int(r["current"]), _id_from_ref(r["team"]["$ref"])) for r in j.get("ranks", [])]}


def cfp_rankings(season: int, refresh: bool = False) -> list[dict]:
    """The committee's weekly top 25s, oldest first. The last one is the final ranking."""
    return [_ranking(r, season, CFP_RANKING) for r in _ranking_weeks(season, CFP_RANKING, refresh)]


def cfp_seeds(season: int, refresh: bool = False) -> dict[str, int]:
    refs = _ranking_weeks(season, CFP_SEEDS, refresh)
    if not refs:
        return {}
    return {tid: rk for rk, tid in _ranking(refs[-1], season, CFP_SEEDS)["ranks"]}


# --------------------------------------------------------------------------- champions + results


def champions(g: pd.DataFrame, conf_of: dict[str, str], before: str | None = None) -> dict[str, str]:
    """Conference champions from title games ("... Championship" between two league members)."""
    out = {}
    d = g[g.completed & g.notes.fillna("").str.contains("Championship", case=False)
          & ~g.notes.fillna("").str.contains("Playoff|National Championship", case=False)]
    if before:
        d = d[d.start_utc <= before]
    for r in d.itertuples():
        c = conf_of.get(r.home_id)
        if c and c == conf_of.get(r.away_id):
            out[c] = r.home_id if r.home_pts > r.away_pts else r.away_id
    return out


def playoff_games(g: pd.DataFrame) -> pd.DataFrame:
    n = g.notes.fillna("")
    return g[(g.season_type == "postseason") & n.str.contains("College Football Playoff|CFP", case=False)].copy()


def playoff_wins(g: pd.DataFrame) -> dict[str, int]:
    """Playoff wins per team (12-team era). Teams that lost their first game have 0."""
    out: dict[str, int] = {}
    for r in playoff_games(g).itertuples():
        if not r.completed:
            continue
        for me, mp, op in ((r.home_id, r.home_pts, r.away_pts), (r.away_id, r.away_pts, r.home_pts)):
            out[me] = out.get(me, 0) + int(mp > op)
    return out


def season(season: int) -> dict:
    """Everything about one past season, as the committee saw it on selection day."""
    t = season_teams(season)
    fbs = set(t.team_id)
    g = season_games(season, fbs)
    ranks = cfp_rankings(season)
    final = ranks[-1]
    cut = final["date"]
    conf_of = dict(zip(t.team_id, t.conf))
    pre = g[(g.season_type == "regular") & (g.start_utc <= cut)]
    return {
        "season": season, "teams": t, "games": g, "pre": pre, "conf_of": conf_of,
        "rankings": ranks, "final": {tid: rk for rk, tid in final["ranks"]},
        "seeds": cfp_seeds(season), "champs": champions(g, conf_of, cut),
        "wins": playoff_wins(g), "selection_date": cut,
    }
