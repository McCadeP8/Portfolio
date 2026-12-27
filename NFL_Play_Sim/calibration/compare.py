"""Compare simulated fantasy numbers with real ones for the same season.

Reads data/sim/sim_<season>.csv (sim/run_season.mjs) and nflverse weekly player stats,
then checks the levels that matter for fantasy: league totals, team scoring spread,
season totals by positional rank, weekly scores by rank, and per-player mean and spread.

Writes calibration/report_<season>.md and prints it.
Usage: python calibration/compare.py [--season 2025]
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
POS = ["QB", "RB", "WR", "TE"]
SEASON_RANKS = {"QB": [1, 3, 6, 12, 18, 24, 32], "RB": [1, 3, 6, 12, 24, 36, 48, 60],
                "WR": [1, 3, 6, 12, 24, 36, 48, 60, 72], "TE": [1, 3, 6, 12, 18, 24]}
WEEK_RANKS = {"QB": [1, 3, 6, 12, 18], "RB": [1, 3, 6, 12, 24, 36], "WR": [1, 3, 6, 12, 24, 36, 48], "TE": [1, 3, 6, 12, 18]}


def load(season: int, tag: str = ""):
    real = pd.read_parquet(ROOT / "data" / "raw" / f"stats_player_week_{season}.parquet")
    real = real[(real["season_type"] == "REG") & real["position"].isin(POS)].copy()
    real["pts"] = real["fantasy_points_ppr"]
    real["tds"] = real["rushing_tds"] + real["receiving_tds"]
    real = real.rename(columns={"player_id": "id", "player_display_name": "name", "position": "pos2",
                                "passing_yards": "passYd", "passing_tds": "passTd", "passing_interceptions": "int",
                                "carries": "rush", "rushing_yards": "rushYd", "receptions": "rec",
                                "targets": "tgt", "receiving_yards": "recYd"})
    sim = pd.read_csv(ROOT / "data" / "sim" / f"sim_{season}{tag}.csv")
    pos_of = real.groupby("id")["pos2"].agg(lambda s: s.mode()[0])
    sim["pos2"] = sim["id"].map(pos_of)
    sim.loc[sim["pos2"].isna() & (sim["pos"] == "QB"), "pos2"] = "QB"
    sim = sim[sim["pos2"].isin(POS)]
    sim["tds"] = sim["td"]
    return real, sim


def fmt_row(label, real_v, sim_v, digits=1):
    diff = (sim_v / real_v - 1) * 100 if real_v else float("nan")
    flag = "" if abs(diff) <= 10 else " ⚠"
    return f"| {label} | {real_v:.{digits}f} | {sim_v:.{digits}f} | {diff:+.0f}%{flag} |"


def report(season: int, tag: str = "") -> str:
    real, sim = load(season, tag)
    n_sims = sim["sim"].nunique()
    out = [f"# Calibration: {season}{tag} (sim = {n_sims} seasons)", ""]

    # ---------- league totals per team-game
    out += ["## League totals (per team-game)", "", "| Stat | Real | Sim | Diff |", "|---|---|---|---|"]
    real_games = real.groupby(["game_id", "team"]).size().shape[0]
    sim_games = sim.groupby(["sim", "game_id", "team"]).size().shape[0]
    for c in ["passYd", "passTd", "int", "rush", "rushYd", "tgt", "rec", "recYd", "tds"]:
        out.append(fmt_row(c, real[c].sum() / real_games, sim[c].sum() / sim_games, 2))
    out.append(fmt_row("fantasy pts (QB/RB/WR/TE)", real["pts"].sum() / real_games, sim["pts"].sum() / sim_games))
    out.append("")

    # ---------- season totals by positional rank
    out += ["## Season totals by positional rank", "",
            "Real totals include missed games; the sim column shows the same ranks averaged over sims.", "",
            "| Pos | Rank | Real | Sim | Diff |", "|---|---|---|---|---|"]
    rs = real.groupby(["pos2", "id"])["pts"].sum().reset_index()
    ss = sim.groupby(["sim", "pos2", "id"])["pts"].sum().reset_index()
    for p in POS:
        rv = rs[rs["pos2"] == p]["pts"].sort_values(ascending=False).to_numpy()
        sv = np.mean([g["pts"].sort_values(ascending=False).to_numpy()[:max(SEASON_RANKS[p])]
                      for _, g in ss[ss["pos2"] == p].groupby("sim") if len(g) >= max(SEASON_RANKS[p])], axis=0)
        for k in SEASON_RANKS[p]:
            out.append(f"| {p} | {k} | {rv[k-1]:.1f} | {sv[k-1]:.1f} | {(sv[k-1]/rv[k-1]-1)*100:+.0f}% |")
    out.append("")

    # ---------- weekly scores by rank (k-th best at the position each week, averaged over weeks)
    out += ["## Weekly scores by positional rank", "", "k-th best score at the position in a week, averaged over weeks.", "",
            "| Pos | Rank | Real | Sim | Diff |", "|---|---|---|---|---|"]
    for p in POS:
        def kth(df, keys):
            res = {}
            for _, g in df[df["pos2"] == p].groupby(keys):
                v = g["pts"].sort_values(ascending=False).to_numpy()
                for k in WEEK_RANKS[p]:
                    if len(v) >= k:
                        res.setdefault(k, []).append(v[k-1])
            return {k: np.mean(v) for k, v in res.items()}
        rk, sk = kth(real, ["week"]), kth(sim, ["sim", "week"])
        for k in WEEK_RANKS[p]:
            out.append(f"| {p} | {k} | {rk[k]:.1f} | {sk[k]:.1f} | {(sk[k]/rk[k]-1)*100:+.0f}% |")
    out.append("")

    # ---------- per-player: mean per game and weekly spread, for regulars
    out += ["## Per player (players with 8+ real games and 6+ pts/game)", ""]
    rp = real.groupby("id").agg(name=("name", "first"), pos=("pos2", "first"), team=("team", "last"),
                                g=("pts", "size"), ppg=("pts", "mean"), sd=("pts", "std"),
                                tgt=("tgt", "mean"), rush=("rush", "mean"))
    rp = rp[(rp["g"] >= 8) & (rp["ppg"] >= 6)]
    sp = sim.groupby("id").agg(ppg_sim=("pts", "mean"), sd_sim=("pts", "std"),
                               tgt_sim=("tgt", "mean"), rush_sim=("rush", "mean"))
    j = rp.join(sp, how="inner")
    miss = rp.index.difference(sp.index)
    out.append(f"{len(j)} matched; {len(miss)} real regulars not in the sim rosters "
               f"(e.g. {', '.join(rp.loc[miss].sort_values('ppg', ascending=False)['name'].head(8))}).")
    out.append("")
    out += ["| Pos | n | ppg real | ppg sim | corr ppg | SD real | SD sim | CV real | CV sim |", "|---|---|---|---|---|---|---|---|---|"]
    for p in POS + ["ALL"]:
        g = j if p == "ALL" else j[j["pos"] == p]
        if len(g) < 3:
            continue
        out.append(f"| {p} | {len(g)} | {g.ppg.mean():.1f} | {g.ppg_sim.mean():.1f} | {g.ppg.corr(g.ppg_sim):.2f} | "
                   f"{g.sd.mean():.1f} | {g.sd_sim.mean():.1f} | {(g.sd/g.ppg).mean():.2f} | {(g.sd_sim/g.ppg_sim).mean():.2f} |")
    out.append("")
    j["err"] = j["ppg_sim"] - j["ppg"]
    out += ["Biggest misses (sim ppg − real ppg):", "", "| Player | Pos | Team | G | Real | Sim | Tgt r/s | Rush r/s |", "|---|---|---|---|---|---|---|---|"]
    for _, x in pd.concat([j.nlargest(8, "err"), j.nsmallest(8, "err")]).iterrows():
        out.append(f"| {x['name']} | {x.pos} | {x.team} | {x.g} | {x.ppg:.1f} | {x.ppg_sim:.1f} | "
                   f"{x.tgt:.1f}/{x.tgt_sim:.1f} | {x.rush:.1f}/{x.rush_sim:.1f} |")
    out.append("")

    # ---------- boom / bust by position among regulars' weeks
    out += ["## Boom / bust (weeks from the regulars above)", "", "| Pos | ≥20 real | ≥20 sim | <5 real | <5 sim |", "|---|---|---|---|---|"]
    ids = j.index
    for p in POS:
        rw = real[real["id"].isin(ids) & (real["pos2"] == p)]["pts"]
        sw = sim[sim["id"].isin(ids) & (sim["pos2"] == p)]["pts"]
        out.append(f"| {p} | {(rw >= 20).mean():.0%} | {(sw >= 20).mean():.0%} | {(rw < 5).mean():.0%} | {(sw < 5).mean():.0%} |")
    out.append("")

    # ---------- correlations that drive fantasy stacking
    def stacks(df, keys):
        df = df.copy()
        season_tgt = df.groupby(["team", "id"])["tgt"].transform("sum")
        season_car = df.groupby(["team", "id"])["rush"].transform("sum")
        rows = []
        for k, g in df.groupby(keys + ["game_id", "team"]):
            qb = g[g["pos2"] == "QB"].nlargest(1, "pts")
            wr = g[g["pos2"].isin(["WR", "TE"])].assign(st=season_tgt[g.index]).nlargest(2, "st")
            rb = g[g["pos2"] == "RB"].assign(sc=season_car[g.index]).nlargest(1, "sc")
            if len(qb) and len(wr) == 2 and len(rb):
                rows.append({"g": k[-2], "k0": k[0] if len(keys) else 0, "team": k[-1], "qb": qb["pts"].iloc[0],
                             "p1": wr["pts"].iloc[0], "p2": wr["pts"].iloc[1], "rb": rb["pts"].iloc[0]})
        x = pd.DataFrame(rows)
        opp = x.merge(x, on=["k0", "g"], suffixes=("", "_o"))
        opp = opp[opp["team"] != opp["team_o"]]
        return {"QB-pass catcher 1": x["qb"].corr(x["p1"]), "QB-pass catcher 2": x["qb"].corr(x["p2"]),
                "Pass catcher 1-2": x["p1"].corr(x["p2"]), "QB-RB1": x["qb"].corr(x["rb"]),
                "QB-opposing QB": opp["qb"].corr(opp["qb_o"]), "RB1-opposing QB": opp["rb"].corr(opp["qb_o"])}
    rc, sc_ = stacks(real, []), stacks(sim[sim["sim"] < 30], ["sim"])
    out += ["## Correlations (same game)", "", "Pass catchers 1/2 = the team's top two WR/TE by season targets.", "",
            "| Pair | Real | Sim |", "|---|---|---|"]
    for k in rc:
        out.append(f"| {k} | {rc[k]:.2f} | {sc_[k]:.2f} |")
    out.append("")

    # ---------- availability: games played by the top players at each position (ranked by points per game played)
    TOPN = {"QB": 32, "RB": 48, "WR": 72, "TE": 24}
    out += ["## Games played (top players by points per game, 17-game season)", "",
            "| Pos | Top N | Real avg games | Sim avg games | Real ≤12 games | Sim ≤12 games |", "|---|---|---|---|---|---|"]
    for p, n in TOPN.items():
        rg = real[real["pos2"] == p].groupby("id")["pts"].agg(["mean", "size"])
        rg = rg[rg["size"] >= 4].nlargest(n, "mean")["size"]
        sg_ = sim[sim["pos2"] == p].groupby(["sim", "id"])["pts"].agg(["mean", "size"]).reset_index()
        sg_ = sg_[sg_["size"] >= 4].groupby("sim").apply(lambda g: g.nlargest(n, "mean")["size"], include_groups=False)
        out.append(f"| {p} | {n} | {rg.mean():.1f} | {sg_.mean():.1f} | {(rg <= 12).mean():.0%} | {(sg_ <= 12).mean():.0%} |")
    out.append("")

    # ---------- team scoring
    sched = json.loads((ROOT / "params" / f"schedule_{season}.json").read_text())
    rt = []
    for g in sched["games"]:
        if g["actual"]:
            rt += [(g["home"], g["actual"]["home"]), (g["away"], g["actual"]["away"])]
    rt = pd.DataFrame(rt, columns=["team", "pts"]).groupby("team")["pts"].mean()
    sg = pd.read_csv(ROOT / "data" / "sim" / f"sim_{season}{tag}_games.csv")
    st = pd.concat([sg[["home", "home_pts"]].set_axis(["team", "pts"], axis=1),
                    sg[["away", "away_pts"]].set_axis(["team", "pts"], axis=1)]).groupby("team")["pts"].mean()
    out += ["## Team scoring (points per game)", "",
            "| | Real | Sim |", "|---|---|---|",
            f"| League average | {rt.mean():.1f} | {st.mean():.1f} |",
            f"| SD across teams | {rt.std():.2f} | {st.std():.2f} |",
            f"| Best team | {rt.idxmax()} {rt.max():.1f} | {st.idxmax()} {st.max():.1f} |",
            f"| Worst team | {rt.idxmin()} {rt.min():.1f} | {st.idxmin()} {st.min():.1f} |",
            f"| Correlation real vs sim by team | {rt.corr(st):.2f} | |", ""]
    return "\n".join(out)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--season", type=int, default=2025)
    ap.add_argument("--tag", default="", help="sim file suffix, e.g. _avail")
    a = ap.parse_args()
    season, tag = a.season, a.tag
    text = report(season, tag)
    (ROOT / "calibration" / f"report_{season}{tag}.md").write_text(text, encoding="utf-8")
    print(text.encode('ascii', 'replace').decode())
