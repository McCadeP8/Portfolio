"""Ratings + résumé engine for men's college basketball.

Works on a *normalized* game table so the same code rates the live ESPN season and the
historical Kaggle seasons the seeding model is trained on:

  gid, day, home, away, hs, as_, neutral, conf, done
  h_fga, h_orb, h_tov, h_fta, a_fga, a_orb, a_tov, a_fta      (box, may be NaN)

`home`/`away` are just the two sides for neutral games. Only games between two D-I teams
belong in here (the NET ignores the rest; the caller keeps those for display records).

Outputs, per team:
  efficiency  adjo, adjd, adjem (points per 100 possessions vs an average D-I team), adjt (tempo)
  four factors (offense + defense): efg, tov%, orb%, ftr, 3PA rate
  snet        Summit NET: 70% efficiency, 30% win/loss strength (stand-in for the NCAA NET)
  résumé      quadrant records, WAB, SOR, SOS, NC SOS, road/neutral record, bad losses
"""

from __future__ import annotations

import math

import numpy as np
import pandas as pd

HCA_EFF = 3.4          # home edge, points per 100 possessions (refit each run, this is the prior)
MARGIN_SD = 10.8       # single-game margin noise (points). Refit from residuals in fit_sigma().
BUBBLE_RANK = 50       # "bubble team" for WAB: the 50th-best team by Summit NET
TOP25_RANK = 25        # "top-25 team" for Strength of Record

# NET quadrant cutoffs by site: (home, neutral, away) upper NET rank of each quadrant.
QUAD = {1: (30, 50, 75), 2: (75, 100, 135), 3: (160, 200, 240)}
Q1A = (15, 25, 40)


def possessions(fga, orb, tov, fta):
    return fga - orb + tov + 0.475 * fta


# --------------------------------------------------------------------------- linear solves


def _ridge(rows, cols, vals, y, n_par, lam_diag, w=None, prior=None):
    """Weighted ridge least squares via normal equations (n_par is small: ~2*365)."""
    w = np.ones(len(y)) if w is None else w
    X = np.zeros((len(y), n_par))
    np.add.at(X, (rows, cols), vals)
    A = X.T @ (X * w[:, None]) + np.diag(lam_diag)
    b = X.T @ (w * y)
    if prior is not None:
        b = b + lam_diag * prior
    return np.linalg.solve(A, b)


def _team_games(g: pd.DataFrame) -> pd.DataFrame:
    """One row per team per finished game, from that team's point of view."""
    d = g[g.done].copy()
    h = pd.DataFrame({
        "gid": d.gid, "day": d.day, "team": d.home, "opp": d.away, "pf": d.hs, "pa": d.as_,
        "loc": np.where(d.neutral, 0, 1), "conf": d.conf,
        "fga": d.h_fga, "orb": d.h_orb, "tov": d.h_tov, "fta": d.h_fta,
        "o_fga": d.a_fga, "o_orb": d.a_orb, "o_tov": d.a_tov, "o_fta": d.a_fta,
    })
    a = pd.DataFrame({
        "gid": d.gid, "day": d.day, "team": d.away, "opp": d.home, "pf": d.as_, "pa": d.hs,
        "loc": np.where(d.neutral, 0, -1), "conf": d.conf,
        "fga": d.a_fga, "orb": d.a_orb, "tov": d.a_tov, "fta": d.a_fta,
        "o_fga": d.h_fga, "o_orb": d.h_orb, "o_tov": d.h_tov, "o_fta": d.h_fta,
    })
    tg = pd.concat([h, a], ignore_index=True)
    p1 = possessions(tg.fga, tg.orb, tg.tov, tg.fta)
    p2 = possessions(tg.o_fga, tg.o_orb, tg.o_tov, tg.o_fta)
    poss = (p1 + p2) / 2
    # No box score: assume an average-tempo game so the result still counts.
    tg["poss"] = poss.where(poss > 40, 68.0).fillna(68.0)
    tg["win"] = (tg.pf > tg.pa).astype(float)
    return tg


# --------------------------------------------------------------------------- efficiency


def fit_efficiency(g: pd.DataFrame, teams: list[str], prior: pd.DataFrame | None = None,
                   prior_games: float = 4.0) -> pd.DataFrame:
    """Opponent-adjusted offense/defense per 100 possessions + adjusted tempo.

    `prior` (optional, index team, columns adjo/adjd/adjt as deviations from average) pulls
    early-season ratings toward last season; its pull is worth `prior_games` games.
    """
    idx = {t: i for i, t in enumerate(teams)}
    n = len(teams)
    tg = _team_games(g)
    tg = tg[tg.team.isin(idx) & tg.opp.isin(idx)]
    y = 100 * tg.pf.to_numpy() / tg.poss.to_numpy()
    mu = y.mean()
    m = len(tg)
    r = np.arange(m)
    off = tg.team.map(idx).to_numpy()
    de = tg.opp.map(idx).to_numpy() + n
    # params: O[0..n), D[n..2n), hca[2n]
    rows = np.concatenate([r, r, r])
    cols = np.concatenate([off, de, np.full(m, 2 * n)])
    vals = np.concatenate([np.ones(m), np.ones(m), tg["loc"].to_numpy().astype(float)])
    lam = np.full(2 * n + 1, prior_games)
    lam[-1] = 1e-3
    pr = np.zeros(2 * n + 1)
    if prior is not None:
        pr[:n] = [prior.adjo.get(t, 0.0) for t in teams]
        pr[n:2 * n] = [prior.adjd.get(t, 0.0) for t in teams]
    beta = _ridge(rows, cols, vals, y - mu, 2 * n + 1, lam, prior=pr)
    adjo, adjd = mu + beta[:n], mu + beta[n:2 * n]

    # Tempo: poss = mu_t + T[a] + T[b]
    t_y = tg.poss.to_numpy()
    mt = t_y.mean()
    rows_t = np.concatenate([r, r])
    cols_t = np.concatenate([tg.team.map(idx).to_numpy(), tg.opp.map(idx).to_numpy()])
    lam_t = np.full(n, prior_games)
    pr_t = np.zeros(n) if prior is None else np.array([prior.adjt.get(t, 0.0) for t in teams])
    bt = _ridge(rows_t, cols_t, np.ones(2 * m), t_y - mt, n, lam_t, prior=pr_t)

    out = pd.DataFrame({"team": teams, "adjo": adjo, "adjd": adjd, "adjem": adjo - adjd,
                        "adjt": mt + bt}).set_index("team")
    out.attrs["hca_eff"] = float(beta[-1])
    out.attrs["mu"] = float(mu)
    return out


def fit_winrating(g: pd.DataFrame, teams: list[str], lam: float = 3.0, iters: int = 60) -> pd.Series:
    """Bradley-Terry on wins only (margin ignored), home edge fitted. Newton steps with ridge."""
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
        res = yw - p
        wgt = p * (1 - p)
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
    return pd.Series(th[:n], index=teams, name="winrating")


def four_factors(g: pd.DataFrame) -> pd.DataFrame:
    tg = _team_games(g).dropna(subset=["fga", "o_fga"])
    box = g[g.done]
    # made shots aren't in the normalized table: they ride along as optional columns
    cols = {"h_fgm", "h_fg3m", "h_fg3a", "h_drb", "a_fgm", "a_fg3m", "a_fg3a", "a_drb"}
    if not cols <= set(box.columns):
        return pd.DataFrame()
    side = []
    for me, op, who in (("h", "a", "home"), ("a", "h", "away")):
        side.append(pd.DataFrame({
            "team": box[who], "fga": box[f"{me}_fga"], "fgm": box[f"{me}_fgm"], "fg3m": box[f"{me}_fg3m"],
            "fg3a": box[f"{me}_fg3a"], "fta": box[f"{me}_fta"], "orb": box[f"{me}_orb"], "tov": box[f"{me}_tov"],
            "drb": box[f"{me}_drb"],
            "o_fga": box[f"{op}_fga"], "o_fgm": box[f"{op}_fgm"], "o_fg3m": box[f"{op}_fg3m"],
            "o_fg3a": box[f"{op}_fg3a"], "o_fta": box[f"{op}_fta"], "o_orb": box[f"{op}_orb"],
            "o_tov": box[f"{op}_tov"], "o_drb": box[f"{op}_drb"],
        }))
    s = pd.concat(side).dropna().groupby("team").sum()
    poss = possessions(s.fga, s.orb, s.tov, s.fta)
    oposs = possessions(s.o_fga, s.o_orb, s.o_tov, s.o_fta)
    return pd.DataFrame({
        "efg": (s.fgm + 0.5 * s.fg3m) / s.fga, "tovr": s.tov / poss,
        "orbr": s.orb / (s.orb + s.o_drb), "ftr": s.fta / s.fga, "par3": s.fg3a / s.fga,
        "d_efg": (s.o_fgm + 0.5 * s.o_fg3m) / s.o_fga, "d_tovr": s.o_tov / oposs,
        "d_orbr": s.o_orb / (s.o_orb + s.drb), "d_ftr": s.o_fta / s.o_fga, "d_par3": s.o_fg3a / s.o_fga,
    })


# --------------------------------------------------------------------------- win probability


def margin_pred(r: pd.DataFrame, home: np.ndarray, away: np.ndarray, loc: np.ndarray, hca_pts: float):
    """Expected margin (points) of `home` over `away`; loc = 1 true home, 0 neutral."""
    em = r.adjem
    tempo = (r.adjt.reindex(home).to_numpy() + r.adjt.reindex(away).to_numpy()) / 2
    return (em.reindex(home).to_numpy() - em.reindex(away).to_numpy()) * tempo / 100 + hca_pts * loc


def win_prob(margin, sd=MARGIN_SD):
    from math import erf
    m = np.asarray(margin, dtype=float)
    return 0.5 * (1 + np.vectorize(erf)(m / (sd * math.sqrt(2))))


def fit_sigma(g: pd.DataFrame, r: pd.DataFrame) -> tuple[float, float]:
    d = g[g.done & g.home.isin(r.index) & g.away.isin(r.index)]
    loc = np.where(d.neutral, 0.0, 1.0)
    base = margin_pred(r, d.home.to_numpy(), d.away.to_numpy(), loc * 0, 0)
    actual = (d.hs - d.as_).to_numpy()
    hca = float(((actual - base) * loc).sum() / max(loc.sum(), 1))
    resid = actual - base - hca * loc
    # in-sample residuals understate out-of-sample noise; inflate a little
    return hca, float(np.sqrt((resid ** 2).mean()) * 1.08)


# --------------------------------------------------------------------------- Summit NET + résumé


def summit_net(eff: pd.DataFrame, win: pd.Series) -> pd.Series:
    z = lambda s: (s - s.mean()) / s.std()
    return (0.7 * z(eff.adjem) + 0.3 * z(win.reindex(eff.index))).rename("snet")


def quad_of(rank: np.ndarray, loc: np.ndarray) -> np.ndarray:
    """loc: 1 home, 0 neutral, -1 away (from the team's point of view)."""
    col = np.where(loc == 1, 0, np.where(loc == 0, 1, 2))
    q = np.full(len(rank), 4)
    for k in (3, 2, 1):
        cut = np.array(QUAD[k])[col]
        q = np.where(rank <= cut, k, q)
    return q


def resume(g: pd.DataFrame, eff: pd.DataFrame, snet: pd.Series, hca_pts: float, sd: float,
           conf_of: dict[str, str]) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Team-sheet numbers for every rated team + the per-game log (with quadrant + WAB credit)."""
    rank = snet.rank(ascending=False, method="first").astype(int)
    tg = _team_games(g)
    tg = tg[tg.team.isin(eff.index) & tg.opp.isin(eff.index)].copy()
    tg["opp_rank"] = tg.opp.map(rank).to_numpy()
    tg["quad"] = quad_of(tg.opp_rank.to_numpy(), tg["loc"].to_numpy())
    q1a = np.array(Q1A)[np.where(tg["loc"] == 1, 0, np.where(tg["loc"] == 0, 1, 2))]
    tg["q1a"] = tg.opp_rank.to_numpy() <= q1a

    ranked = eff.loc[rank.sort_values().index]
    bubble, top25 = ranked.iloc[BUBBLE_RANK - 1], ranked.iloc[TOP25_RANK - 1]
    opp = eff.reindex(tg.opp)
    tempo = (opp.adjt.to_numpy() + eff.adjt.mean()) / 2
    edge = hca_pts * tg["loc"].to_numpy()  # bubble team gets the same venue as the real team

    def p_beat(base):
        return win_prob((base.adjem - opp.adjem.to_numpy()) * tempo / 100 + edge, sd)

    tg["p_bubble"] = p_beat(bubble)
    tg["p_top25"] = p_beat(top25)
    tg["wab"] = tg.win - tg.p_bubble
    tg["sor"] = tg.win - tg.p_top25
    tg["nonconf"] = ~tg.conf.astype(bool)
    tg["roadneut"] = tg["loc"] <= 0

    grp = tg.groupby("team")
    out = pd.DataFrame(index=eff.index)
    out["w"] = grp.win.sum()
    out["l"] = grp.win.count() - out.w
    for q in (1, 2, 3, 4):
        s = tg[tg.quad == q].groupby("team").win
        out[f"q{q}w"] = s.sum()
        out[f"q{q}l"] = s.count() - s.sum()
    s = tg[tg.q1a].groupby("team").win
    out["q1aw"], out["q1al"] = s.sum(), s.count() - s.sum()
    s = tg[tg.roadneut].groupby("team").win
    out["rnw"], out["rnl"] = s.sum(), s.count() - s.sum()
    s = tg[tg.conf.astype(bool)].groupby("team").win
    out["cw"], out["cl"] = s.sum(), s.count() - s.sum()
    out["wab"] = grp.wab.sum()
    out["sor_raw"] = grp.sor.sum()
    out["sos"] = grp.apply(lambda d: eff.adjem.reindex(d.opp).mean(), include_groups=False)
    out["ncsos"] = tg[tg.nonconf].groupby("team").apply(
        lambda d: eff.adjem.reindex(d.opp).mean(), include_groups=False)
    out = out.fillna({c: 0 for c in out.columns if c not in ("sos", "ncsos")})
    out["sos"] = out.sos.fillna(eff.adjem.mean())
    out["ncsos"] = out.ncsos.fillna(out.sos)
    out["badl"] = out.q3l + out.q4l
    out["snet"] = snet
    out["net"] = rank
    out["wab_rank"] = out.wab.rank(ascending=False, method="min").astype(int)
    out["sor_rank"] = out.sor_raw.rank(ascending=False, method="min").astype(int)
    out["sos_rank"] = out.sos.rank(ascending=False, method="min").astype(int)
    out["ncsos_rank"] = out.ncsos.rank(ascending=False, method="min").astype(int)
    out["em_rank"] = eff.adjem.rank(ascending=False, method="min").astype(int)
    for c in ("w", "l", "q1w", "q1l", "q2w", "q2l", "q3w", "q3l", "q4w", "q4l", "q1aw", "q1al",
              "rnw", "rnl", "cw", "cl", "badl"):
        out[c] = out[c].astype(int)
    out["conf"] = [conf_of.get(t) for t in out.index]
    return out, tg


def rate(g: pd.DataFrame, teams: list[str], conf_of: dict[str, str], prior=None) -> dict:
    """Full pass: efficiency, win rating, Summit NET, σ/HCA fit, résumé, four factors."""
    eff = fit_efficiency(g, teams, prior=prior)
    win = fit_winrating(g, teams)
    hca, sd = fit_sigma(g, eff)
    snet = summit_net(eff, win)
    res, log = resume(g, eff, snet, hca, sd, conf_of)
    ff = four_factors(g)
    teams_df = eff.join(win).join(res).join(ff)
    # conference strength = mean adjem of the conference
    conf_em = teams_df.groupby("conf").adjem.mean()
    teams_df["conf_em"] = teams_df.conf.map(conf_em)
    return {"teams": teams_df, "log": log, "hca": hca, "sd": sd}
