"""Injury model from 2021-2025: how often a regular gets hurt, per touch, and how long he's out.

A "spell" starts when a regular (by his recent usage) misses his team's next game and the
injury report confirms it (listed with an injury that week, or never seen again that season,
which is how IR looks in the data). Spell length = team games missed until he plays again;
spells still open at season end are season-ending (99).

Injuries are rolled per game, not per touch: in the data a regular's chance of missing the next
game does not rise with his workload (24-touch backs miss no more often than 12-touch backs).

Output: params/game.json -> injuries = {per_game: {QB,RB,WR,TE}, exit, miss: {pos: {v, p}}}
Usage: python fit/fit_injuries.py
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
SEASONS = [2021, 2022, 2023, 2024, 2025]
POS = ["QB", "RB", "WR", "TE"]


def touches(df: pd.DataFrame) -> pd.Series:
    # what the engine rolls injuries on: QB = sacks + carries; skill = carries + targets
    return np.where(df["position"] == "QB", df["sacks_suffered"] + df["carries"], df["carries"] + df["targets"])


def regular(df: pd.DataFrame) -> pd.Series:
    use = np.where(df["position"] == "QB", df["attempts"], df["carries"] + df["targets"])
    need = df["position"].map({"QB": 15, "RB": 8, "WR": 4, "TE": 3})
    return use >= need


def spells(season: int) -> tuple[pd.DataFrame, pd.DataFrame]:
    w = pd.read_parquet(ROOT / "data" / "raw" / f"stats_player_week_{season}.parquet")
    w = w[(w["season_type"] == "REG") & w["position"].isin(POS)].copy()
    inj = pd.read_parquet(ROOT / "data" / "raw" / f"injuries_{season}.parquet")
    inj = inj[inj["game_type"] == "REG"]
    hurt = inj[inj["report_primary_injury"].notna() & ~inj["report_primary_injury"].str.contains("Not injury", na=False)]
    hurt_weeks = hurt.groupby("gsis_id")["week"].apply(set)
    team_weeks = w.groupby("team")["week"].apply(lambda x: sorted(set(x)))

    w["touch"] = touches(w)
    w["reg"] = regular(w)
    rows, expo = [], []
    for pid, g in w.sort_values("week").groupby("player_id"):
        pos = g["position"].iloc[0]
        g = g.reset_index(drop=True)
        played = dict(zip(g["week"], g["team"]))
        for i, x in g.iterrows():
            # a regular = his last two appearances (this one included) average regular usage
            prev = g.iloc[max(0, i - 1): i + 1]
            if not prev["reg"].mean() >= 0.5:
                continue
            expo.append((pos, x["touch"], x["fantasy_points_ppr"]))
            tw = team_weeks[x["team"]]
            later = [t for t in tw if t > x["week"]]
            if not later or later[0] in played:
                continue
            # missed the next team game: count how many in a row
            missed = 0
            for t in later:
                if t in played:
                    break
                missed += 1
            season_end = all(t not in played for t in later)
            hw = hurt_weeks.get(pid, set())
            # confirmed by the injury report; players moved straight to IR are never listed, so a skill
            # player gone for the rest of the season counts too (a QB like that is usually benched)
            confirmed = (any(x["week"] <= t <= x["week"] + missed + 1 for t in hw)
                         or (season_end and missed >= 4 and pos != "QB"))
            if not confirmed and pos == "QB" and not (season_end and missed < 4):   # resting starters late isn't a benching
                # a healthy regular QB who loses his job: benched (fit separately below)
                rows.append({"pos": "QB_BENCH", "missed": 99 if season_end and missed >= 4 else missed,
                             "partial": False, "pts": x["fantasy_points_ppr"]})
            if confirmed:
                # did he leave that game early? (well under his recent usage)
                recent = g.iloc[max(0, i - 4): i]["touch"].mean() if i else np.nan
                rows.append({"pos": pos, "missed": 99 if season_end and missed >= 4 else missed,
                             "partial": bool(recent and x["touch"] < 0.5 * recent), "pts": x["fantasy_points_ppr"]})
    return pd.DataFrame(rows), pd.DataFrame(expo, columns=["pos", "touch", "pts"])


if __name__ == "__main__":
    sp, ex = zip(*(spells(s) for s in SEASONS))
    sp, ex = pd.concat(sp), pd.concat(ex)
    per_game, miss = {}, {}
    for p in POS:
        s, e = sp[sp["pos"] == p], ex[ex["pos"] == p]
        per_game[p] = round(len(s) / len(e), 4)
        bins = [1, 2, 3, 4, 5, 6, 8, 10, 13, 99]
        lens = s["missed"].clip(upper=99)
        v = [int(b) for b in bins]
        cnt = [((lens >= lo) & (lens < hi)).sum() for lo, hi in zip(bins, bins[1:] + [100])]
        miss[p] = {"v": v, "p": [round(c / sum(cnt), 4) for c in cnt]}
        print(f"{p}: {len(s)} spells over {len(e)} regular games ({len(s)/len(e):.3f}/game), "
              f"partial {s['partial'].mean():.2f}; "
              f"median miss {s['missed'].median():.0f}, season-ending {(s['missed'] == 99).mean():.2f}")
    exit_p = round(float(sp[sp["pos"] != "QB_BENCH"]["partial"].mean()), 3)
    # QB benchings: more likely after a bad game (under 10 fantasy points)
    b = sp[sp["pos"] == "QB_BENCH"]
    qe = ex[ex["pos"] == "QB"]
    print(f"QB benchings: {len(b)} over {len(qe)} games; share after a <10 pt game {(b['pts'] < 10).mean():.2f} "
          f"vs {(qe['pts'] < 10).mean():.2f} of all games")
    bad, good = (qe["pts"] < 10).sum(), (qe["pts"] >= 10).sum()
    bins = [1, 2, 3, 4, 6, 99]
    cnt = [((b["missed"] >= lo) & (b["missed"] < hi)).sum() for lo, hi in zip(bins, bins[1:] + [100])]
    bench = {"after_bad": round((b["pts"] < 10).sum() / bad, 4), "after_ok": round((b["pts"] >= 10).sum() / good, 4),
             "bad_pts": 10, "miss": {"v": bins, "p": [round(c / sum(cnt), 4) for c in cnt]}}
    print("bench", bench)
    gp = ROOT / "params" / "game.json"
    G = json.loads(gp.read_text())
    G["injuries"] = {"per_game": per_game, "exit": exit_p, "miss": miss, "qb_bench": bench,
                     "note": "fit/fit_injuries.py: missed-game spells of regulars, 2021-2025, confirmed by injury reports"}
    gp.write_text(json.dumps(G, indent=1))
    print("exit", exit_p, "miss", json.dumps(miss))
