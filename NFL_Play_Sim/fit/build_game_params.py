"""Play-outcome distributions, special teams, clock and 2025 team rosters -> params/game.json.

Outcome distributions come from 2023-2025 (recent rules and play style).
Rosters and player tendencies come from 2025, shrunk toward the position average
so small samples don't produce silly ratings.

Usage: python fit/build_game_params.py
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
SEASONS = [2023, 2024, 2025]
ROSTER_SEASON = 2025


def load() -> pd.DataFrame:
    return pd.concat([pd.read_parquet(ROOT / "data" / "raw" / f"pbp_{s}.parquet") for s in SEASONS],
                     ignore_index=True).query("season_type == 'REG'")


def hist(values: pd.Series, lo: int, hi: int) -> dict:
    """Integer histogram clipped to [lo, hi] as {values, probs} for sampling."""
    v = values.dropna().round().clip(lo, hi).astype(int)
    counts = v.value_counts().sort_index()
    return {"v": counts.index.tolist(), "p": (counts / counts.sum()).round(6).tolist()}


def r(x, n=4):
    return round(float(x), n)


def shrink(obs_sum: float, n: float, prior: float, k: float) -> float:
    return (obs_sum + prior * k) / (n + k)


# ------------------------------------------------------------------ league outcomes
def outcomes(df: pd.DataFrame) -> dict:
    sc = df[df["play_type"].isin(["pass", "run"]) & (df["qb_kneel"] == 0) & (df["qb_spike"] == 0)]
    runs = sc[(sc["play_type"] == "run") & (sc["qb_scramble"] == 0)]
    qb_ids = set(sc["passer_player_id"].dropna())
    qb_runs = runs[runs["rusher_player_id"].isin(qb_ids)]
    rb_runs = runs[~runs["rusher_player_id"].isin(qb_ids)]
    drop = sc[sc["qb_dropback"] == 1]
    throws = drop[(drop["sack"] == 0) & (drop["qb_scramble"] == 0) & drop["air_yards"].notna()]
    scr = drop[drop["qb_scramble"] == 1]
    comp = throws[throws["complete_pass"] == 1]

    air_bins = [-10, 0, 5, 10, 15, 20, 30, 60]
    tb = pd.cut(throws["air_yards"], air_bins, right=False)
    cb = pd.cut(comp["air_yards"], air_bins, right=False)
    by_air = []
    for (k, g), (_, gc) in zip(throws.groupby(tb, observed=False), comp.groupby(cb, observed=False)):
        by_air.append({"lo": int(k.left), "hi": int(k.right),
                       "comp": r(g["complete_pass"].mean()), "int": r(g["interception"].mean()),
                       "yac": hist(gc["yards_after_catch"], -5, 70)})

    rz = rb_runs[rb_runs["yardline_100"] <= 10]
    return {
        "rb_run_yards": hist(rb_runs["yards_gained"], -10, 99),
        "qb_run_yards": hist(qb_runs["yards_gained"], -10, 99),
        "scramble_yards": hist(scr["yards_gained"], -5, 99),
        "sack_yards": hist(drop.loc[drop["sack"] == 1, "yards_gained"], -20, 0),
        "air_yards": hist(throws["air_yards"], -10, 59),
        "by_air": by_air,
        "rates": {
            "sack": r(drop["sack"].mean()),
            "scramble": r(drop["qb_scramble"].mean()),
            "run_fumble_lost": r(runs["fumble_lost"].mean()),
            "catch_fumble_lost": r(comp["fumble_lost"].mean()),
            "sack_fumble_lost": r(drop.loc[drop["sack"] == 1, "fumble_lost"].mean()),
            "run_oob": r(runs["out_of_bounds"].mean()),
            "catch_oob": r(comp["out_of_bounds"].mean()),
            "league_adot": r(throws["air_yards"].mean(), 2),
            "league_ypc": r(rb_runs["yards_gained"].mean(), 3),
            "rz_run_td": r(rz["rush_touchdown"].mean()),
        },
    }


# ------------------------------------------------------------------ special teams
def special(df: pd.DataFrame) -> dict:
    fg = df[df["play_type"] == "field_goal"].copy()
    fg["made"] = (fg["field_goal_result"] == "made").astype(int)
    fg_curve = {}
    for d in range(18, 71):
        g = fg[(fg["kick_distance"] >= d - 2) & (fg["kick_distance"] <= d + 2)]
        fg_curve[d] = r(g["made"].mean()) if len(g) >= 15 else 0.0
    for d in range(18, 71):                                   # make the curve non-increasing
        if d > 18:
            fg_curve[d] = min(fg_curve[d], fg_curve[d - 1])
    xp = df[df["play_type"] == "extra_point"]
    two = df[df["two_point_attempt"] == 1]

    # punts: net yards from the punting spot, for punts outside the opponent 45
    p = df[(df["play_type"] == "punt") & (df["punt_blocked"] == 0)].copy()
    nxt = df.shift(-1)
    p["next_yl"] = nxt.loc[p.index, "yardline_100"]
    p["next_pos"] = nxt.loc[p.index, "posteam"]
    p = p[(p["next_pos"] == p["defteam"]) & p["next_yl"].notna()]
    p["net"] = p["yardline_100"] - (100 - p["next_yl"])
    long_field = p[p["yardline_100"] >= 55]

    # kickoffs: receiving team's starting yardline (2025 rules only)
    k = df[(df["play_type"] == "kickoff") & (df["season"] == 2025)].copy()
    k["next_yl"] = nxt.loc[k.index, "yardline_100"]
    k["next_pos"] = nxt.loc[k.index, "posteam"]
    k = k[(k["next_pos"] == k["return_team"]) & k["next_yl"].notna()]
    onside = df[df["play_type"] == "kickoff"]
    return {
        "fg_make": fg_curve,
        "xp_make": r((xp["extra_point_result"] == "good").mean()),
        "two_pt_success": r((two["two_point_conv_result"] == "success").mean()),
        "punt_net": hist(long_field["net"], 10, 70),
        "kick_start_yl100": hist(k["next_yl"], 50, 95),
        "kick_return_td": r(k["return_touchdown"].mean()),
        "onside_recover": 0.10,
    }


# ------------------------------------------------------------------ clock
def clock(df: pd.DataFrame) -> dict:
    sc = df[df["play_type"].isin(["pass", "run"])].copy()
    nxt = df.shift(-1)
    sc["gap"] = sc["game_seconds_remaining"] - nxt.loc[sc.index, "game_seconds_remaining"]
    sc = sc[(nxt.loc[sc.index, "game_id"] == sc["game_id"]) & (nxt.loc[sc.index, "posteam"] == sc["posteam"])
            & nxt.loc[sc.index, "play_type"].isin(["pass", "run"]) & (sc["timeout"] == 0)
            & (nxt.loc[sc.index, "qtr"] == sc["qtr"]) & sc["gap"].between(0, 60)]
    running = (((sc["play_type"] == "run") | (sc["complete_pass"] == 1)) & (sc["out_of_bounds"] == 0))
    normal = sc["half_seconds_remaining"] > 300
    return {
        "running_normal": r(sc.loc[running & normal & (sc["no_huddle"] == 0), "gap"].median(), 1),
        "running_hurry": r(sc.loc[running & (sc["half_seconds_remaining"] <= 120)
                                  & (sc["score_differential"] <= 0), "gap"].median(), 1),
        "stopped": r(sc.loc[(sc["incomplete_pass"] == 1) & normal, "gap"].median(), 1),
    }


# ------------------------------------------------------------------ rosters
def rosters(df: pd.DataFrame, lg: dict) -> dict:
    d = df[df["season"] == ROSTER_SEASON]
    sc = d[d["play_type"].isin(["pass", "run"]) & (d["qb_kneel"] == 0) & (d["qb_spike"] == 0)]
    drop = sc[sc["qb_dropback"] == 1]
    throws = drop[(drop["sack"] == 0) & (drop["qb_scramble"] == 0) & drop["air_yards"].notna()]
    runs = sc[(sc["play_type"] == "run") & (sc["qb_scramble"] == 0)]
    rates = lg["rates"]
    comp_by_air = {b["lo"]: b["comp"] for b in lg["by_air"]}

    def exp_comp(ay):
        for b in lg["by_air"]:
            if b["lo"] <= ay < b["hi"]:
                return b["comp"]
        return lg["by_air"][-1]["comp"]

    throws = throws.assign(xcomp=throws["air_yards"].map(exp_comp))
    teams = {}
    for team in sorted(d["posteam"].dropna().unique()):
        tdrop, tthrow, trun = drop[drop["posteam"] == team], throws[throws["posteam"] == team], runs[runs["posteam"] == team]

        # QB: the one with the most dropbacks
        qid = tdrop["passer_player_id"].value_counts().idxmax()
        q, qt = tdrop[tdrop["passer_player_id"] == qid], tthrow[tthrow["passer_player_id"] == qid]
        qb = {
            "id": qid, "name": q["passer_player_name"].mode()[0], "pos": "QB",
            "sack": r(shrink(q["sack"].sum(), len(q), rates["sack"], 150)),
            "scramble": r(shrink(q["qb_scramble"].sum(), len(q), rates["scramble"], 150)),
            "comp_adj": r(shrink((qt["complete_pass"] - qt["xcomp"]).sum(), len(qt), 0, 200)),
            "int_mult": r(shrink(qt["interception"].sum(), len(qt), qt["xcomp"].size and 0.022, 300) / 0.022, 3),
        }

        # rushers: share of designed runs (QB included)
        rc = trun["rusher_player_id"].value_counts()
        rushers = []
        for pid, n in rc.head(4).items():
            g = trun[trun["rusher_player_id"] == pid]
            is_qb = pid == qid
            base = rates["league_ypc"]
            ypc = shrink(g["yards_gained"].sum(), n, base, 60)
            rushers.append({"id": pid, "name": g["rusher_player_name"].mode()[0],
                            "pos": "QB" if is_qb else "RB", "share": r(n / rc.head(4).sum()),
                            "ypc_mult": r(ypc / base, 3)})

        # receivers: target share, aDOT, catch rate over expected, YAC multiplier
        tc = tthrow["receiver_player_id"].value_counts()
        top = tc.head(7)
        rb_ids = {x["id"] for x in rushers}
        receivers = []
        for pid, n in top.items():
            g = tthrow[tthrow["receiver_player_id"] == pid]
            gc = g[g["complete_pass"] == 1]
            league_yac = 5.0
            receivers.append({
                "id": pid, "name": g["receiver_player_name"].mode()[0],
                "pos": "RB" if pid in rb_ids else "WR/TE",
                "share": r(n / top.sum()),
                "adot": r(shrink(g["air_yards"].sum(), n, rates["league_adot"], 25), 2),
                "catch_adj": r(shrink((g["complete_pass"] - g["xcomp"]).sum(), n, 0, 60)),
                "yac_mult": r(shrink(gc["yards_after_catch"].sum(), len(gc), league_yac, 30) / league_yac, 3),
            })

        kicks = d[(d["posteam"] == team) & (d["play_type"] == "field_goal")]
        teams[team] = {"qb": qb, "rushers": rushers, "receivers": receivers,
                       "kicker": kicks["kicker_player_name"].mode()[0] if len(kicks) else "K"}
    return teams


if __name__ == "__main__":
    df = load()
    lg = outcomes(df)
    game = {"version": 1, "outcomes": lg, "special": special(df), "clock": clock(df), "teams": rosters(df, lg)}
    out = ROOT / "params" / "game.json"
    out.write_text(json.dumps(game, indent=1))
    print("clock", game["clock"])
    print("rates", lg["rates"])
    print("special", {k: v for k, v in game["special"].items() if not isinstance(v, dict)})
    print("fg 30/40/50/55/60:", [game["special"]["fg_make"][d] for d in (30, 40, 50, 55, 60)])
    print("BUF", json.dumps(game["teams"]["BUF"], indent=0)[:1500])
