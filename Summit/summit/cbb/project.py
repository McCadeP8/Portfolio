"""Monte Carlo: play out the rest of the season + conference tournaments, then let the
committee model pick and seed the field in every simulated Selection Sunday.

Ratings move with results. The remaining schedule is played day by day, and after every simulated
game both teams' ratings are updated the way a rating system would update them (a Kalman step: a
team that loses its next ten games is a worse team by game eleven). On top of that, every team's
true level wanders a little each day, so games further out are less certain than tomorrow's. The
conference tournaments use each conference's real bracket (see conferences.py) and the ratings
each team carries out of its own simulated regular season.

Opponent ranks (quadrant lines) stay at today's values: a simplification that keeps the sim fast.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from summit.stakes import game_stakes
from summit.cbb import conferences as C
from summit.cbb import model as M
from summit.cbb import ratings as R

COUNT_COLS = ["w", "l", "q1w", "q1l", "q2w", "q2l", "q3w", "q3l", "q4w", "q4l", "q1aw", "q1al",
              "rnw", "rnl", "cw", "cl"]

# Rating dynamics (points per 100 possessions).
PRIOR_GAMES = 6.0        # today's uncertainty: var = PRIOR_VAR / (PRIOR_GAMES + games played)
PRIOR_VAR = 160.0
DAILY_VAR = 0.045        # true-level random walk: about 2 points of drift over a full season


def _future_rows(g: pd.DataFrame, t: pd.DataFrame, hca: float, sd: float) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Remaining D-I vs D-I games as team-perspective rows with quadrant + bubble/top-25 odds."""
    f = g[~g.done & g.home.isin(t.index) & g.away.isin(t.index)].sort_values("day").reset_index(drop=True)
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


def play_season(f: pd.DataFrame, em0: np.ndarray, tempo: np.ndarray, gp: np.ndarray, hca: float, sd: float,
                S: int, rng: np.random.Generator) -> tuple[np.ndarray, np.ndarray]:
    """Play the remaining games day by day with rating updates. Returns (home_win S x games, em S x n at the end)."""
    n = len(em0)
    em = np.repeat(em0[None, :], S, axis=0)
    var = PRIOR_VAR / (PRIOR_GAMES + gp)                         # n, same in every sim (depends on schedule only)
    hi, ai = f.home.to_numpy(), f.away.to_numpy()
    loc = np.where(f.neutral.to_numpy(), 0.0, 1.0)
    home_win = np.zeros((S, len(f)), dtype=bool)
    days = f.day.to_numpy()
    last = days.min() if len(days) else 0
    for d in np.unique(days):
        step = max(int(d - last), 0)
        last = d
        if step:
            em += rng.normal(0, np.sqrt(DAILY_VAR * step), size=(S, n))
            var = var + DAILY_VAR * step
        ix = np.flatnonzero(days == d)
        h, a = hi[ix], ai[ix]
        poss = (tempo[h] + tempo[a]) / 200                       # points per rating point
        mu = (em[:, h] - em[:, a]) * poss[None, :] + hca * loc[ix][None, :]
        margin = mu + rng.normal(0, sd, size=mu.shape)
        home_win[:, ix] = margin > 0
        # Kalman step on the rating difference, observed with noise sd/poss (per 100 possessions).
        obs_var = (sd / poss) ** 2
        resid = (margin - mu) / poss[None, :]
        kh = var[h] / (var[h] + var[a] + obs_var)
        ka = var[a] / (var[h] + var[a] + obs_var)
        np.add.at(em.T, h, (kh[None, :] * resid).T)
        np.add.at(em.T, a, (-ka[None, :] * resid).T)
        np.subtract.at(var, h, kh * var[h])
        np.subtract.at(var, a, ka * var[a])
        var = np.maximum(var, 1.0)
    return home_win, em


def _play_fixed(order: np.ndarray, f: dict, em: np.ndarray, tempo: np.ndarray, hca: float, sd: float,
                rng: np.random.Generator):
    """A fixed bracket, played straight off its slot structure (C.rounds_of): same returns as play_conference."""
    S, k = order.shape
    n = f["n"]
    rows = np.arange(S)[:, None]
    played = []
    at: dict[int, np.ndarray] = {}   # slot -> seed currently holding it (S,)
    rs = C.rounds_of(f)
    entry = np.zeros(n + 1, dtype=int)
    last = np.zeros((S, n), dtype=int)       # last round index each seed was still alive in (byes included)
    for r, rd in enumerate(rs):
        if rd.get("reseed"):
            held = np.sort(np.stack(list(at.values()), 1), axis=1)
            at = {j + 1: held[:, j] for j in range(held.shape[1])}
        for x in rd["enter"]:
            at[x] = np.full(S, x)
            entry[x] = r
        for v in at.values():
            last[np.arange(S), v - 1] = r
        a_sd = np.stack([at[a] for a, _ in rd["games"]], 1)
        b_sd = np.stack([at[b] for _, b in rd["games"]], 1)
        ta = np.take_along_axis(order, a_sd - 1, 1)
        tb = np.take_along_axis(order, b_sd - 1, 1)
        edge = np.where(a_sd < b_sd, hca, -hca) if r < f["campus"] else np.zeros(a_sd.shape)
        mu = (em[rows, ta] - em[rows, tb]) * (tempo[ta] + tempo[tb]) / 200 + edge
        aw = rng.random(mu.shape) < R.win_prob(mu, sd)
        w_sd = np.where(aw, a_sd, b_sd)
        played.append((np.where(aw, ta, tb), np.where(aw, tb, ta), np.where(aw, edge, -edge)))
        for j, (a, b) in enumerate(rd["games"]):
            at.pop(a); at.pop(b)
            at[min(a, b)] = w_sd[:, j]
    (champ_seed,) = at.values()
    last[np.arange(S), champ_seed - 1] = len(rs)
    # "wins" here = rounds advanced past the entry round (a reseed bye counts), which is what reach needs
    wins = (last - entry[1:][None, :]).astype(float)
    champ = order[np.arange(S), champ_seed - 1]
    return champ, wins, played


def play_conference(order: np.ndarray, f: dict, em: np.ndarray, tempo: np.ndarray, hca: float, sd: float,
                    rng: np.random.Generator):
    """One conference tournament in every sim. order: S x k team indexes by seed (best first).

    Returns (champion S, wins S x k by seed position, games list of (winner S x m, loser S x m, home_edge S x m)).
    """
    S, k = order.shape
    if not f["reseed"]:
        return _play_fixed(order, f, em, tempo, hca, sd, rng)
    tiers, reseed, campus = f["tiers"], f["reseed"], f["campus"]
    n = sum(tiers)
    seed_no = np.arange(1, n + 1)
    alive_lab = np.zeros((S, 0), dtype=int)       # bracket slot (fixed) or actual seed (reseed)
    alive_seed = np.zeros((S, 0), dtype=int)
    hi = n
    i = 0
    wins = np.zeros((S, n))
    played = []
    rows = np.arange(S)[:, None]
    while i < len(tiers) or alive_lab.shape[1] > 1:
        if i < len(tiers):
            ent = seed_no[hi - tiers[i]:hi]
            hi -= tiers[i]
            ent_m = np.repeat(ent[None, :], S, axis=0)
            lab = np.concatenate([alive_lab, ent_m], axis=1)
            sd_ = np.concatenate([alive_seed, ent_m], axis=1)
        else:
            lab, sd_ = alive_lab, alive_seed
        srt = np.argsort(lab, axis=1, kind="stable")
        lab = np.take_along_axis(lab, srt, 1)
        sd_ = np.take_along_axis(sd_, srt, 1)
        m = lab.shape[1]
        a_lab, b_lab = lab[:, : m // 2], lab[:, ::-1][:, : m // 2]
        a_sd, b_sd = sd_[:, : m // 2], sd_[:, ::-1][:, : m // 2]
        ta = np.take_along_axis(order, a_sd - 1, 1)
        tb = np.take_along_axis(order, b_sd - 1, 1)
        edge = np.where(a_sd < b_sd, hca, -hca) if i < campus else np.zeros_like(a_sd, dtype=float)
        mu = (em[rows, ta] - em[rows, tb]) * (tempo[ta] + tempo[tb]) / 200 + edge
        aw = rng.random(mu.shape) < R.win_prob(mu, sd)
        w_sd = np.where(aw, a_sd, b_sd)
        np.add.at(wins, (np.repeat(rows, w_sd.shape[1], 1), w_sd - 1), 1)
        win_t, lose_t = np.where(aw, ta, tb), np.where(aw, tb, ta)
        played.append((win_t, lose_t, np.where(aw, edge, -edge)))
        alive_lab = w_sd if reseed else np.minimum(a_lab, b_lab)   # fixed bracket: winner keeps the better slot
        alive_seed = w_sd
        i += 1
    champ = np.take_along_axis(order, alive_seed[:, :1] - 1, 1)[:, 0]
    return champ, wins, played


def simulate(g: pd.DataFrame, t: pd.DataFrame, model: M.CommitteeModel, hca: float, sd: float,
             n_at_large: int = 44, n_play_auto: int = 12, n_play_al: int = 12,
             n_sims: int = 1000, seed: int = 7) -> dict:
    rng = np.random.default_rng(seed)
    teams = list(t.index)
    ti = {x: i for i, x in enumerate(teams)}
    n, S = len(teams), n_sims
    f, tr = _future_rows(g, t, hca, sd)
    tempo = t.adjt.to_numpy()
    em0 = t.adjem.to_numpy()
    gp = (t.w + t.l).to_numpy().astype(float)

    fi = f.assign(home=f.home.map(ti), away=f.away.map(ti))
    home_win, em = play_season(fi, em0, tempo, gp, hca, sd, S, rng)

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

    # Conference standings → tournament seeds (conference win %, ties broken by rating) → real brackets.
    ranked = t.sort_values("net")
    bub, top = ranked.iloc[R.BUBBLE_RANK - 1], ranked.iloc[R.TOP25_RANK - 1]
    conf_w = t.cw.to_numpy()[None, :] + acc["cw"]
    conf_l = t.cl.to_numpy()[None, :] + acc["cl"]
    conf_pct = conf_w / np.maximum(conf_w + conf_l, 1)
    champ: dict[str, np.ndarray] = {}
    conf_out: dict[str, dict] = {}
    tourney_wins = np.zeros((S, n))
    tseed = np.zeros((S, n), dtype=int)
    first = np.zeros((S, n))                                       # shares of first place
    for conf, grp in t.groupby("conf"):
        idx = np.array([ti[x] for x in grp.index])
        f_ = C.fmt(conf, len(idx))
        key = conf_pct[:, idx] + (em[:, idx] - em[:, idx].mean()) / 1000 + rng.random((S, len(idx))) * 1e-6
        order = idx[np.argsort(-key, axis=1)]                        # S x members, best first
        best = conf_pct[:, idx].max(1, keepdims=True)
        first[:, idx] = (conf_pct[:, idx] >= best - 1e-9) / (conf_pct[:, idx] >= best - 1e-9).sum(1, keepdims=True)
        np.put_along_axis(tseed, order, np.arange(1, len(idx) + 1)[None, :].repeat(S, 0), 1)
        ch, wins, played = play_conference(order[:, : f_["n"]], f_, em, tempo, hca, sd, rng)
        champ[conf] = ch
        np.add.at(tourney_wins, (np.arange(S)[:, None].repeat(f_["n"], 1), order[:, : f_["n"]]), wins)
        conf_out[conf] = f_
        # résumé credit for conference tournament games
        for win_t, lose_t, edge in played:
            for side, opp_, res, e in ((win_t, lose_t, 1.0, edge), (lose_t, win_t, 0.0, -edge)):
                opp_rank = t.net.to_numpy()[opp_]
                locv = np.sign(e).ravel()
                q = R.quad_of(opp_rank.ravel(), locv).reshape(opp_rank.shape)
                oem = t.adjem.to_numpy()[opp_]
                otm = (tempo[opp_] + t.adjt.mean()) / 2
                pb = R.win_prob((bub.adjem - oem) * otm / 100 + e, sd)
                pt = R.win_prob((top.adjem - oem) * otm / 100 + e, sd)
                rows_ = np.repeat(np.arange(S)[:, None], side.shape[1], 1)
                r = "w" if res else "l"
                np.add.at(acc[r], (rows_, side), 1)
                np.add.at(acc["rn" + r], (rows_, side), (e <= 0).astype(float))
                for qq in (1, 2, 3, 4):
                    np.add.at(acc[f"q{qq}{r}"], (rows_, side), (q == qq).astype(float))
                np.add.at(acc["wab"], (rows_, side), res - pb)
                np.add.at(acc["sor_raw"], (rows_, side), res - pt)

    # Final résumé per sim → committee scores → field + seeds.
    base = t.copy()
    confs = sorted(champ)
    champ_mat = np.stack([champ[c] for c in confs], axis=1)   # S x confs
    bids = np.zeros((S, n)); autos_ = np.zeros((S, n)); seeds = np.zeros((S, n), dtype=int)
    playin = np.zeros((S, n))
    sum_feats = {c: np.zeros(n) for c in COUNT_COLS + ["wab", "net", "sor_rank", "em_rank"]}
    snet_sd = t.snet.std() / t.adjem.std()
    for s in range(S):
        tt = base.copy()
        for c in COUNT_COLS + ["wab", "sor_raw"]:
            tt[c] = base[c].to_numpy() + acc[c][s]
        tt["badl"] = tt.q3l + tt.q4l
        snet = base.snet.to_numpy() + (em[s] - em0) * snet_sd
        tt["net"] = pd.Series(snet, index=teams).rank(ascending=False, method="first").astype(int)
        tt["em_rank"] = pd.Series(em[s], index=teams).rank(ascending=False, method="min").astype(int)
        tt["sor_rank"] = tt.sor_raw.rank(ascending=False, method="min").astype(int)
        sc = model.scores(tt)
        # the committee may not see it the way the model does: noisy selection, calibrated on past brackets
        sc["sel"] = sc.sel + M.COMMITTEE_NOISE * rng.gumbel(size=n)
        autos = {c: teams[champ_mat[s, j]] for j, c in enumerate(confs)}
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
    # conference outlook
    out["conf_pw"] = conf_w.mean(0)
    out["conf_pl"] = conf_l.mean(0)
    out["conf_first"] = first.mean(0)
    out["conf_top"] = (tseed == 1).mean(0)
    out["conf_avg_seed"] = tseed.mean(0)
    out["em_end"] = em.mean(0)
    out["em_end_sd"] = em.std(0)
    seed_dist = {teams[i]: np.bincount(tseed[:, i], minlength=19)[1:].astype(float) / S for i in range(n)}
    reach = {}
    for conf, f_ in conf_out.items():
        nr = len(C.rounds_of(f_))
        for x in t.index[t.conf == conf]:
            i = ti[x]
            qual = (tseed[:, i] >= 1) & (tseed[:, i] <= f_["n"])
            # entry round of each seed, then rounds reached = entry + wins
            ent_round = {}
            for r_, rd in enumerate(C.rounds_of(f_)):
                for sd_ in rd["enter"]:
                    ent_round[sd_] = r_
            entry = np.array([ent_round.get(int(v), nr) for v in tseed[:, i]])
            last_round = np.where(qual, entry + tourney_wins[:, i], -1)      # index of the last round played (nr = champion)
            reach[x] = [float(((last_round >= r_) & qual).mean()) for r_ in range(nr + 1)]
    stakes = game_stakes(f, home_win, ti, t.conf.to_numpy(), {"bid": bids, "first": first},
                         {"seed": seeds}, {c: champ[c] for c in champ})
    return {"teams": out, "champ_odds": {c: pd.Series(champ[c]).map(lambda i: teams[i]).value_counts(normalize=True)
                                         for c in champ},
            "formats": conf_out, "seed_dist": seed_dist, "reach": reach, "stakes": stakes}

