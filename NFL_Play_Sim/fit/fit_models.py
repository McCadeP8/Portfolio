"""Fit the play-call and 4th-down models; write params.json.

Train on 2021-2024, test on 2025 (out of sample). The 2025 checks that matter
most are the ones that move fantasy points: pass rate by down, by score and by
game situation.

Usage: python fit/fit_models.py
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import log_loss

from features import fourth_features, playcall_features

ROOT = Path(__file__).resolve().parents[1]
TRAIN = [2021, 2022, 2023, 2024]
TEST = 2025


def load() -> pd.DataFrame:
    df = pd.read_parquet(ROOT / "data" / "pbp_trim.parquet")
    df = df[df["down"].notna() & df["posteam"].notna()].copy()
    df["down"] = df["down"].astype(int)
    return df


def lr(X: pd.DataFrame, y, multi: bool = False) -> LogisticRegression:
    m = LogisticRegression(C=10.0, max_iter=2000)
    m.fit(X.values, y)
    return m


def coef_dict(m: LogisticRegression, cols: list[str]) -> dict:
    if len(m.classes_) == 2:
        return {"intercept": float(m.intercept_[0]), "coef": dict(zip(cols, map(float, m.coef_[0])))}
    return {str(c): {"intercept": float(m.intercept_[i]), "coef": dict(zip(cols, map(float, m.coef_[i])))}
            for i, c in enumerate(m.classes_)}


def logit(p):
    p = np.clip(p, 1e-6, 1 - 1e-6)
    return np.log(p / (1 - p))


# ------------------------------------------------------------------ play call
def fit_playcall(df: pd.DataFrame) -> tuple[dict, dict]:
    sc = df[df["play_type"].isin(["pass", "run"]) & (df["qb_kneel"] == 0) & (df["qb_spike"] == 0)].copy()
    sc["y"] = sc["pass"].astype(int)
    tr, te = sc[sc["season"].isin(TRAIN)], sc[sc["season"] == TEST]
    X = playcall_features(tr)
    m = lr(X, tr["y"])
    p_tr = m.predict_proba(X.values)[:, 1]
    p_te = m.predict_proba(playcall_features(te).values)[:, 1]

    # team tendency: pass rate over expected, as a logit offset, per team-season (shrunk)
    sc.loc[tr.index, "p"] = p_tr
    sc.loc[te.index, "p"] = p_te
    offsets = {}
    for (season, team), g in sc.groupby(["season", "posteam"]):
        n = len(g)
        raw = logit(g["y"].mean()) - logit(g["p"].mean())
        offsets.setdefault(str(season), {})[team] = round(float(raw * n / (n + 300)), 4)

    te = te.assign(p=p_te)
    checks = {
        "test_logloss": round(log_loss(te["y"], p_te), 4),
        "base_logloss": round(log_loss(te["y"], np.full(len(te), tr["y"].mean())), 4),
        "by_down": {int(d): [round(g["y"].mean(), 3), round(g["p"].mean(), 3)] for d, g in te.groupby("down")},
        "by_score": {str(k): [round(g["y"].mean(), 3), round(g["p"].mean(), 3)]
                     for k, g in te.groupby(pd.cut(te["score_differential"], [-99, -15, -8, -1, 0, 7, 14, 99]),
                                            observed=True)},
        "q4_by_score": {str(k): [round(g["y"].mean(), 3), round(g["p"].mean(), 3)]
                        for k, g in te[te["qtr"] == 4].groupby(
                            pd.cut(te.loc[te["qtr"] == 4, "score_differential"], [-99, -9, -1, 0, 8, 99]),
                            observed=True)},
        "two_min": [round(te.loc[te["half_seconds_remaining"] <= 120, "y"].mean(), 3),
                    round(te.loc[te["half_seconds_remaining"] <= 120, "p"].mean(), 3)],
    }
    return {"features": list(X.columns), **coef_dict(m, list(X.columns)), "team_offsets": offsets}, checks


# ------------------------------------------------------------------ 4th down
def fit_fourth(df: pd.DataFrame) -> tuple[dict, dict]:
    f = df[(df["down"] == 4) & df["play_type"].isin(["pass", "run", "punt", "field_goal"])
           & (df["qb_kneel"] == 0)].copy()
    f["y"] = f["play_type"].map({"pass": "go", "run": "go", "punt": "punt", "field_goal": "fg"})
    tr, te = f[f["season"].isin(TRAIN)], f[f["season"] == TEST]
    X = fourth_features(tr)
    m = lr(X, tr["y"])
    P_te = pd.DataFrame(m.predict_proba(fourth_features(te).values), columns=m.classes_, index=te.index)
    P_tr = pd.DataFrame(m.predict_proba(X.values), columns=m.classes_, index=tr.index)
    P = pd.concat([P_tr, P_te])

    # coach aggressiveness: go rate over expected, logit offset on the "go" class (shrunk)
    f["go"] = (f["y"] == "go").astype(int)
    f["p_go"] = P.loc[f.index, "go"]
    offsets = {}
    for (season, team), g in f.groupby(["season", "posteam"]):
        n = len(g)
        raw = logit(g["go"].mean()) - logit(g["p_go"].mean())
        offsets.setdefault(str(season), {})[team] = round(float(raw * n / (n + 80)), 4)

    te = te.assign(p_go=P_te["go"], go=(te["y"] == "go").astype(int))
    yl_bins = pd.cut(te["yardline_100"], [0, 10, 30, 40, 50, 70, 100])
    checks = {
        "test_logloss": round(log_loss(te["y"], P_te[m.classes_].values, labels=m.classes_), 4),
        "go_rate": [round(te["go"].mean(), 3), round(te["p_go"].mean(), 3)],
        "go_by_field": {str(k): [round(g["go"].mean(), 3), round(g["p_go"].mean(), 3)]
                        for k, g in te.groupby(yl_bins, observed=True)},
        "go_short_ytg": [round(te.loc[te["ydstogo"] <= 2, "go"].mean(), 3),
                         round(te.loc[te["ydstogo"] <= 2, "p_go"].mean(), 3)],
    }
    return {"features": list(X.columns), "classes": list(m.classes_), "models": coef_dict(m, list(X.columns)),
            "team_offsets": offsets}, checks


if __name__ == "__main__":
    df = load()
    params, report = {"version": 1, "train_seasons": TRAIN, "test_season": TEST}, {}
    for name, fn in [("playcall", fit_playcall), ("fourth_down", fit_fourth)]:
        params[name], report[name] = fn(df)
    out = ROOT / "params"
    out.mkdir(exist_ok=True)
    (out / "params.json").write_text(json.dumps(params, indent=1))
    (out / "fit_report.json").write_text(json.dumps(report, indent=1))
    print(json.dumps(report, indent=1))
