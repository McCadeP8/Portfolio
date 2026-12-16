"""Monte Carlo: play out the rest of the season + conference tournaments, then let the
committee model pick and seed the field in every simulated Selection Sunday.

Ratings drift a little in each sim (teams get better or worse), every remaining game is drawn from
the win-probability model, every conference crowns a tournament champion, and the résumé numbers
the committee model reads are updated with each result. Opponent ranks (quadrant lines) stay at
today's values: a simplification that keeps the sim fast.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from summit.cbb import model as M
from summit.cbb import ratings as R

COUNT_COLS = ["w", "l", "q1w", "q1l", "q2w", "q2l", "q3w", "q3l", "q4w", "q4l", "q1aw", "q1al",
              "rnw", "rnl", "cw", "cl"]


def _future_rows(g: pd.DataFrame, t: pd.DataFrame, hca: float, sd: float) -> pd.DataFrame:
    """Remaining D-I vs D-I games as team-perspective rows with quadrant + bubble/top-25 odds."""
    f = g[~g.done & g.home.isin(t.index) & g.away.isin(t.index)].reset_index(drop=True)
    f["k"] = np.arange(len(f))
    rows = []
    for side, opp, loc in (("home", "away", np.where(f.neutral, 0, 1)), ("away", "home", np.where(f.neutral, 0, -1))):
        rows.append(pd.DataFrame({"k": f.k, "team": f[side], "opp": f[opp], "loc": loc,
                                  "is_home": side == "home", "conf": f.conf}))
    tr = pd.concat(rows, ignore_index=True)
    tr["opp_rank"] = tr.opp.map(t.net).to_numpy()
    tr["quad"] = R.quad_of(tr.opp_rank.to_numpy(), tr["loc"].to_numpy())
    q1a = np.array(R.Q1A)[np.where(tr["loc"] == 1, 0, np.where(tr["loc"] == 0, 1, 2))]
    tr["q1a"] = tr.opp_rank.to_numpy() <= q1a
    ranked = t.sort_values("net")
    bub, top = ranked.iloc[R.BUBBLE_RANK - 1], ranked.iloc[R.TOP25_RANK - 1]
    opp = t.reindex(tr.opp)
    tempo = (opp.adjt.to_numpy() + t.adjt.mean()) / 2
    edge = hca * tr["loc"].to_numpy()
    tr["p_bub"] = R.win_prob((bub.adjem - opp.adjem.to_numpy()) * tempo / 100 + edge, sd)
    tr["p_top"] = R.win_prob((top.adjem - opp.adjem.to_numpy()) * tempo / 100 + edge, sd)
    return f, tr


def simulate(g: pd.DataFrame, t: pd.DataFrame, model: M.CommitteeModel, hca: float, sd: float,
             n_at_large: int = 44, n_play_auto: int = 12, n_play_al: int = 12,
             n_sims: int = 1000, seed: int = 7, season_progress: float = 0.35) -> dict:
    rng = np.random.default_rng(seed)
    teams = list(t.index)
    ti = {x: i for i, x in enumerate(teams)}
    n, S = len(teams), n_sims
    f, tr = _future_rows(g, t, hca, sd)

    # Rating drift over the rest of the season (points per 100 possessions).
    drift = rng.normal(0, 4.0 * np.sqrt(1 - season_progress), size=(S, n))
    em = t.adjem.to_numpy()[None, :] + drift                      # S x n
    tempo = t.adjt.to_numpy()
    hi, ai = f.home.map(ti).to_numpy(), f.away.map(ti).to_numpy()
    loc = np.where(f.neutral, 0.0, 1.0)
    mu = (em[:, hi] - em[:, ai]) * ((tempo[hi] + tempo[ai]) / 200)[None, :] + hca * loc[None, :]
    p_home = R.win_prob(mu, sd)
    home_win = rng.random(p_home.shape) < p_home                  # S x games

    # Accumulate résumé increments.
    acc = {c: np.zeros((S, n)) for c in COUNT_COLS + ["wab", "sor_raw"]}
    k = tr.k.to_numpy()
    won = np.where(tr.is_home.to_numpy()[None, :], home_win[:, k], ~home_win[:, k]).astype(float)  # S x rows
    tix = tr.team.map(ti).to_numpy()

    def add(col, mat):
        np.add.at(acc[col].T, tix, mat.T)

    lost = 1 - won
    add("w", won); add("l", lost)
    for q in (1, 2, 3, 4):
        m = (tr.quad.to_numpy() == q)[None, :]
        add(f"q{q}w", won * m); add(f"q{q}l", lost * m)
    m = tr.q1a.to_numpy()[None, :]
    add("q1aw", won * m); add("q1al", lost * m)
    m = (tr["loc"].to_numpy() <= 0)[None, :]
    add("rnw", won * m); add("rnl", lost * m)
    m = tr.conf.to_numpy().astype(bool)[None, :]
    add("cw", won * m); add("cl", lost * m)
    add("wab", won - tr.p_bub.to_numpy()[None, :])
    add("sor_raw", won - tr.p_top.to_numpy()[None, :])

    # Conference tournaments: top 8 by simulated conference record, neutral site bracket.
    ranked = t.sort_values("net")
    bub, top = ranked.iloc[R.BUBBLE_RANK - 1], ranked.iloc[R.TOP25_RANK - 1]
    champ = {}
    conf_wins = t.cw.to_numpy()[None, :] + acc["cw"]
    conf_pct = conf_wins / np.maximum(conf_wins + t.cl.to_numpy()[None, :] + acc["cl"], 1)
    for conf, grp in t.groupby("conf"):
        idx = np.array([ti[x] for x in grp.index])
        if len(idx) == 0:
            continue
        key = conf_pct[:, idx] + em[:, idx] / 1000           # tiebreak on strength
        order = idx[np.argsort(-key, axis=1)][:, :min(8, len(idx))]   # S x k, seed 1 first
        k_ = order.shape[1]
        bracket = [0, 7, 3, 4, 1, 6, 2, 5][:k_] if k_ == 8 else list(range(k_))
        alive = order[:, bracket]
        while alive.shape[1] > 1:
            if alive.shape[1] % 2:                            # odd count: top seed gets a bye
                alive = np.concatenate([alive, alive[:, :1]], axis=1)[:, 1:]
            a, b = alive[:, 0::2], alive[:, 1::2]
            tmp = (tempo[a] + tempo[b]) / 200
            ea, eb = np.take_along_axis(em, a, 1), np.take_along_axis(em, b, 1)
            pa = R.win_prob((ea - eb) * tmp, sd)
            aw = rng.random(pa.shape) < pa
            w_ = np.where(aw, a, b)
            l_ = np.where(aw, b, a)
            # résumé credit for conference tournament games (neutral site)
            for side, opp_, res in ((w_, l_, 1.0), (l_, w_, 0.0)):
                opp_rank = t.net.to_numpy()[opp_]
                q = R.quad_of(opp_rank.ravel(), np.zeros(opp_rank.size)).reshape(opp_rank.shape)
                oem = t.adjem.to_numpy()[opp_]
                otm = (tempo[opp_] + t.adjt.mean()) / 2
                pb = R.win_prob((bub.adjem - oem) * otm / 100, sd)
                pt = R.win_prob((top.adjem - oem) * otm / 100, sd)
                rows_ = np.repeat(np.arange(S)[:, None], side.shape[1], 1)
                np.add.at(acc["w" if res else "l"], (rows_, side), 1)
                np.add.at(acc["rnw" if res else "rnl"], (rows_, side), 1)
                for qq in (1, 2, 3, 4):
                    np.add.at(acc[f"q{qq}{'w' if res else 'l'}"], (rows_, side), (q == qq).astype(float))
                np.add.at(acc["wab"], (rows_, side), res - pb)
                np.add.at(acc["sor_raw"], (rows_, side), res - pt)
            alive = w_
        champ[conf] = alive[:, 0]

    # Final résumé per sim → committee scores → field + seeds.
    base = t.copy()
    champ_mat = np.stack([champ[c] for c in sorted(champ)], axis=1)   # S x confs
    bids = np.zeros((S, n)); autos_ = np.zeros((S, n)); seeds = np.zeros((S, n), dtype=int)
    playin = np.zeros((S, n))
    sum_feats = {c: np.zeros(n) for c in COUNT_COLS + ["wab", "net", "sor_rank", "em_rank"]}
    snet_sd = t.snet.std() / t.adjem.std()
    for s in range(S):
        tt = base.copy()
        for c in COUNT_COLS + ["wab", "sor_raw"]:
            tt[c] = base[c].to_numpy() + acc[c][s]
        tt["badl"] = tt.q3l + tt.q4l
        snet = base.snet.to_numpy() + drift[s] * snet_sd
        tt["net"] = pd.Series(snet, index=teams).rank(ascending=False, method="first").astype(int)
        tt["em_rank"] = pd.Series(em[s], index=teams).rank(ascending=False, method="min").astype(int)
        tt["sor_rank"] = tt.sor_raw.rank(ascending=False, method="min").astype(int)
        sc = model.scores(tt)
        autos = {c: teams[champ_mat[s, j]] for j, c in enumerate(sorted(champ))}
        order = M.build_field(sc, autos, n_at_large)
        lines = M.seed_lines(order, set(autos.values()), n_play_auto, n_play_al)
        ix = [ti[x] for x in lines.index]
        bids[s, ix] = 1
        seeds[s, ix] = lines.seed.to_numpy()
        playin[s, ix] = lines.playin.to_numpy()
        autos_[s, [ti[x] for x in autos.values()]] = 1
        for c in sum_feats:
            sum_feats[c] += tt[c].to_numpy()

    out = pd.DataFrame(index=teams)
    out["p_bid"] = bids.mean(0)
    out["p_auto"] = autos_.mean(0)
    out["p_playin"] = playin.mean(0)
    seed_in = np.where(seeds > 0, seeds, np.nan)
    with np.errstate(all="ignore"):
        out["avg_seed"] = np.nanmean(seed_in, axis=0)
    for line in range(1, 17):
        out[f"s{line}"] = (seeds == line).mean(0)
    for c in sum_feats:
        out[f"proj_{c}"] = sum_feats[c] / S
    out["proj_w"] = (t.w.to_numpy() + acc["w"].mean(0))
    out["proj_l"] = (t.l.to_numpy() + acc["l"].mean(0))
    return {"teams": out, "champ_odds": {c: pd.Series(champ[c]).map(lambda i: teams[i]).value_counts(normalize=True)
                                         for c in champ}}
