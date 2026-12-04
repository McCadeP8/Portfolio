"""A football possession as an absorbing Markov chain, one play per step.

States
  60 in-play states: down (1-4) x distance to go (Short / Medium / Long) x field bucket (five 20-yard buckets)
   3 after-touchdown states: Touchdown -> PAT Kick or 2-Pt Try
   9 absorbing endings: Turnover, Turnover on Downs, Punt, FG Missed, FG Good,
                        TD + XP Miss, TD + XP, TD + 2PT Fail, TD + 2PT
  = 72 states

Nobody hand-fills a 72 x 72 matrix, so the gut-feel numbers live in a small play model instead: a yards-gained
distribution, a turnover rate, a 4th-down go-for-it table and a field-goal accuracy curve. The transition
matrix is built from them by averaging over the exact yard line and distance hidden inside each bucket.
Ignores clock, score, penalties, safeties and returns.
"""
from __future__ import annotations

from itertools import product

import numpy as np

import markov as mk

DOWNS = ["1st", "2nd", "3rd", "4th"]
DISTS = ["Short", "Medium", "Long"]                     # 1-3, 4-6, 7+ yards to go
DIST_RANGE = {"Short": "1–3", "Medium": "4–6", "Long": "7+"}
BUCKETS = ["Own 1–20", "Own 21–40", "Midfield", "Opp 39–20", "Red Zone"]
BUCKET_YARDS = [range(1, 21), range(21, 41), range(41, 61), range(61, 81), range(81, 100)]  # yards from own goal
# Hidden distance inside each class, weighted (1st & 10 dominates "Long")
DIST_WEIGHTS = {"Short": {1: .45, 2: .30, 3: .25}, "Medium": {4: .35, 5: .35, 6: .30},
                "Long": {7: .08, 8: .08, 9: .07, 10: .62, 12: .05, 14: .05, 17: .05}}

EVENTS = ["Touchdown", "PAT Kick", "2-Pt Try"]
ENDINGS = ["Turnover", "Turnover on Downs", "Punt", "FG Missed", "FG Good",
           "TD + XP Miss", "TD + XP", "TD + 2PT Fail", "TD + 2PT"]
PLAY_STATES = [(d, c, b) for d, c, b in product(range(4), range(3), range(5))]
STATES = [f"{DOWNS[d]} & {DISTS[c]} · {BUCKETS[b]}" for d, c, b in PLAY_STATES] + EVENTS + ENDINGS
IDX = {s: i for i, s in enumerate(STATES)}
N_PLAY = len(PLAY_STATES)
N_TRANSIENT = N_PLAY + len(EVENTS)

POINTS_VEC = np.array([0, 0, 0, 0, 3, 6, 7, 6, 8], float)
EMPTY = ["Turnover", "Turnover on Downs", "Punt", "FG Missed"]
TD_ENDINGS = ["TD + XP Miss", "TD + XP", "TD + 2PT Fail", "TD + 2PT"]

ENDING_COLORS = {"Turnover": "#F94144", "Turnover on Downs": "#C9184A", "Punt": "#577590", "FG Missed": "#8D99AE",
                 "FG Good": "#4CC9F0", "TD + XP Miss": "#A7C957", "TD + XP": "#43AA8B", "TD + 2PT Fail": "#F4A261",
                 "TD + 2PT": "#06D6A0"}
DOWN_COLORS = ["#6FB1FC", "#B388EB", "#F3722C", "#F94144"]
EVENT_COLORS = {"Touchdown": "#43AA8B", "PAT Kick": "#90BE6D", "2-Pt Try": "#F8961E"}

# ------------------------------------------------------------------ gut-feel inputs
# Yards gained on a play that isn't a turnover (sacks, stuffs and incompletions included). Mean about 5.4.
GAINS = {-7: .03, -3: .05, 0: .22, 1: .05, 2: .06, 3: .06, 4: .06, 5: .06, 6: .05, 7: .05, 8: .05,
         10: .05, 12: .05, 15: .05, 20: .04, 30: .02, 50: .01, 80: .005}
TURNOVER_RATE = 0.02           # interception or lost fumble, per play
# 4th-down go-for-it rate by field bucket (columns) and distance (rows)
GO_TABLE = np.array([[.05, .15, .45, .55, .65],     # Short
                     [.00, .02, .10, .20, .35],     # Medium
                     [.00, .00, .02, .08, .15]])    # Long
MAX_FG = 57                    # longest kick a coach will try instead of punting
XP_PCT = 0.94


def fg_make_prob(kick_yards: float, kicker: float = 0.0) -> float:
    """Gut-feel make rate by kick distance; kicker in [-1, 1] scales the miss chance."""
    xs, ys = [18, 30, 40, 50, 55, 60, 70], [.99, .96, .89, .76, .66, .50, .15]
    miss = 1 - np.interp(kick_yards, xs, ys)
    return float(np.clip(1 - miss * np.exp(-kicker), 0, 1))


def dist_class(togo: int) -> int:
    return 0 if togo <= 3 else 1 if togo <= 6 else 2


def bucket_of(yard: int) -> int:
    return min(4, max(0, (yard - 1) // 20))


def build_matrix(gains: dict | None = None, turnover_rate: float = TURNOVER_RATE, go_table=None,
                 offense: float = 0.0, aggression: float = 0.0, kicker: float = 0.0,
                 go_for_two: float = 0.10, two_pct: float = 0.47, xp_pct: float = XP_PCT) -> np.ndarray:
    """72 x 72 transition matrix (one play per step).

    offense in [-1, 1] tilts the gain distribution toward bigger plays and cuts turnovers;
    aggression in [-1, 1] scales how often coaches go for it on 4th down.
    """
    gains = GAINS if gains is None else gains
    g = np.array(list(gains.keys()), float)
    q = np.clip(np.array(list(gains.values()), float), 0, None)
    q = q * np.exp(0.06 * offense * g)
    q /= q.sum()
    to = float(np.clip(turnover_rate * np.exp(-0.6 * offense), 0, 0.5))
    go_tab = np.clip((GO_TABLE if go_table is None else np.asarray(go_table, float)) * np.exp(1.2 * aggression), 0, 1)

    n = len(STATES)
    P = np.zeros((n, n))
    T, PUNT, TOD, TOV = IDX["Touchdown"], IDX["Punt"], IDX["Turnover on Downs"], IDX["Turnover"]
    for s, (d, c, b) in enumerate(PLAY_STATES):
        yards = list(BUCKET_YARDS[b])
        for y in yards:
            for k, wk in DIST_WEIGHTS[DISTS[c]].items():
                w = wk / len(yards)
                togo = min(k, 100 - y)                    # goal to go
                go = 1.0
                if d == 3:                                # 4th down: punt / field goal / go for it
                    go = go_tab[c, b]
                    kick = 100 - y + 17
                    if b == 4 or kick <= MAX_FG:
                        make = fg_make_prob(kick, kicker)
                        P[s, IDX["FG Good"]] += w * (1 - go) * make
                        P[s, IDX["FG Missed"]] += w * (1 - go) * (1 - make)
                    else:
                        P[s, PUNT] += w * (1 - go)
                if go == 0:
                    continue
                w *= go
                P[s, TOV] += w * to
                for gain, pg in zip(g.astype(int), q * (1 - to)):
                    ny = max(1, y + gain)
                    if ny >= 100:
                        P[s, T] += w * pg
                    elif gain >= togo:                    # moved the chains
                        P[s, PLAY_STATES.index((0, dist_class(min(10, 100 - ny)), bucket_of(ny)))] += w * pg
                    elif d == 3:
                        P[s, TOD] += w * pg
                    else:
                        P[s, PLAY_STATES.index((d + 1, dist_class(togo - gain), bucket_of(ny)))] += w * pg
    P[T, IDX["2-Pt Try"]] = go_for_two
    P[T, IDX["PAT Kick"]] = 1 - go_for_two
    P[IDX["PAT Kick"], IDX["TD + XP"]] = xp_pct
    P[IDX["PAT Kick"], IDX["TD + XP Miss"]] = 1 - xp_pct
    P[IDX["2-Pt Try"], IDX["TD + 2PT"]] = two_pct
    P[IDX["2-Pt Try"], IDX["TD + 2PT Fail"]] = 1 - two_pct
    for e in ENDINGS:
        P[IDX[e], IDX[e]] = 1.0
    return P


def endings_from(P: np.ndarray):
    """B (transient x endings, columns in ENDINGS order), expected points and expected plays per transient state."""
    ab = mk.absorption(P)
    B = ab.B[:, [ab.absorbing.index(IDX[e]) for e in ENDINGS]]
    return B, B @ POINTS_VEC, ab.steps


def ended_by_step(P: np.ndarray, start: int, steps: int) -> np.ndarray:
    """Row t = P(possession already ended in each ending by play t)."""
    traj = mk.evolve(np.eye(len(STATES))[start], P, steps)
    return traj[:, [IDX[e] for e in ENDINGS]]


def state_name(down: int, dist: int, bucket: int) -> str:
    return STATES[PLAY_STATES.index((down, dist, bucket))]


# ------------------------------------------------------------------ field-grid layout for the animation
def grid_layout():
    """Cell rectangles (x, y, w, h in 0..1) plus labels for the field-grid animation."""
    cells, notes = {}, []
    fx0, fx1, fy0, fy1 = 0.075, 0.80, 0.06, 0.60          # play-state grid area
    bw, lh = (fx1 - fx0) / 5, (fy1 - fy0) / 4
    sub = bw / 3
    for d, c, b in PLAY_STATES:
        cells[state_name(d, c, b)] = (fx0 + b * bw + (2 - c) * sub + 0.003, fy0 + d * lh + 0.006, sub - 0.006, lh - 0.012)
    ex = 0.815                                              # end zone column for the touchdown states
    for k, e in enumerate(EVENTS):
        cells[e] = (ex, fy0 + k * (fy1 - fy0) / 3 + 0.006, 0.18, (fy1 - fy0) / 3 - 0.012)
    ew = 1 / len(ENDINGS)
    for k, e in enumerate(ENDINGS):
        cells[e] = (k * ew + 0.004, 0.70, ew - 0.008, 0.29)
    for d in range(4):
        notes.append({"text": f"{DOWNS[d]} down", "x": 0.0, "y": fy0 + (d + 0.5) * lh, "align": "left",
                      "color": DOWN_COLORS[d], "size": 13})
    for b in range(5):
        notes.append({"text": BUCKETS[b], "x": fx0 + (b + 0.5) * bw, "y": fy0 - 0.03, "align": "center",
                      "color": "#C3DDFD", "size": 13})
        for c in range(3):
            notes.append({"text": ["L", "M", "S"][c], "x": fx0 + b * bw + (c + 0.5) * sub,
                          "y": fy1 + 0.022, "align": "center", "color": "#8a9bb0", "size": 11})
    notes.append({"text": "END ZONE", "x": ex + 0.09, "y": fy0 - 0.03, "align": "center", "color": "#F94144", "size": 13})
    notes.append({"text": "▼ every possession ends in one of these nine bins", "x": 0.5, "y": 0.675, "align": "center",
                  "color": "#8a9bb0", "size": 12})
    field = {"x0": fx0, "x1": fx1, "xe": 1.0, "y0": fy0 - 0.005, "y1": fy1 + 0.005}
    return cells, notes, field


def state_colors() -> list[str]:
    out = [DOWN_COLORS[d] for d, _, _ in PLAY_STATES]
    out += [EVENT_COLORS[e] for e in EVENTS] + [ENDING_COLORS[e] for e in ENDINGS]
    return out
