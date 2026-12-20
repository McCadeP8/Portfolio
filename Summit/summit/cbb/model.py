"""The Summit Committee: a seeding model learned from how the last five brackets came together.

It never looks at tournament games. It learns from Selection Sunday only: given every team's
team sheet, which teams did the committee take as at-larges, and in what order did it seed them?

Two linear scores, each fit as a pairwise ranking model (P(i ahead of j) = sigmoid(w·(xi - xj))):

  selection score   trained on pairs (at-large bid, team left out) among non-champions
  seeding score     trained on pairs of tournament teams on different seed lines

Both use the same team-sheet features (standardized on the training data). The bracket is built
the way the committee does it: auto bids, then the best at-larges, then an S-curve.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

FEATURES = {
    "net": ("Summit NET", "log of NET rank (lower is better)"),
    "em": ("Efficiency", "log of efficiency (predictive) rank"),
    "wab": ("WAB", "wins above bubble"),
    "sor": ("SOR", "log of strength-of-record rank"),
    "q1w": ("Q1 wins", "quadrant 1 wins"),
    "q1a": ("Q1-A wins", "wins over the very best (NET top 15 home / 25 neutral / 40 road)"),
    "q12w": ("Q1+Q2 wins", "quadrant 1 and 2 wins"),
    "badl": ("Bad losses", "quadrant 3 and 4 losses"),
    "losses": ("Losses", "total D-I losses"),
    "sos": ("SOS", "average opponent efficiency"),
    "ncsos": ("Non-con SOS", "average non-conference opponent efficiency"),
    "rnw": ("Road/neutral wins", "wins away from home"),
    "conf": ("Conference strength", "average efficiency of the conference"),
}
NAMES = list(FEATURES)

# How unsure we are that the real committee matches the model. The selection score is fit as a
# pairwise logistic model, so Gumbel noise at scale 1 reproduces its own pairwise odds
# (P(i picked over j) = sigmoid(sel_i - sel_j)). Checked leave-one-season-out on 2022-2026: scale 1
# gave the best log loss and Brier score of the scales tried (0 = "the model is always right").
COMMITTEE_NOISE = 1.0
# The committee should never reward a worse r�sum�: weights are constrained to these signs.
SIGNS = {"net": 1, "em": 1, "wab": 1, "sor": 1, "q1w": 1, "q1a": 1, "q12w": 1, "badl": -1,
         "losses": -1, "sos": 1, "ncsos": 1, "rnw": 1, "conf": 1}


def features(t: pd.DataFrame) -> pd.DataFrame:
    """Team-sheet → model features (higher always means a better résumé, except bad losses/losses)."""
    return pd.DataFrame({
        "net": -np.log(t.net), "em": -np.log(t.em_rank), "wab": t.wab,
        "sor": -np.log(t.sor_rank), "q1w": t.q1w, "q1a": t.q1aw, "q12w": t.q1w + t.q2w,
        "badl": t.badl, "losses": t.l, "sos": t.sos, "ncsos": t.ncsos, "rnw": t.rnw,
        "conf": t.conf_em,
    }, index=t.index)[NAMES]


# --------------------------------------------------------------------------- pairwise fit


def _fit_signed(D: np.ndarray, lam: float) -> np.ndarray:
    """Pairwise fit with sign constraints: features that come out with the wrong sign are dropped
    (weight 0) and the rest refit, until every weight agrees with SIGNS."""
    sign = np.array([SIGNS[k] for k in NAMES])
    active = np.ones(len(NAMES), bool)
    while True:
        w = np.zeros(len(NAMES))
        w[active] = _fit_pairs(D[:, active], lam=lam)
        bad = active & (w * sign < 0)
        if not bad.any():
            return w
        active[np.argmin(np.where(bad, w * sign, np.inf))] = False


def _fit_pairs(D: np.ndarray, w0: np.ndarray | None = None, lam: float = 1.0, iters: int = 400) -> np.ndarray:
    """Logistic regression with no intercept on pair differences (all labels = 1). Newton steps."""
    k = D.shape[1]
    w = np.zeros(k) if w0 is None else w0.copy()
    for _ in range(iters):
        z = D @ w
        p = 1 / (1 + np.exp(-z))
        g = D.T @ (1 - p) - lam * w
        H = (D * (p * (1 - p))[:, None]).T @ D + lam * np.eye(k)
        step = np.linalg.solve(H, g)
        w += step
        if np.abs(step).max() < 1e-8:
            break
    return w


def selection_pairs(X: pd.DataFrame, sel: pd.DataFrame, net: pd.Series) -> np.ndarray:
    at_large = sel[~sel.auto].team
    autos = set(sel[sel.auto].team)
    pool = X.index[(net <= 130) & ~X.index.isin(autos)]
    ins = [t for t in pool if t in set(at_large)]
    outs = [t for t in pool if t not in set(at_large)]
    A, B = X.loc[ins].to_numpy(), X.loc[outs].to_numpy()
    return (A[:, None, :] - B[None, :, :]).reshape(-1, X.shape[1])


def seeding_pairs(X: pd.DataFrame, sel: pd.DataFrame) -> np.ndarray:
    s = sel.set_index("team")
    # play-in teams sit at the bottom of their line
    order = s.seed + np.where(s.playin, 0.5, 0.0)
    teams = s.index.to_numpy()
    o = order.to_numpy()
    i, j = np.where(o[:, None] < o[None, :])
    M = X.loc[teams].to_numpy()
    return M[i] - M[j]


class CommitteeModel:
    def __init__(self, w_sel, w_seed, mean, sd):
        self.w_sel, self.w_seed, self.mean, self.sd = np.asarray(w_sel), np.asarray(w_seed), mean, sd

    @classmethod
    def fit(cls, seasons: dict[int, dict], lam_sel: float = 3.0, lam_seed: float = 3.0) -> "CommitteeModel":
        allX = pd.concat([features(s["teams"]) for s in seasons.values()])
        mean, sd = allX.mean(), allX.std().replace(0, 1)
        Ds, Dd = [], []
        for s in seasons.values():
            X = (features(s["teams"]) - mean) / sd
            Ds.append(selection_pairs(X, s["sel"], s["teams"].net))
            Dd.append(seeding_pairs(X, s["sel"]))
        Ds, Dd = np.vstack(Ds), np.vstack(Dd)
        # scale the ridge with the number of pairs so both models regularize alike
        w_sel = _fit_signed(Ds, lam_sel * len(Ds) / 5000)
        w_seed = _fit_signed(Dd, lam_seed * len(Dd) / 5000)
        return cls(w_sel, w_seed, mean, sd)

    def z(self, t: pd.DataFrame) -> pd.DataFrame:
        return (features(t) - self.mean) / self.sd

    def scores(self, t: pd.DataFrame) -> pd.DataFrame:
        Z = self.z(t)
        return pd.DataFrame({"sel": Z.to_numpy() @ self.w_sel, "seed": Z.to_numpy() @ self.w_seed}, index=t.index)

    def to_json(self) -> dict:
        return {"features": [{"key": k, "label": FEATURES[k][0], "desc": FEATURES[k][1],
                              "mean": float(self.mean[k]), "sd": float(self.sd[k]),
                              "w_sel": float(ws), "w_seed": float(wd)}
                             for k, ws, wd in zip(NAMES, self.w_sel, self.w_seed)]}


# --------------------------------------------------------------------------- building a field


def build_field(sc: pd.DataFrame, autos: dict[str, str], n_at_large: int) -> list[str]:
    """Auto bids + top at-larges by selection score, returned as the overall seed list (best first)."""
    champs = set(autos.values())
    al = sc[~sc.index.isin(champs)].sort_values("sel", ascending=False).index[:n_at_large]
    field = list(champs) + list(al)
    return list(sc.loc[field].sort_values("seed", ascending=False).index)


def seed_lines(order: list[str], autos: set[str], n_play_auto: int, n_play_al: int) -> pd.DataFrame:
    """Overall seed list → seed line per team, with opening-round pairs.

    The lowest `n_play_auto` automatic qualifiers and lowest `n_play_al` at-larges are paired
    with the team next to them on the list; each pair fills one bracket slot at the position of
    its better team. The remaining 64 slots fill seed lines 1-16, four per line (S-curve).
    """
    aq = [t for t in order if t in autos][-n_play_auto:] if n_play_auto else []
    al = [t for t in order if t not in autos][-n_play_al:] if n_play_al else []
    partner = {}
    for grp in (aq, al):
        for a, b in zip(grp[0::2], grp[1::2]):
            partner[a], partner[b] = b, a
    slots, seen = [], set()
    for t in order:
        if t in seen:
            continue
        pair = [t] + ([partner[t]] if t in partner else [])
        seen.update(pair)
        slots.append(pair)
    rows = []
    for i, pair in enumerate(slots):
        for t in pair:
            rows.append({"team": t, "overall": order.index(t) + 1, "slot": i + 1, "seed": i // 4 + 1,
                         "playin": len(pair) > 1})
    return pd.DataFrame(rows).set_index("team")


def paymon(pred: pd.DataFrame, actual: pd.DataFrame) -> dict:
    """Bracket Matrix scoring: 3 per correct team, +2 exact seed, +1 within one line."""
    a = actual.set_index("team").seed
    common = pred.index.intersection(a.index)
    diff = (pred.seed.reindex(common) - a.reindex(common)).abs()
    exact, near = int((diff == 0).sum()), int((diff == 1).sum())
    return {"teams": len(common), "of": len(a), "exact": exact, "within1": near,
            "score": 3 * len(common) + 2 * exact + near, "max": 5 * len(a)}
