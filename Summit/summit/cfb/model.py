"""The Summit Committee for college football: a model of the CFP selection committee.

It never looks at a playoff game. It learns only from the committee's final ranking each year:
given every team's résumé on selection day, in what order did the committee rank them?

One linear "committee score", fit as a pairwise ranking model:

  P(A ranked ahead of B) = sigmoid(w · (xA - xB) + w_h2h · h2h(A, B))

trained on every pair of ranked teams plus every (ranked, unranked contender) pair. h2h is +1
when A beat B on the field this season, -1 when B beat A. The committee says head-to-head
matters "when teams are comparable", and the fitted weight shows how much.

The field is then built by the CFP's own rules from the model's ranking.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

FEATURES = {
    "idx": ("Summit Index", "log of Summit Index rank (lower is better)"),
    "pow": ("Power", "log of power-rating rank (scoring margin, adjusted)"),
    "sor": ("SOR", "log of strength-of-record rank"),
    "wab": ("WAB", "wins above the playoff bubble team"),
    "losses": ("Losses", "total losses, FCS games included"),
    "q1w": ("Q1 wins", "quadrant 1 wins"),
    "q12w": ("Q1+Q2 wins", "quadrant 1 and 2 wins"),
    "badl": ("Bad losses", "quadrant 3 and 4 losses"),
    "sos": ("SOS", "average opponent power"),
    "rnw": ("Road/neutral wins", "wins away from home"),
    "champ": ("Conference title", "won a conference championship game"),
    "conf": ("Conference strength", "average power of the conference"),
}
NAMES = list(FEATURES)
SIGNS = {k: 1 for k in NAMES} | {"losses": -1, "badl": -1}
POOL_RANK = 45      # unranked teams this good (by Summit Index) are the "left out" side of pairs


def features(t: pd.DataFrame) -> pd.DataFrame:
    return pd.DataFrame({
        "idx": -np.log(t.idx), "pow": -np.log(t.pow_rank), "sor": -np.log(t.sor_rank), "wab": t.wab,
        "losses": t.l, "q1w": t.q1w, "q12w": t.q1w + t.q2w, "badl": t.badl, "sos": t.sos,
        "rnw": t.rnw, "champ": t.champ, "conf": t.conf_pw,
    }, index=t.index)[NAMES]


def h2h_table(log: pd.DataFrame) -> dict[tuple[str, str], int]:
    """(a, b) -> net wins of a over b this season (FBS games only)."""
    out: dict[tuple[str, str], int] = {}
    for r in log.itertuples():
        if r.opp == "FCS":
            continue
        k = (r.team, r.opp)
        out[k] = out.get(k, 0) + (1 if r.win else -1)
    return out


# --------------------------------------------------------------------------- fit


def _fit_pairs(D: np.ndarray, lam: float, iters: int = 300) -> np.ndarray:
    k = D.shape[1]
    w = np.zeros(k)
    for _ in range(iters):
        p = 1 / (1 + np.exp(-(D @ w)))
        g = D.T @ (1 - p) - lam * w
        H = (D * (p * (1 - p))[:, None]).T @ D + lam * np.eye(k)
        step = np.linalg.solve(H, g)
        w += step
        if np.abs(step).max() < 1e-8:
            break
    return w


def _fit_signed(D: np.ndarray, lam: float) -> np.ndarray:
    sign = np.array([SIGNS[k] for k in NAMES] + [1])  # last column: head-to-head
    active = np.ones(D.shape[1], bool)
    while True:
        w = np.zeros(D.shape[1])
        w[active] = _fit_pairs(D[:, active], lam)
        bad = active & (w * sign < 0)
        if not bad.any():
            return w
        active[np.argmin(np.where(bad, w * sign, np.inf))] = False


def ranking_pairs(X: pd.DataFrame, final: dict[str, int], idx: pd.Series, h2h: dict) -> np.ndarray:
    ranked = sorted(final, key=final.get)
    ranked = [t for t in ranked if t in X.index]
    pool = [t for t in X.index if t not in final and idx[t] <= POOL_RANK]
    rows = []
    for i, a in enumerate(ranked):
        for b in ranked[i + 1:] + pool:
            rows.append(np.append(X.loc[a].to_numpy() - X.loc[b].to_numpy(), np.sign(h2h.get((a, b), 0))))
    return np.array(rows)


class CommitteeModel:
    def __init__(self, w, w_h2h, mean, sd):
        self.w, self.w_h2h, self.mean, self.sd = np.asarray(w), float(w_h2h), mean, sd

    @classmethod
    def fit(cls, seasons: dict[int, dict], lam: float = 3.0) -> "CommitteeModel":
        allX = pd.concat([features(s["teams"]) for s in seasons.values()])
        mean, sd = allX.mean(), allX.std().replace(0, 1)
        D = np.vstack([ranking_pairs((features(s["teams"]) - mean) / sd, s["final"], s["teams"].idx, s["h2h"])
                       for s in seasons.values()])
        w = _fit_signed(D, lam * len(D) / 3000)
        return cls(w[:-1], w[-1], mean, sd)

    def z(self, t: pd.DataFrame) -> pd.DataFrame:
        return (features(t) - self.mean) / self.sd

    def scores(self, t: pd.DataFrame) -> pd.Series:
        return pd.Series(self.z(t).to_numpy() @ self.w, index=t.index, name="score")

    def rank(self, t: pd.DataFrame, h2h: dict | None = None) -> list[str]:
        return order_with_h2h(self.scores(t), h2h or {}, self.w_h2h)

    def to_json(self) -> dict:
        return {"features": [{"key": k, "label": FEATURES[k][0], "desc": FEATURES[k][1],
                              "mean": float(self.mean[k]), "sd": float(self.sd[k]), "w": float(w)}
                             for k, w in zip(NAMES, self.w)],
                "h2h": self.w_h2h}


def order_with_h2h(score: pd.Series, h2h: dict, w_h2h: float, passes: int = 3) -> list[str]:
    """Sort by score, then let head-to-head flip neighbors whose scores are close enough."""
    order = list(score.sort_values(ascending=False).index)
    if not w_h2h:
        return order
    for _ in range(passes):
        changed = False
        for i in range(len(order) - 1):
            a, b = order[i], order[i + 1]
            if score[a] - score[b] + w_h2h * np.sign(h2h.get((a, b), 0)) < 0:
                order[i], order[i + 1] = b, a
                changed = True
        if not changed:
            break
    return order


# --------------------------------------------------------------------------- field rules


def build_field(order: list[str], champs: set[str], rules: str = "2025", n: int = 12, n_champs: int = 5) -> list[str]:
    """CFP field from a full ranking: the 5 highest-ranked conference champions + the 7 highest-ranked
    others. Returned in seed order.
      rules "2024": seeds 1-4 go to the four highest-ranked champions (byes), 5-12 by ranking
      rules "2025": straight seeding by ranking (2025 onward)
    """
    autos = [t for t in order if t in champs][:n_champs]
    others = [t for t in order if t not in autos][: n - len(autos)]
    field = [t for t in order if t in set(autos) | set(others)]
    if rules == "2024":
        top = autos[:4]
        field = top + [t for t in field if t not in top]
    return field


# Playoff formats. The 12-team era (2024-2026), then 24 teams: the five highest-ranked conference
# champions + 19 at-large, seeds 1-8 get byes, 9-24 play a first round on campus. Conference
# championship games go away the same year.
FORMATS = {
    12: {"teams": 12, "champs": 5, "byes": 4, "titleGames": True},
    # 2027 on: no conference championship games; the champion is the regular-season standings leader
    24: {"teams": 24, "champs": 5, "byes": 8, "titleGames": False},
}
FIRST_24_TEAM_SEASON = 2027   # change here if the start date moves


def format_for(season: int) -> dict:
    return FORMATS[24 if season >= FIRST_24_TEAM_SEASON else 12]


def rules_for(season: int) -> str:
    return "2024" if season == 2024 else "2025"


def score_vs(pred_order: list[str], pred_field: list[str], final: dict[str, int], seeds: dict[str, int]) -> dict:
    """Committee Points: field (3 per team, +2 exact seed, +1 one off; max 60)
    + top 25 (1 per team, +1 within two spots; max 50)."""
    my_seed = {t: i + 1 for i, t in enumerate(pred_field)}
    teams = [t for t in my_seed if t in seeds]
    exact = sum(my_seed[t] == seeds[t] for t in teams)
    within1 = sum(abs(my_seed[t] - seeds[t]) == 1 for t in teams)
    field_pts = 3 * len(teams) + 2 * exact + within1
    top = {t: i + 1 for i, t in enumerate(pred_order[:25])}
    in25 = [t for t in top if t in final]
    close = sum(abs(top[t] - final[t]) <= 2 for t in in25)
    exact25 = sum(top[t] == final[t] for t in in25)
    return {"field": len(teams), "exact": exact, "within1": within1, "fieldPts": field_pts,
            "top25": len(in25), "close25": close, "exact25": exact25, "rankPts": len(in25) + close,
            "score": field_pts + len(in25) + close, "max": 110,
            "byes": sum(1 for t in teams if seeds[t] <= 4 and my_seed[t] <= 4)}
