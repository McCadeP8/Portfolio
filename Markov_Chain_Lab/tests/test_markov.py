import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import markov as mk  # noqa: E402

WEATHER = np.array([[0.7, 0.2, 0.1], [0.3, 0.4, 0.3], [0.2, 0.4, 0.4]])
PINGPONG = np.array([[0, 1, 0], [0.5, 0, 0.5], [0, 1, 0]])


def test_normalize_rows_and_zero_row():
    P = mk.normalize([[2, 2], [0, 0]])
    assert np.allclose(P, [[0.5, 0.5], [0, 1]])


def test_weather_is_ergodic_and_stationary():
    rep = mk.analyze(WEATHER)
    assert rep.ergodic and rep.irreducible
    assert np.allclose(rep.stationary @ WEATHER, rep.stationary)
    assert np.allclose(mk.long_run([1, 0, 0], WEATHER), rep.stationary, atol=1e-8)
    assert mk.mixing_time([1, 0, 0], WEATHER) is not None


def test_pingpong_has_period_two():
    rep = mk.analyze(PINGPONG)
    assert rep.irreducible and rep.periods == [2] and not rep.aperiodic
    assert np.allclose(mk.long_run([1, 0, 0], PINGPONG), [0.25, 0.5, 0.25])
    assert mk.mixing_time([1, 0, 0], PINGPONG) is None


def test_gamblers_ruin_matches_closed_form():
    p, q, N = 0.45, 0.55, 5
    P = np.zeros((N + 1, N + 1))
    P[0, 0] = P[N, N] = 1
    for i in range(1, N):
        P[i, i - 1], P[i, i + 1] = q, p
    ab = mk.absorption(P)
    r = q / p
    win = [(1 - r ** i) / (1 - r ** N) for i in range(1, N)]
    assert np.allclose(ab.B[:, 1], win)


def test_hitting_time_two_state():
    P = np.array([[0.9, 0.1], [0.5, 0.5]])
    assert np.isclose(mk.hitting_times(P, 1)[0], 10)


def test_reducible_classes():
    P = mk.normalize([[0.2, 0.8, 0, 0], [0, 1, 0, 0], [0, 0, 0.5, 0.5], [0, 0, 0.5, 0.5]])
    rep = mk.analyze(P)
    assert not rep.irreducible and len(rep.class_stationary) == 2


def test_football_chain_is_absorbing_and_sums():
    import football as fb
    P = fb.build_matrix()
    assert P.shape == (72, 72) and np.allclose(P.sum(axis=1), 1)
    B, ep, plays = fb.endings_from(P)
    assert np.allclose(B.sum(axis=1), 1)
    first_and_ten = [fb.IDX[fb.state_name(0, 2, b)] for b in range(5)]
    assert np.all(np.diff(ep[first_and_ten]) > 0)      # better field position is worth more
    assert np.isclose(B[fb.IDX["PAT Kick"], fb.ENDINGS.index("TD + XP")], fb.XP_PCT)
