"""Markov chain math: normalization, class structure, long-run behavior, absorption and hitting times.

Everything works on a small dense row-stochastic matrix P where P[i, j] = P(X_{t+1} = j | X_t = i).
"""
from __future__ import annotations

from dataclasses import dataclass
from functools import reduce
from math import gcd

import numpy as np

TOL = 1e-12


def normalize(P) -> np.ndarray:
    """Clip negatives and scale each row to sum to 1. An all-zero row becomes a self-loop (absorbing)."""
    P = np.clip(np.nan_to_num(np.asarray(P, dtype=float)), 0, None)
    sums = P.sum(axis=1, keepdims=True)
    out = np.divide(P, sums, out=np.zeros_like(P), where=sums > 0)
    for i in np.flatnonzero(sums.ravel() == 0):
        out[i, i] = 1.0
    return out


def reachability(P: np.ndarray) -> np.ndarray:
    """R[i, j] is True when j can be reached from i in zero or more steps (Warshall's algorithm)."""
    R = (P > TOL) | np.eye(len(P), dtype=bool)
    for k in range(len(P)):
        R |= R[:, [k]] & R[[k], :]
    return R


def communicating_classes(P: np.ndarray) -> list[list[int]]:
    """Groups of states that can each reach one another."""
    R = reachability(P)
    seen, classes = set(), []
    for i in range(len(P)):
        if i not in seen:
            cls = [j for j in range(len(P)) if R[i, j] and R[j, i]]
            seen.update(cls)
            classes.append(cls)
    return classes


def is_closed(cls: list[int], P: np.ndarray) -> bool:
    """A class is closed when no probability leaks out of it. In a finite chain, closed means recurrent."""
    outside = [j for j in range(len(P)) if j not in cls]
    return not outside or P[np.ix_(cls, outside)].sum() < TOL


def period(cls: list[int], P: np.ndarray) -> int:
    """gcd of all return-path lengths inside a class, from BFS levels: gcd over edges u->v of level[u] + 1 - level[v]."""
    members = set(cls)
    level, frontier = {cls[0]: 0}, [cls[0]]
    while frontier:
        nxt = []
        for u in frontier:
            for v in cls:
                if P[u, v] > TOL and v not in level:
                    level[v] = level[u] + 1
                    nxt.append(v)
        frontier = nxt
    g = 0
    for u in cls:
        for v in cls:
            if P[u, v] > TOL and u in members:
                g = gcd(g, abs(level[u] + 1 - level[v]))
    return g or 1


def stationary(P: np.ndarray) -> np.ndarray:
    """Solve pi P = pi, sum(pi) = 1 by least squares (unique when the chain is irreducible)."""
    n = len(P)
    A = np.vstack([P.T - np.eye(n), np.ones(n)])
    b = np.zeros(n + 1)
    b[-1] = 1
    pi = np.linalg.lstsq(A, b, rcond=None)[0]
    pi = np.clip(pi, 0, None)
    return pi / pi.sum()


def evolve(pi0, P: np.ndarray, steps: int) -> np.ndarray:
    """Rows t = 0..steps of pi0 P^t."""
    out = np.empty((steps + 1, len(P)))
    out[0] = pi0
    for t in range(steps):
        out[t + 1] = out[t] @ P
    return out


def tv(a, b) -> float:
    """Total variation distance between two distributions."""
    return 0.5 * float(np.abs(np.asarray(a) - np.asarray(b)).sum())


@dataclass
class Report:
    classes: list[list[int]]
    closed: list[bool]
    periods: list[int]
    irreducible: bool
    aperiodic: bool
    ergodic: bool
    absorbing_states: list[int]
    is_absorbing_chain: bool
    stationary: np.ndarray | None      # unique stationary distribution (irreducible chains only)
    class_stationary: list[tuple[list[int], np.ndarray]]  # one stationary distribution per closed class
    reversible: bool | None


def analyze(P: np.ndarray) -> Report:
    classes = communicating_classes(P)
    closed = [is_closed(c, P) for c in classes]
    periods = [period(c, P) for c in classes]
    irreducible = len(classes) == 1
    absorbing = [i for i in range(len(P)) if P[i, i] > 1 - TOL]
    R = reachability(P)
    is_abs_chain = bool(absorbing) and all(R[i, absorbing].any() for i in range(len(P)))
    class_stat = []
    for c, cl in zip(classes, closed):
        if cl:
            pi = np.zeros(len(P))
            pi[c] = stationary(P[np.ix_(c, c)])
            class_stat.append((c, pi))
    pi = stationary(P) if irreducible else None
    reversible = None
    if pi is not None:
        flow = pi[:, None] * P
        reversible = bool(np.abs(flow - flow.T).max() < 1e-9)
    aperiodic = all(p == 1 for p, cl in zip(periods, closed) if cl)
    return Report(classes, closed, periods, irreducible, aperiodic, irreducible and periods[0] == 1,
                  absorbing, is_abs_chain, pi, class_stat, reversible)


def long_run(pi0, P: np.ndarray, burn: int = 2000) -> np.ndarray:
    """Where the chain spends its time in the long run, starting from pi0.

    Burns in, then averages over one full cycle (lcm of all periods), which is exact for periodic chains too.
    """
    rep_periods = [period(c, P) for c in communicating_classes(P)]
    cycle = reduce(lambda a, b: a * b // gcd(a, b), rep_periods, 1)
    v = np.asarray(pi0, float) @ np.linalg.matrix_power(P, burn)
    acc = np.zeros_like(v)
    for _ in range(cycle):
        acc += v
        v = v @ P
    return acc / cycle


def mixing_time(pi0, P: np.ndarray, eps: float = 0.01, cap: int = 2000) -> int | None:
    """First t with TV(pi0 P^t, long run) < eps, or None if it never settles (periodic) within cap."""
    target = long_run(pi0, P)
    v = np.asarray(pi0, float)
    for t in range(cap + 1):
        if tv(v, target) < eps:
            return t
        v = v @ P
    return None


@dataclass
class Absorption:
    transient: list[int]
    absorbing: list[int]
    N: np.ndarray          # fundamental matrix: expected visits to transient j starting from transient i
    steps: np.ndarray      # expected steps until absorption from each transient state
    B: np.ndarray          # B[i, k] = P(end in absorbing k | start in transient i)


def absorption(P: np.ndarray) -> Absorption | None:
    """Fundamental-matrix analysis. Needs every state to be able to reach an absorbing state."""
    rep = analyze(P)
    if not rep.is_absorbing_chain:
        return None
    A = rep.absorbing_states
    T = [i for i in range(len(P)) if i not in A]
    if not T:
        return None
    Q, Rm = P[np.ix_(T, T)], P[np.ix_(T, A)]
    N = np.linalg.inv(np.eye(len(T)) - Q)
    return Absorption(T, A, N, N.sum(axis=1), N @ Rm)


def hitting_times(P: np.ndarray, target: int) -> np.ndarray:
    """Expected steps to first reach `target` from each state (0 at the target, inf if it may never arrive)."""
    n = len(P)
    Pa = P.copy()
    Pa[target] = 0
    Pa[target, target] = 1
    hit_prob = np.linalg.matrix_power(Pa, 4096)[:, target]
    sure = [i for i in range(n) if i != target and hit_prob[i] > 1 - 1e-8]
    h = np.full(n, np.inf)
    h[target] = 0
    if sure:
        Q = P[np.ix_(sure, sure)]
        h[sure] = np.linalg.solve(np.eye(len(sure)) - Q, np.ones(len(sure)))
    return h
