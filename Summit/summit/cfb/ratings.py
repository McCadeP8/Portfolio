"""Ratings + résumé engine for FBS football.

Works on a normalized game table so the same code rates the live season and the five past
seasons the committee model is trained on:

  gid, date, home, away, hs, as_, neutral, conf, done      (+ optional box columns h_*/a_*)

Every non-FBS opponent is the single pseudo-team "FCS": it gets one rating like any other team.

Outputs, per team:
  power       opponent-adjusted scoring margin vs an average FBS team on a neutral field
              (blowouts capped at 28 so running up the score buys nothing)
  adjo/adjd   adjusted points scored / allowed per game
  ypp         adjusted yards per play, offense and defense (live season, from box scores)
  index       Summit Index: 60% power, 40% a wins-only (Bradley-Terry) rating. Our stand-in
              for the committee's eye: who you beat and how convincingly.
  résumé      quadrant records, wins vs the top 10/25, WAB (vs the playoff bubble team), SOR,
              SOS, non-conference SOS, road/neutral record, bad losses
"""

from __future__ import annotations

import math

import numpy as np
import pandas as pd

FCS = "FCS"
CAP = 28.0             # blowout cap for the power rating
BUBBLE_RANK = 12       # the playoff bubble team (12th-best by Summit Index) for WAB
TOP25_RANK = 25        # "a top-25 team" for Strength of Record
# Quadrant cutoffs by site (home, neutral, away) on Summit Index rank: the NCAA's basketball
# cutoffs scaled from 365 teams to ~136. Every FCS game is Quadrant 4.
QUAD = {1: (12, 18, 28), 2: (28, 37, 50), 3: (60, 75, 90)}


def _ridge(rows, cols, vals, y, n_par, lam_diag, prior=None):
    X = np.zeros((len(y), n_par))
    np.add.at(X, (rows, cols), vals)
    A = X.T @ X + np.diag(lam_diag)
    b = X.T @ y
    if prior is not None:
        b = b + lam_diag * prior
    return np.linalg.solve(A, b)


def team_games(g: pd.DataFrame) -> pd.DataFrame:
    """One row per team per finished game (FCS rows included; filter as needed)."""
    d = g[g.done]
    side = []
    for me, op, ms, os_, l in (("home", "away", "hs", "as_", 1), ("away", "home", "as_", "hs", -1)):
        side.append(pd.DataFrame({
            "gid": d.gid, "date": d.date, "team": d[me], "opp": d[op], "pf": d[ms], "pa": d[os_],
            "loc": np.where(d.neutral, 0, l), "conf": d.conf.astype(bool),
        }))
    tg = pd.concat(side, ignore_index=True)
    tg["win"] = (tg.pf > tg.pa).astype(float)
    return tg


def fit_power(g: pd.DataFrame, teams: list[str], prior: pd.Series | None = None, prior_games: float = 2.0):
    """Capped-margin ridge rating + home edge. Returns (power, adjo, adjd, hca)."""
    idx = {t: i for i, t in enumerate(teams)}
    n = len(teams)
    d = g[g.done & g.home.isin(idx) & g.away.isin(idx)]
    m = len(d)
    r = np.arange(m)
    hi, ai = d.home.map(idx).to_numpy(), d.away.map(idx).to_numpy()
    loc = np.where(d.neutral, 0.0, 1.0)
    y = np.clip((d.hs - d.as_).to_numpy(float), -CAP, CAP)
    rows = np.concatenate([r, r, r])
    cols = np.concatenate([hi, ai, np.full(m, n)])
    vals = np.concatenate([np.ones(m), -np.ones(m), loc])
    lam = np.full(n + 1, prior_games)
    lam[-1] = 1e-3
    pr = np.zeros(n + 1)
    if prior is not None:
        pr[:n] = [prior.get(t, 0.0) for t in teams]
    beta = _ridge(rows, cols, vals, y, n + 1, lam, prior=pr)
    power = pd.Series(beta[:n], index=teams)
    power -= power.drop(FCS, errors="ignore").mean()

    # points scored/allowed: pf = mu + O[team] + D[opp] + h*loc/2
    tg = team_games(d)
    tg = tg[tg.team.isin(idx) & tg.opp.isin(idx)]
    k = len(tg)
    rr = np.arange(k)
    yy = tg.pf.to_numpy(float)
    mu = yy.mean()
    rows = np.concatenate([rr, rr, rr])
    cols = np.concatenate([tg.team.map(idx).to_numpy(), tg.opp.map(idx).to_numpy() + n, np.full(k, 2 * n)])
    vals = np.concatenate([np.ones(k), np.ones(k), tg["loc"].to_numpy(float) / 2])
    lam = np.full(2 * n + 1, prior_games)
    lam[-1] = 1e-3
    b = _ridge(rows, cols, vals, yy - mu, 2 * n + 1, lam)
    fbs_mu = mu + b[:n].mean()
    adjo = pd.Series(mu + b[:n], index=teams)
    adjd = pd.Series(mu + b[n:2 * n], index=teams)
    # re-center on the FBS average so 0 = average FBS offense/defense
    adjo += fbs_mu - adjo.drop(FCS, errors="ignore").mean()
    adjd += fbs_mu - adjd.drop(FCS, errors="ignore").mean()
    return power, adjo, adjd, float(beta[n])


def fit_adjusted_stat(tg: pd.DataFrame, col: str, teams: list[str], lam_games: float = 3.0):
    """Opponent-adjusted per-game stat (offense value, defense value allowed)."""
    idx = {t: i for i, t in enumerate(teams)}
    n = len(teams)
    d = tg.dropna(subset=[col])
    d = d[d.team.isin(idx) & d.opp.isin(idx)]
    if d.empty:
        return pd.Series(np.nan, index=teams), pd.Series(np.nan, index=teams)
    k = len(d)
    rr = np.arange(k)
    y = d[col].to_numpy(float)
    mu = y.mean()
    rows = np.concatenate([rr, rr])
    cols = np.concatenate([d.team.map(idx).to_numpy(), d.opp.map(idx).to_numpy() + n])
    b = _ridge(rows, cols, np.ones(2 * k), y - mu, 2 * n, np.full(2 * n, lam_games))
    has = set(d.team)
    o = pd.Series(mu + b[:n], index=teams).where(lambda s: s.index.isin(has))
    de = pd.Series(mu + b[n:], index=teams).where(lambda s: s.index.isin(has))
    return o, de


def fit_winrating(g: pd.DataFrame, teams: list[str], lam: float = 2.0, iters: int = 60) -> pd.Series:
    """Bradley-Terry on wins only, home edge fitted (ridge-regularized Newton)."""
    idx = {t: i for i, t in enumerate(teams)}
    d = g[g.done & g.home.isin(idx) & g.away.isin(idx)]
    hi, ai = d.home.map(idx).to_numpy(), d.away.map(idx).to_numpy()
    loc = np.where(d.neutral, 0.0, 1.0)
    yw = (d.hs > d.as_).to_numpy().astype(float)
    n = len(teams)
    th = np.zeros(n + 1)
    for _ in range(iters):
        z = th[hi] - th[ai] + th[n] * loc
        p = 1 / (1 + np.exp(-z))
        res, wgt = yw - p, p * (1 - p)
        grad = np.zeros(n + 1)
        np.add.at(grad, hi, res)
        np.add.at(grad, ai, -res)
        grad[n] = (res * loc).sum()
        grad[:n] -= th[:n] / lam
        H = np.zeros((n + 1, n + 1))
        np.add.at(H, (hi, hi), wgt)
        np.add.at(H, (ai, ai), wgt)
        np.add.at(H, (hi, ai), -wgt)
        np.add.at(H, (ai, hi), -wgt)
        H[n, n] = (wgt * loc * loc).sum() + 1e-6
        np.add.at(H, (hi, np.full(len(hi), n)), wgt * loc)
        np.add.at(H, (ai, np.full(len(ai), n)), -wgt * loc)
        H[n, :n] = H[:n, n]
        H[:n, :n] += np.eye(n) / lam
        step = np.linalg.solve(H, grad)
        th += step
        if np.abs(step).max() < 1e-6:
            break
    return pd.Series(th[:n], index=teams)


def win_prob(margin, sd):
    m = np.asarray(margin, dtype=float)
    return 0.5 * (1 + np.vectorize(math.erf)(m / (sd * math.sqrt(2))))


def fit_sigma(g: pd.DataFrame, power: pd.Series, hca: float) -> float:
    d = g[g.done & g.home.isin(power.index) & g.away.isin(power.index)]
    loc = np.where(d.neutral, 0.0, 1.0)
    pred = power.reindex(d.home).to_numpy() - power.reindex(d.away).to_numpy() + hca * loc
    resid = (d.hs - d.as_).to_numpy() - pred
    return float(np.sqrt((resid ** 2).mean()) * 1.05)


def quad_of(rank: np.ndarray, loc: np.ndarray) -> np.ndarray:
    col = np.where(loc == 1, 0, np.where(loc == 0, 1, 2))
    q = np.full(len(rank), 4)
    for k in (3, 2, 1):
        q = np.where(rank <= np.array(QUAD[k])[col], k, q)
    return q


def box_stats(g: pd.DataFrame, teams: list[str]) -> pd.DataFrame:
    """Raw + opponent-adjusted box-score stats (live season only; NaN without box columns)."""
    need = {"h_yds", "h_plays", "a_yds", "a_plays"}
    if not need <= set(g.columns):
        return pd.DataFrame(index=teams)
    d = g[g.done].dropna(subset=["h_yds", "a_yds"])
    side = []
    for me, op, who, opp in (("h", "a", "home", "away"), ("a", "h", "away", "home")):
        side.append(pd.DataFrame({
            "team": d[who], "opp": d[opp],
            "yds": d[f"{me}_yds"], "plays": d[f"{me}_plays"], "o_yds": d[f"{op}_yds"], "o_plays": d[f"{op}_plays"],
            "pyds": d[f"{me}_pyds"], "patt": d[f"{me}_patt"], "ryds": d[f"{me}_ryds"], "ratt": d[f"{me}_ratt"],
            "o_pyds": d[f"{op}_pyds"], "o_patt": d[f"{op}_patt"], "o_ryds": d[f"{op}_ryds"], "o_ratt": d[f"{op}_ratt"],
            "c3": d[f"{me}_c3"], "a3": d[f"{me}_a3"], "o_c3": d[f"{op}_c3"], "o_a3": d[f"{op}_a3"],
            "to": d[f"{me}_to"], "o_to": d[f"{op}_to"], "pen": d[f"{me}_pen"], "top": d[f"{me}_top"],
        }))
    tg = pd.concat(side, ignore_index=True)
    tg["ypp"] = tg.yds / tg.plays.replace(0, np.nan)
    tg["o_ypp"] = tg.o_yds / tg.o_plays.replace(0, np.nan)
    o, de = fit_adjusted_stat(tg, "ypp", teams)
    s = tg.groupby("team").sum(numeric_only=True)
    n = tg.groupby("team").size()
    out = pd.DataFrame({
        "ypp": s.yds / s.plays, "d_ypp": s.o_yds / s.o_plays,
        "ypa": s.pyds / s.patt, "d_ypa": s.o_pyds / s.o_patt,
        "ypr": s.ryds / s.ratt, "d_ypr": s.o_ryds / s.o_ratt,
        "third": s.c3 / s.a3, "d_third": s.o_c3 / s.o_a3,
        "tomargin": (s.o_to - s.to) / n, "pen": s.pen / n, "top": s.top / n / 60,
        "pass_rate": s.patt / (s.patt + s.ratt),
    }).reindex(teams)
    out["adj_ypp"], out["adj_dypp"] = o, de
    return out


def resume(g: pd.DataFrame, power: pd.Series, index: pd.Series, hca: float, sd: float,
           conf_of: dict[str, str], champs: set[str]) -> tuple[pd.DataFrame, pd.DataFrame]:
    fbs = [t for t in power.index if t != FCS]
    rank = index.reindex(fbs).rank(ascending=False, method="first").astype(int)
    tg = team_games(g)
    tg = tg[tg.team.isin(fbs)].copy()
    tg["opp_rank"] = tg.opp.map(rank).fillna(999).astype(int).to_numpy()
    tg["quad"] = quad_of(tg.opp_rank.to_numpy(), tg["loc"].to_numpy())

    order = rank.sort_values().index
    bubble, top25 = power[order[BUBBLE_RANK - 1]], power[order[TOP25_RANK - 1]]
    opp_pw = power.reindex(tg.opp).fillna(power.get(FCS, -30)).to_numpy()
    edge = hca * tg["loc"].to_numpy()
    tg["p_bubble"] = win_prob(bubble - opp_pw + edge, sd)
    tg["p_top25"] = win_prob(top25 - opp_pw + edge, sd)
    tg["wab"] = tg.win - tg.p_bubble
    tg["sor"] = tg.win - tg.p_top25

    grp = tg.groupby("team")
    out = pd.DataFrame(index=pd.Index(fbs, name="team"))
    out["w"] = grp.win.sum()
    out["l"] = grp.win.count() - out.w

    def wl(mask, a, b):
        s = tg[mask].groupby("team").win
        out[a], out[b] = s.sum(), s.count() - s.sum()

    for q in (1, 2, 3, 4):
        wl(tg.quad == q, f"q{q}w", f"q{q}l")
    wl(tg.opp_rank <= 10, "t10w", "t10l")
    wl(tg.opp_rank <= 25, "t25w", "t25l")
    wl(tg["loc"] <= 0, "rnw", "rnl")
    wl(tg.conf, "cw", "cl")
    wl(tg.opp == FCS, "fcsw", "fcsl")
    out["wab"] = grp.wab.sum()
    out["sor_raw"] = grp.sor.sum()
    out["sos"] = grp.apply(lambda d: power.reindex(d.opp).fillna(power.get(FCS, -30)).mean(), include_groups=False)
    nc = tg[~tg.conf]
    out["ncsos"] = nc.groupby("team").apply(lambda d: power.reindex(d.opp).fillna(power.get(FCS, -30)).mean(), include_groups=False)
    out = out.fillna({c: 0 for c in out.columns if c not in ("sos", "ncsos")})
    out["sos"] = out.sos.fillna(0.0)
    out["ncsos"] = out.ncsos.fillna(out.sos)
    out["badl"] = out.q3l + out.q4l
    out["idx"] = rank
    out["pow_rank"] = power.reindex(fbs).rank(ascending=False, method="min").astype(int)
    out["wab_rank"] = out.wab.rank(ascending=False, method="min").astype(int)
    out["sor_rank"] = out.sor_raw.rank(ascending=False, method="min").astype(int)
    out["sos_rank"] = out.sos.rank(ascending=False, method="min").astype(int)
    out["ncsos_rank"] = out.ncsos.rank(ascending=False, method="min").astype(int)
    ints = ["w", "l", "q1w", "q1l", "q2w", "q2l", "q3w", "q3l", "q4w", "q4l", "t10w", "t10l", "t25w", "t25l",
            "rnw", "rnl", "cw", "cl", "fcsw", "fcsl", "badl"]
    out[ints] = out[ints].astype(int)
    out["conf"] = [conf_of.get(t) for t in out.index]
    out["champ"] = out.index.isin(champs).astype(int)
    return out, tg


def rate(g: pd.DataFrame, teams: list[str], conf_of: dict[str, str], champs: set[str],
         prior: pd.Series | None = None) -> dict:
    allt = list(teams) + ([FCS] if FCS not in teams else [])
    power, adjo, adjd, hca = fit_power(g, allt, prior=prior)
    win = fit_winrating(g, allt)
    sd = fit_sigma(g, power, hca)
    fbs = [t for t in allt if t != FCS]
    z = lambda s: (s - s.mean()) / s.std()
    index = (0.6 * z(power.reindex(fbs)) + 0.4 * z(win.reindex(fbs))).rename("index")
    res, log = resume(g, power, index, hca, sd, conf_of, champs)
    t = res.join(pd.DataFrame({"power": power, "adjo": adjo, "adjd": adjd, "winrating": win, "index": index}).reindex(fbs))
    t = t.join(box_stats(g, fbs))
    conf_pw = t.groupby("conf").power.mean()
    t["conf_pw"] = t.conf.map(conf_pw)
    # an independent's "conference" is its schedule
    t.loc[t.conf == "Ind", "conf_pw"] = t.loc[t.conf == "Ind", "sos"]
    return {"teams": t, "log": log, "hca": hca, "sd": sd, "fcs": float(power.get(FCS, -30))}
