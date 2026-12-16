"""Historical seasons (Kaggle March Machine Learning Mania data) in the normalized game format.

For each season we rebuild what the committee saw on Selection Sunday (DayNum 132): every
D-I game through the conference tournaments, then the actual outcome of selection:
which teams got bids (auto vs at-large), their seed line and region, play-in status, and how far
each team went in the tournament.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

KAGGLE = Path(__file__).resolve().parents[3] / "March_Madness_Model" / "Data"
SELECTION_DAY = 132
SEASONS = [2022, 2023, 2024, 2025, 2026]


def _read(name: str) -> pd.DataFrame:
    return pd.read_csv(KAGGLE / name)


def season_games(season: int) -> pd.DataFrame:
    d = _read("MRegularSeasonDetailedResults.csv")
    d = d[(d.Season == season) & (d.DayNum <= SELECTION_DAY)].reset_index(drop=True)
    tc = _read("MTeamConferences.csv")
    conf = tc[tc.Season == season].set_index("TeamID").ConfAbbrev
    w_home = d.WLoc != "A"  # H or N: winner listed as "home" side
    pick = lambda wcol, lcol: np.where(w_home, d[wcol], d[lcol])
    g = pd.DataFrame({
        "gid": [f"{season}-{i}" for i in range(len(d))],
        "day": d.DayNum,
        "home": pick("WTeamID", "LTeamID").astype(str),
        "away": np.where(w_home, d.LTeamID, d.WTeamID).astype(str),
        "hs": pick("WScore", "LScore"), "as_": np.where(w_home, d.LScore, d.WScore),
        "neutral": d.WLoc == "N", "done": True,
    })
    g["conf"] = d.WTeamID.map(conf).to_numpy() == d.LTeamID.map(conf).to_numpy()
    for k, (wc, lc) in {"fga": ("WFGA", "LFGA"), "orb": ("WOR", "LOR"), "tov": ("WTO", "LTO"),
                        "fta": ("WFTA", "LFTA"), "fgm": ("WFGM", "LFGM"), "fg3m": ("WFGM3", "LFGM3"),
                        "fg3a": ("WFGA3", "LFGA3"), "drb": ("WDR", "LDR")}.items():
        g[f"h_{k}"] = pick(wc, lc)
        g[f"a_{k}"] = np.where(w_home, d[lc], d[wc])
    return g


def season_teams(season: int) -> pd.DataFrame:
    t = _read("MTeams.csv")
    tc = _read("MTeamConferences.csv")
    t = t.merge(tc[tc.Season == season][["TeamID", "ConfAbbrev"]], on="TeamID")
    desc = _read("Conferences.csv").set_index("ConfAbbrev").Description
    return pd.DataFrame({"team": t.TeamID.astype(str), "name": t.TeamName,
                         "conf": t.ConfAbbrev.map(desc).map(conf_short)})


def selection(season: int) -> pd.DataFrame:
    """Actual tournament field: seed line, region, play-in, auto vs at-large, rounds won."""
    seeds = _read("MNCAATourneySeeds.csv")
    seeds = seeds[seeds.Season == season].copy()
    regions = _read("MSeasons.csv").set_index("Season").loc[season]
    seeds["team"] = seeds.TeamID.astype(str)
    seeds["region"] = seeds.Seed.str[0].map({c: regions[f"Region{c}"] for c in "WXYZ"})
    seeds["seed"] = seeds.Seed.str[1:3].astype(int)
    seeds["playin"] = seeds.Seed.str.len() > 3
    tc = _read("MTeamConferences.csv")
    desc = _read("Conferences.csv").set_index("ConfAbbrev").Description
    conf = tc[tc.Season == season].set_index("TeamID").ConfAbbrev
    seeds["conf"] = seeds.TeamID.map(conf)
    seeds["conf_key"] = seeds.conf

    # Auto bids: each conference tournament champion (final game of its tournament).
    ct = _read("MConferenceTourneyGames.csv")
    ct = ct[ct.Season == season]
    champs = ct.sort_values("DayNum").groupby("ConfAbbrev").tail(1).set_index("ConfAbbrev").WTeamID
    in_field = set(seeds.team)
    # A tournament champion that isn't in the field was ineligible (e.g. a school still moving up
    # to D-I); the bid went to another team. Conferences without a usable champion: their
    # worst-seeded team in the field is the automatic qualifier.
    aq = {t for t in champs.astype(str) if t in in_field}
    have = set(seeds[seeds.team.isin(aq)].conf)
    for c, grp in seeds.groupby("conf"):
        if c not in have:
            aq.add(grp.sort_values("seed").team.iloc[-1])
    seeds["auto"] = seeds.team.isin(aq)
    seeds["conf"] = seeds.conf.map(desc).map(conf_short)

    # Tournament wins (First Four wins don't count as a round).
    res = _read("MNCAATourneyCompactResults.csv")
    res = res[res.Season == season]
    if res.empty:
        res = espn_tourney_results(season)
    wins = res.WTeamID.astype(str).value_counts()
    seeds["wins"] = seeds.team.map(wins).fillna(0).astype(int) - seeds.playin.astype(int)
    seeds.loc[seeds.wins < 0, "wins"] = 0
    seeds["lost_playin"] = seeds.playin & ~seeds.team.isin(set(res.WTeamID.astype(str)))
    seeds.loc[seeds.lost_playin, "wins"] = -1
    seeds.attrs["has_results"] = len(res) > 0
    return seeds[["team", "seed", "region", "playin", "auto", "conf", "wins"]].reset_index(drop=True)


def espn_tourney_results(season: int) -> pd.DataFrame:
    """Tournament winners/losers from ESPN when the Kaggle file predates the tournament."""
    import datetime as dt
    from summit.ingest.espn_cbb import SITE, get_json, fetch_teams

    raw = Path(__file__).resolve().parents[2] / "data" / "raw" / "espn_cbb" / "tourney"
    kaggle_of = {v: k for k, v in espn_id_map(fetch_teams(season)).items()}
    rows = []
    day = dt.date(season, 3, 15)
    while day <= dt.date(season, 4, 10):
        key = day.strftime("%Y%m%d")
        cache = raw / f"{key}.json" if day < dt.date.today() - dt.timedelta(days=2) else None
        data = get_json(f"{SITE}/scoreboard", {"dates": key, "groups": 100, "limit": 300}, cache=cache)
        for e in data.get("events", []):
            c = e["competitions"][0]
            note = " ".join(n.get("headline", "") for n in c.get("notes", []))
            if "Men's Basketball Championship" not in note or not e["status"]["type"].get("completed"):
                continue
            w = [x for x in c["competitors"] if x.get("winner")]
            l = [x for x in c["competitors"] if not x.get("winner")]
            if w and l:
                rows.append({"WTeamID": kaggle_of.get(str(w[0]["team"]["id"])), "LTeamID": kaggle_of.get(str(l[0]["team"]["id"]))})
        day += dt.timedelta(days=1)
    return pd.DataFrame(rows, columns=["WTeamID", "LTeamID"]).dropna()


def regions(season: int) -> list[str]:
    r = _read("MSeasons.csv").set_index("Season").loc[season]
    return [r[f"Region{c}"] for c in "WXYZ"]


MANUAL_ESPN = {"1274": "2390", "1474": "2511"}  # Miami FL, Queens: names that don't match

CONF_SHORT = {
    "Atlantic Coast Conference": "ACC", "Big Ten Conference": "Big Ten", "Southeastern Conference": "SEC",
    "Big 12 Conference": "Big 12", "Big East Conference": "Big East", "Atlantic 10 Conference": "A-10",
    "West Coast Conference": "WCC", "Mountain West Conference": "Mountain West",
    "American Conference": "American", "American Athletic Conference": "American",
    "Missouri Valley Conference": "MVC", "Conference USA": "C-USA", "Sun Belt Conference": "Sun Belt",
    "Mid-American Conference": "MAC", "Coastal Athletic Association": "CAA", "Horizon League": "Horizon",
    "Ivy League": "Ivy", "Metro Atlantic Athletic Conference": "MAAC", "Metro Conference": "Metro",
    "Atlantic Sun Conference": "ASUN", "America East Conference": "America East", "Big Sky Conference": "Big Sky",
    "Big South Conference": "Big South", "Big West Conference": "Big West",
    "Mid-Eastern Athletic Conference": "MEAC", "Northeast Conference": "NEC", "Ohio Valley Conference": "OVC",
    "Pac-12 Conference": "Pac-12", "Pacific-12 Conference": "Pac-12", "Patriot League": "Patriot",
    "Southern Conference": "SoCon", "Southland Conference": "Southland",
    "Southwestern Athletic Conference": "SWAC", "Southwest Athletic Conference": "SWAC",
    "Summit League": "Summit", "United Athletic Conference": "UAC", "Western Athletic Conference": "WAC",
}


def conf_short(name: str) -> str:
    return CONF_SHORT.get(name, (name or "").replace(" Conference", ""))


def espn_id_map(espn_teams: pd.DataFrame) -> dict[str, str]:
    """Kaggle TeamID -> ESPN team id, by matching ESPN names against Kaggle's spelling table."""
    sp = _read("MTeamSpellings.csv")
    sp["k"] = sp.TeamNameSpelling.str.lower().str.replace(r"[^a-z0-9 &]", "", regex=True).str.strip()
    lookup = dict(zip(sp.k, sp.TeamID.astype(str)))
    out: dict[str, str] = dict(MANUAL_ESPN)
    norm = lambda s: (s or "").lower().replace("'", "").replace(".", "").replace("(", "").replace(")", "").strip()
    for r in espn_teams.itertuples():
        for cand in (r.location, r.short, r.team, (r.location or "").replace("State", "St"),
                     (r.short or "").replace("St", "State")):
            k = norm(cand)
            if k in lookup and lookup[k] not in out:
                out[lookup[k]] = r.team_id
                break
    return out
