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
    # air yards by receiver position: a RB's targets aren't a WR's targets moved closer
    pos = positions_all()
    tpos = throws["receiver_player_id"].map(pos)
    air_by_pos = {g: hist(throws.loc[tpos == g, "air_yards"], -10, 59) for g in ["RB", "WR", "TE"]}
    adot_by_pos = {g: r(throws.loc[tpos == g, "air_yards"].mean(), 2) for g in ["RB", "WR", "TE"]}
    # red-zone passes: outcomes straight from the data by distance and position (the air-yards model
    # can't produce a TE's goal-line TD rate from his short average depth)
    rz_pass = {}
    for name, lo, hi in (("1-5", 1, 5), ("6-10", 6, 10), ("11-20", 11, 20)):
        x = throws[throws["yardline_100"].between(lo, hi) & throws["receiver_player_id"].notna()]
        xp = x["receiver_player_id"].map(pos)
        rz_pass[name] = {g: {"td": r(x.loc[xp == g, "pass_touchdown"].mean()),
                             "comp": r(((x["complete_pass"] == 1) & (x["pass_touchdown"] == 0))[xp == g].mean()),
                             "int": r(x.loc[xp == g, "interception"].mean())} for g in ["RB", "WR", "TE"]}
    # goal-line runs: TD rate by distance, QB vs everyone else (yards distributions overstate it)
    rz_run = {}
    for name, lo, hi in (("1", 1, 1), ("2-3", 2, 3), ("4-6", 4, 6), ("7-10", 7, 10)):
        x = runs[runs["yardline_100"].between(lo, hi) & (runs["qb_kneel"] == 0)]
        isqb = x["rusher_player_id"].isin(qb_ids)
        rz_run[name] = {"QB": r(x.loc[isqb, "rush_touchdown"].mean()), "RB": r(x.loc[~isqb, "rush_touchdown"].mean())}
    return {
        "rz_pass": rz_pass,
        "rz_run": rz_run,
        "air_yards_by_pos": air_by_pos,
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
            "adot_by_pos": adot_by_pos,
            "league_ypc": r(rb_runs["yards_gained"].mean(), 3),
            "league_qb_ypc": r(qb_runs["yards_gained"].mean(), 3),
            # interceptions keep falling: scale the 2023-25 rates to the roster season's level
            "int_trend": r(throws.loc[throws["season"] == ROSTER_SEASON, "interception"].mean() / throws["interception"].mean(), 3),
            "throwaway": r(drop[(drop["sack"] == 0) & (drop["qb_scramble"] == 0) & (drop["pass_attempt"] == 1)]
                           ["receiver_player_id"].isna().mean() if "pass_attempt" in drop else 0.043),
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
GROUPS = ["RB", "WR", "TE"]
# how many players at each position touch the ball in a game (2025): sampled per game from this
def depth_dist(df: pd.DataFrame) -> dict:
    d = df[(df["season"] == ROSTER_SEASON) & df["play_type"].isin(["pass", "run"])]
    pos = positions()
    ids = pd.concat([d[["game_id", "posteam", "rusher_player_id"]].set_axis(["g", "t", "id"], axis=1),
                     d[["game_id", "posteam", "receiver_player_id"]].set_axis(["g", "t", "id"], axis=1)]).dropna().drop_duplicates()
    ids["pos"] = ids["id"].map(pos)
    out = {}
    for g in GROUPS:
        c = ids[ids["pos"] == g].groupby(["g", "t"]).size().clip(upper=6).value_counts(normalize=True).sort_index()
        out[g] = {"v": [int(v) for v in c.index], "p": [r(x) for x in c.values]}
    return out
# game-to-game variation, tuned so weekly spread and same-game correlations match 2021-25 (calibration/compare.py)
GAME_FORM_SD = 0.07    # each offense's day (log-scale SD on yards), split below into shared / own parts
GAME_SHARED_SD = 0.05  # the part both offenses share (weather, officiating, shootouts)
GAME_PASS_SD = 0.06    # extra passing-only form: a QB's day lifts all his receivers
GAME_RUSH_SD = 0.04    # extra rushing-only form
GAME_PLAN_SD = 0.32    # per-team pass-rate lean that day (logit): within-team targets SD 6.9 per game
GAME_PACE_SD = 0.05    # per-game pace (clock runoff): plays per game SD 8.6
K_INT = 6.0            # prior worth ~6 expected interceptions (~300 throws)
QB_PRIOR = {"comp_adj": -0.015, "int_mult": 1.15}   # small samples shrink toward a below-average (backup) QB


def positions_all() -> pd.Series:
    """Position for every player id seen 2021-2025 (most common listing)."""
    ws = [pd.read_parquet(ROOT / "data" / "raw" / f"stats_player_week_{y}.parquet", columns=["player_id", "position"])
          for y in range(2021, ROSTER_SEASON + 1) if (ROOT / "data" / "raw" / f"stats_player_week_{y}.parquet").exists()]
    w = pd.concat(ws)
    return w.groupby("player_id")["position"].agg(lambda x: x.mode()[0]).replace({"FB": "RB", "HB": "RB"})


def positions() -> pd.Series:
    w = pd.read_parquet(ROOT / "data" / "raw" / f"stats_player_week_{ROSTER_SEASON}.parquet")
    pos = w.groupby("player_id")["position"].agg(lambda x: x.mode()[0])
    return pos.replace({"FB": "RB", "HB": "RB"})


def mm_weights(ids, active_by_game: pd.Series, n_by_game: pd.Series, totals: pd.Series,
               alpha: float = 6.0, w0: float = 0.05, iters: int = 200) -> dict:
    """Usage weights for a position group, fit over every game at once.

    Model: in game g, player i gets each of the group's N_g events with probability
    w_i / sum(w_j for j active in g). Solved by the standard MM iteration for this
    (Bradley-Terry-style) likelihood, with a small prior (alpha events at share w0)
    so a player seen in one game can't get a huge weight. Weights are scaled so an
    average game's active weights sum to 1.
    """
    w = {i: 0.2 for i in ids}
    games = [(set(a) & set(ids), n_by_game.get(gid, 0)) for gid, a in active_by_game.items()]
    games = [(a, n) for a, n in games if a]
    for _ in range(iters):
        denom = dict.fromkeys(ids, 0.0)
        for a, n in games:
            W = sum(w[j] for j in a)
            for j in a:
                denom[j] += n / W
        w = {i: (totals.get(i, 0) + alpha * w0) / (denom[i] + alpha) for i in ids}
        scale = np.mean([sum(w[j] for j in a) for a, _ in games])
        w = {i: v / scale for i, v in w.items()}
    return w


def rosters(df: pd.DataFrame, lg: dict) -> dict:
    """Per team: QBs in depth order and every skill player with his share *when active*.

    A player's weight is his share of the team's carries (targets) in the games he played,
    shrunk toward a small prior, so a backup's weight stays a backup's weight. The engine
    renormalizes weights inside each position group among the players who are active, so
    when a starter is out his share flows to the others at his position (next man up).
    """
    d = df[df["season"] == ROSTER_SEASON]
    pos_of = positions()
    sc = d[d["play_type"].isin(["pass", "run"]) & (d["qb_kneel"] == 0) & (d["qb_spike"] == 0)]
    drop = sc[sc["qb_dropback"] == 1]
    throws = drop[(drop["sack"] == 0) & (drop["qb_scramble"] == 0) & drop["air_yards"].notna()]
    runs = sc[(sc["play_type"] == "run") & (sc["qb_scramble"] == 0)]
    rates = lg["rates"]

    def exp_comp(ay):
        for b in lg["by_air"]:
            if b["lo"] <= ay < b["hi"]:
                return b["comp"]
        return lg["by_air"][-1]["comp"]

    def exp_int(ay):
        for b in lg["by_air"]:
            if b["lo"] <= ay < b["hi"]:
                return b["int"]
        return lg["by_air"][-1]["int"]

    global LG_RZ
    lg_nonqb = runs[~runs["rusher_player_id"].isin(set(pos_of[pos_of == "QB"].index))]
    LG_RZ = {"carry": lg_nonqb.loc[lg_nonqb["yardline_100"] <= 10, "rusher_player_id"].map(pos_of)
             .value_counts(normalize=True).reindex(GROUPS).fillna(0).to_dict(),
             "tgt": throws.loc[(throws["yardline_100"] <= 10) & throws["receiver_player_id"].notna(), "receiver_player_id"]
             .map(pos_of).value_counts(normalize=True).reindex(GROUPS).fillna(0).to_dict()}
    throws = throws.assign(xcomp=throws["air_yards"].map(exp_comp),
                           xint=throws["air_yards"].map(exp_int) * rates["int_trend"])
    # the QB of each team-game = most dropbacks
    starter = drop.groupby(["game_id", "posteam"])["passer_player_id"].agg(lambda x: x.value_counts().idxmax())
    qb_ids = set(pos_of[pos_of == "QB"].index)       # by position: a RB who threw one pass is still a RB
    last_team = (pd.concat([sc[["week", "posteam", "rusher_player_id"]].rename(columns={"rusher_player_id": "id"}),
                            sc[["week", "posteam", "receiver_player_id"]].rename(columns={"receiver_player_id": "id"}),
                            sc[["week", "posteam", "passer_player_id"]].rename(columns={"passer_player_id": "id"})])
                 .dropna().sort_values("week").groupby("id")["posteam"].last())

    teams = {}
    for team in sorted(d["posteam"].dropna().unique()):
        tdrop, tthrow, trun = drop[drop["posteam"] == team], throws[throws["posteam"] == team], runs[runs["posteam"] == team]
        tgames = sorted(sc.loc[sc["posteam"] == team, "game_id"].unique(), key=lambda g: sc.loc[sc["game_id"] == g, "week"].iloc[0])
        week1 = tgames[0]

        # ---------- QBs
        qbs = []
        tstarts = starter.xs(team, level="posteam")
        for qid, q in tdrop.groupby("passer_player_id"):
            if len(q) < 10 or qid not in qb_ids:
                continue
            g_started = set(tstarts[tstarts == qid].index)
            qt = tthrow[tthrow["passer_player_id"] == qid]
            scr = q["qb_scramble"].sum() + (sc[(sc["rusher_player_id"] == qid) & (sc["qb_scramble"] == 1)
                                               & (sc["posteam"] == team)].shape[0])
            qruns = trun[trun["rusher_player_id"] == qid]
            in_starts = trun[trun["game_id"].isin(g_started)]
            rz = in_starts[in_starts["yardline_100"] <= 5]
            n_drop = len(q) + scr
            qbs.append({
                "id": qid, "name": q["passer_player_name"].mode()[0], "pos": "QB",
                "starts": len(g_started), "week1": week1 in g_started,
                "sack": r(shrink(q["sack"].sum(), n_drop, rates["sack"], 150)),
                "scramble": r(shrink(scr, n_drop, rates["scramble"], 50)),
                "comp_adj": r(shrink((qt["complete_pass"] - qt["xcomp"]).sum(), len(qt), QB_PRIOR["comp_adj"], 200)),
                # interceptions vs what his depth of throws would expect (the engine multiplies the same rates)
                "int_mult": r((qt["interception"].sum() + K_INT * QB_PRIOR["int_mult"])
                              / (qt["xint"].sum() + K_INT), 3),
                "run_share": r(shrink((in_starts["rusher_player_id"] == qid).sum(), len(in_starts), 0.06, 40)),
                "rz_run_share": r(shrink((rz["rusher_player_id"] == qid).sum(), len(rz), 0.12, 15)),
                "ypc_mult": r(shrink(qruns["yards_gained"].sum(), len(qruns), rates["league_qb_ypc"], 40)
                              / rates["league_qb_ypc"], 3),
                "current": last_team.get(qid) == team,
            })
        # depth: the Week 1 starter is the preseason QB1 (if he's still on the team), then by starts
        qbs.sort(key=lambda x: (x["week1"] and x["current"], x["starts"]), reverse=True)
        if sum(q["current"] for q in qbs) < 2:      # every team needs someone to come off the bench
            qbs.append({"id": f"{team}_QB", "name": f"{team} backup QB", "pos": "QB", "starts": 0, "week1": False,
                        "sack": r(rates["sack"] * 1.15), "scramble": rates["scramble"], "comp_adj": -0.03,
                        "int_mult": 1.3, "run_share": 0.06, "rz_run_share": 0.08, "ypc_mult": 0.9,
                        "current": True, "replacement": True})

        # ---------- skill players
        nonqb = trun[~trun["rusher_player_id"].isin(qb_ids)]
        tgt = tthrow[tthrow["receiver_player_id"].notna()]
        active = (pd.concat([nonqb[["game_id", "rusher_player_id"]].rename(columns={"rusher_player_id": "id"}),
                             tgt[["game_id", "receiver_player_id"]].rename(columns={"receiver_player_id": "id"})])
                  .drop_duplicates())
        players = []
        for pid, ga in active.groupby("id")["game_id"]:
            pos = pos_of.get(pid, "WR")
            if pos not in GROUPS:
                continue
            games = set(ga)
            ru, tg = nonqb[nonqb["game_id"].isin(games)], tgt[tgt["game_id"].isin(games)]
            my_ru, my_tg = ru[ru["rusher_player_id"] == pid], tg[tg["receiver_player_id"] == pid]
            my_c = my_tg[my_tg["complete_pass"] == 1]
            rz_ru, rz_tg = ru[ru["yardline_100"] <= 10], tg[tg["yardline_100"] <= 10]
            # weights are within the player's position group
            g_ru, g_tg = ru[ru["rusher_player_id"].map(pos_of) == pos], tg[tg["receiver_player_id"].map(pos_of) == pos]
            g_rz_ru, g_rz_tg = rz_ru[rz_ru["rusher_player_id"].map(pos_of) == pos], rz_tg[rz_tg["receiver_player_id"].map(pos_of) == pos]
            rush_w = shrink(len(my_ru), len(g_ru), 0.02, 25)
            tgt_w = shrink(len(my_tg), len(g_tg), 0.02, 25)
            rz_rush = shrink((rz_ru["rusher_player_id"] == pid).sum(), len(g_rz_ru), rush_w, 12)
            rz_tgt = shrink((rz_tg["receiver_player_id"] == pid).sum(), len(g_rz_tg), tgt_w, 12)
            players.append({
                "id": pid, "name": (my_ru["rusher_player_name"].mode()[0] if len(my_ru) and (len(my_tg) == 0 or len(my_ru) >= len(my_tg))
                                    else my_tg["receiver_player_name"].mode()[0]),
                "pos": pos, "games": len(games), "current": last_team.get(pid) == team,
                "rush_w": r(rush_w), "tgt_w": r(tgt_w),
                "rz_rush_mult": r(rz_rush / rush_w, 3), "rz_tgt_mult": r(rz_tgt / tgt_w, 3),
                "ypc_mult": r(shrink(my_ru["yards_gained"].sum(), len(my_ru), rates["league_ypc"], 60) / rates["league_ypc"], 3),
                "adot": r(shrink(my_tg["air_yards"].sum(), len(my_tg), rates["adot_by_pos"][pos], 25), 2),
                "catch_adj": r(shrink((my_tg["complete_pass"] - my_tg["xcomp"]).sum(), len(my_tg), 0, 60)),
                "yac_mult": r(shrink(my_c["yards_after_catch"].sum(), len(my_c), 5.0, 30) / 5.0, 3),
            })
        # replace the naive shares with weights fit across every game (backups' starts don't inflate them)
        gid_active = active.assign(pos=active["id"].map(pos_of))
        for g in GROUPS:
            ids = [x["id"] for x in players if x["pos"] == g]
            if not ids:
                continue
            act = gid_active[gid_active["pos"] == g].groupby("game_id")["id"].apply(set)
            for stat, events, col in (("rush_w", nonqb, "rusher_player_id"), ("tgt_w", tgt, "receiver_player_id")):
                ev = events[events[col].map(pos_of) == g]
                w = mm_weights(ids, act, ev.groupby("game_id").size(), ev[col].value_counts())
                for x in players:
                    if x["pos"] == g:
                        x[stat] = r(w[x["id"]])

        # depth order inside each group: by weight (carries for RB, targets otherwise)
        players.sort(key=lambda x: (GROUPS.index(x["pos"]), -(x["rush_w"] + x["tgt_w"] if x["pos"] == "RB" else x["tgt_w"])))

        # team-level split of carries and targets across position groups
        carry_g = nonqb["rusher_player_id"].map(pos_of).value_counts(normalize=True)
        tgt_g = tgt["receiver_player_id"].map(pos_of).value_counts(normalize=True)
        # inside the 10 the split changes (TEs and goal-line backs): team counts shrunk toward the league split
        rz_c = nonqb.loc[nonqb["yardline_100"] <= 10, "rusher_player_id"].map(pos_of).value_counts()
        rz_t = tgt.loc[tgt["yardline_100"] <= 10, "receiver_player_id"].map(pos_of).value_counts()
        carry_rz = {g: (rz_c.get(g, 0) + 20 * LG_RZ["carry"][g]) / (rz_c.sum() + 20) for g in GROUPS}
        tgt_rz = {g: (rz_t.get(g, 0) + 20 * LG_RZ["tgt"][g]) / (rz_t.sum() + 20) for g in GROUPS}
        kicks = d[(d["posteam"] == team) & (d["play_type"] == "field_goal")]
        teams[team] = {
            "qbs": qbs, "players": players,
            "carry_groups": {g: r(carry_g.get(g, 0)) for g in GROUPS},
            "tgt_groups": {g: r(tgt_g.get(g, 0)) for g in GROUPS},
            "carry_groups_rz": {g: r(v) for g, v in carry_rz.items()},
            "tgt_groups_rz": {g: r(v) for g, v in tgt_rz.items()},
            "kicker": kicks["kicker_player_name"].mode()[0] if len(kicks) else "K",
            "kicker_id": kicks["kicker_player_id"].mode()[0] if len(kicks) else None,
        }
    return teams


# ------------------------------------------------------------------ team defense
def defense(df: pd.DataFrame, lg: dict) -> dict:
    """Yards allowed per throw and per run vs league, and sack rate vs league, shrunk."""
    d = df[df["season"] == ROSTER_SEASON]
    sc = d[d["play_type"].isin(["pass", "run"]) & (d["qb_kneel"] == 0) & (d["qb_spike"] == 0)]
    drop = sc[sc["qb_dropback"] == 1]
    thr = drop[(drop["sack"] == 0) & (drop["qb_scramble"] == 0)]
    runs = sc[(sc["play_type"] == "run") & (sc["qb_scramble"] == 0)]
    lp, lr, ls = thr["yards_gained"].mean(), runs["yards_gained"].mean(), drop["sack"].mean()
    out = {}
    for team in sorted(sc["defteam"].dropna().unique()):
        t, ru, dr = thr[thr["defteam"] == team], runs[runs["defteam"] == team], drop[drop["defteam"] == team]
        out[team] = {"pass_mult": r(shrink(t["yards_gained"].sum(), len(t), lp, 300) / lp, 3),
                     "rush_mult": r(shrink(ru["yards_gained"].sum(), len(ru), lr, 200) / lr, 3),
                     "sack_mult": r(shrink(dr["sack"].sum(), len(dr), ls, 300) / ls, 3)}
    return out


if __name__ == "__main__":
    df = load()
    lg = outcomes(df)
    out = ROOT / "params" / "game.json"
    prev = json.loads(out.read_text()) if out.exists() else {}
    lg["rates"]["game_form_sd"] = GAME_FORM_SD
    lg["rates"].update(game_shared_sd=GAME_SHARED_SD, game_pass_sd=GAME_PASS_SD, game_rush_sd=GAME_RUSH_SD,
                       game_plan_sd=GAME_PLAN_SD, game_pace_sd=GAME_PACE_SD)
    game = {"version": 2, "season": ROSTER_SEASON, "outcomes": lg, "special": special(df), "clock": clock(df),
            "depth": depth_dist(df), "teams": rosters(df, lg), "defense": defense(df, lg)}
    for k in ("offense", "qb_pass", "qb_td", "injuries"):            # fit by the calibration scripts; keep them across rebuilds
        if k in prev:
            game[k] = prev[k]
    out.write_text(json.dumps(game, indent=1))
    print("clock", game["clock"])
    print("rates", lg["rates"])
    print("special", {k: v for k, v in game["special"].items() if not isinstance(v, dict)})
    print("fg 30/40/50/55/60:", [game["special"]["fg_make"][d] for d in (30, 40, 50, 55, 60)])
    b = game["teams"]["SF"]
    print("SF qbs", [(q["name"], q["starts"], q["week1"], q["scramble"], q["run_share"]) for q in b["qbs"]])
    print("SF players", [(p["name"], p["pos"], p["games"], p["rush_w"], p["tgt_w"], p["rz_rush_mult"]) for p in b["players"][:12]])
    print("groups", b["carry_groups"], b["tgt_groups"])
