"""Fit each QB's passing efficiency and each team's offense strength from a replay-availability sim.

Player ratings explain most of an offense, but not the QB's yards per attempt beyond his completion
rate, nor the line, the scheme or the play-caller. With the real 2025 availability replayed (so the
same players are on the field), this compares real and simulated:
  - yards per pass attempt for every QB         -> qb_pass[id]   (shrunk toward a backup-level prior)
  - yards per attempt / per carry for every team -> offense[team] = {pass_mult, rush_mult}
and folds the ratios into params/game.json. Re-sim and run again: it converges in a few rounds.

Usage: node sim/run_season.mjs 30 --avail && python calibration/fit_team_offense.py
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
K_QB = 150          # shrinkage for a QB's yards per attempt, in attempts
K_QB_TD = 8         # shrinkage for a QB's TD rate, in expected TDs
# Priors by role, relative to the average starter. Real 2025 QBs with <100 attempts: yards/att 11% lower,
# TD rate ~40% lower than the sim gave them. A starter = 8+ games with 15+ attempts.
BACKUP_YPA, BACKUP_TD = 0.89, 0.70
K_ATT, K_CAR = 150, 150
K_TD = 40           # shrinkage for red-zone finishing, in touchdowns (TD counts are noisy: keep only persistent skill)
TD_ELASTICITY = 1.2 # TDs move ~1.2x as much as the red-zone yardage multiplier (damps each step)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--season", type=int, default=2025)
    ap.add_argument("--reset", action="store_true", help="start every factor from 1.0")
    a = ap.parse_args()
    real = pd.read_parquet(ROOT / "data" / "raw" / f"stats_player_week_{a.season}.parquet")
    real = real[real["season_type"] == "REG"]
    sim = pd.read_csv(ROOT / "data" / "sim" / f"sim_{a.season}_avail.csv")
    n_sims = sim["sim"].nunique()
    gp = ROOT / "params" / "game.json"
    G = json.loads(gp.read_text())
    off = {} if a.reset else G.get("offense", {})
    qbm = {} if a.reset else {k: v for k, v in G.get("qb_pass", {}).items() if k != "_prior"}
    qbt = {} if a.reset else {k: v for k, v in G.get("qb_td", {}).items() if k != "_prior"}

    # ---------- QBs: yards per attempt and TD rate, all teams he played for
    rr = real[real["attempts"] > 0]
    rq = rr.groupby("player_id").agg(attempts=("attempts", "sum"), passing_yards=("passing_yards", "sum"),
                                     tds=("passing_tds", "sum"), starts=("attempts", lambda x: (x >= 15).sum()))
    sq = sim[(sim["pos"] == "QB") & (sim["att"] > 0)].groupby("id")[["att", "passYd", "passTd"]].sum() / n_sims
    ids = rq.index.intersection(sq.index)
    Q = pd.DataFrame(index=ids)
    Q["n"], Q["starter"] = rq.loc[ids, "attempts"], rq.loc[ids, "starts"] >= 8
    Q["old_y"] = [qbm.get(i, 1.0) for i in ids]
    Q["old_t"] = [qbt.get(i, 1.0) for i in ids]
    Q["ratio_y"] = rq.loc[ids, "passing_yards"] / Q["n"] / (sq.loc[ids, "passYd"] / sq.loc[ids, "att"] / Q["old_y"])
    Q["base_td"] = sq.loc[ids, "passTd"] / Q["old_t"] * Q["n"] / sq.loc[ids, "att"]     # expected TDs at factor 1
    Q["td"] = rq.loc[ids, "tds"]
    st = Q[Q["starter"]]
    lvl_y = np.average(st["ratio_y"], weights=st["n"])                                  # the average starter
    lvl_t = st["td"].sum() / st["base_td"].sum()
    step_qb = {}
    for pid, x in Q.iterrows():
        py, pt = (lvl_y, lvl_t) if x.starter else (lvl_y * BACKUP_YPA, lvl_t * BACKUP_TD)
        new_y = (x.n * x.ratio_y + K_QB * py) / (x.n + K_QB)
        new_t = (x.td + K_QB_TD * pt) / (x.base_td + K_QB_TD)
        qbm[pid], qbt[pid] = round(new_y, 4), round(new_t, 4)
        step_qb[pid] = new_y / x.old_y

    # ---------- teams: what the QB update doesn't already explain
    sim_q = sim[(sim["pos"] == "QB") & (sim["att"] > 0)].copy()
    sim_q["adj"] = sim_q["passYd"] * sim_q["id"].map(step_qb).fillna(1.0)
    st_pass = sim_q.groupby("team")[["att", "adj"]].sum() / n_sims
    rt_pass = real[real["attempts"] > 0].groupby("team")[["attempts", "passing_yards"]].sum()
    st_rush = sim[sim["pos"] != "QB"].groupby("team")[["rush", "rushYd"]].sum() / n_sims
    rt_rush = real[real["position"] != "QB"].groupby("team")[["carries", "rushing_yards"]].sum()
    st_td = sim.groupby("team")["td"].sum() / n_sims       # rushing + receiving TDs = all offensive TDs
    rt_td = real.groupby("team")[["passing_tds", "rushing_tds"]].sum().sum(axis=1)
    rows = []
    # what the sim gives with each team's factors at 1.0, then the real ratio to that, shrunk toward the
    # league-wide ratio. (Shrink the final value, not each step: repeated multiplicative steps fit 2025 completely.)
    T = pd.DataFrame(index=rt_pass.index)
    olds = {t: off.get(t, {"pass_mult": 1.0, "rush_mult": 1.0, "rz_mult": 1.0}) for t in T.index}
    T["n_a"], T["n_c"], T["r_td"] = rt_pass["attempts"], rt_rush["carries"], rt_td
    T["base_p_yds"] = [st_pass.loc[t, "adj"] / st_pass.loc[t, "att"] / olds[t]["pass_mult"] * T.loc[t, "n_a"] for t in T.index]
    T["base_r_yds"] = [st_rush.loc[t, "rushYd"] / st_rush.loc[t, "rush"] / olds[t]["rush_mult"] * T.loc[t, "n_c"] for t in T.index]
    T["base_td"] = [st_td.loc[t] / olds[t].get("rz_mult", 1.0) ** TD_ELASTICITY for t in T.index]
    T["r_p"], T["r_r"] = rt_pass["passing_yards"], rt_rush["rushing_yards"]
    lg_p, lg_r, lg_td = T.r_p.sum() / T.base_p_yds.sum(), T.r_r.sum() / T.base_r_yds.sum(), T.r_td.sum() / T.base_td.sum()
    for team in T.index:
        x, old = T.loc[team], olds[team]
        new_p = (x.r_p / x.base_p_yds * x.n_a + K_ATT * lg_p) / (x.n_a + K_ATT)
        new_r = (x.r_r / x.base_r_yds * x.n_c + K_CAR * lg_r) / (x.n_c + K_CAR)
        target = (x.r_td + K_TD * lg_td) / (x.base_td + K_TD)                       # TD ratio vs neutral, shrunk to league
        new_rz = min(max(target ** (1 / TD_ELASTICITY), 0.75), 1.3)
        off[team] = {"pass_mult": round(new_p, 4), "rush_mult": round(new_r, 4), "rz_mult": round(new_rz, 4)}
        rows.append((team, new_p / old["pass_mult"], new_r / old["rush_mult"], new_rz / old.get("rz_mult", 1.0)))
    G["offense"] = off
    G["qb_pass"] = {"_prior": round(lvl_y * BACKUP_YPA, 4), **qbm}
    G["qb_td"] = {"_prior": round(lvl_t * BACKUP_TD, 4), **qbt}
    gp.write_text(json.dumps(G, indent=1))
    df = pd.DataFrame(rows, columns=["team", "pass_step", "rush_step", "rz_step"])
    qs = pd.Series(step_qb)
    print("QB step: max |step-1| %.3f; team step: pass mean %.3f max %.3f, rush max %.3f; rz step mean %.3f max %.3f" % (
        (qs - 1).abs().max(), df.pass_step.mean(), (df.pass_step - 1).abs().max(), (df.rush_step - 1).abs().max(),
        df.rz_step.mean(), (df.rz_step - 1).abs().max()))
