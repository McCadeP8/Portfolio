"""Walk one ESPN game and track every team's foul count, bonus state and five on the floor.

Offensive bonus state of team T in a period (the colors in the app):
  0 RED     opponent not in the penalty yet
  1 YELLOW  opponent in the penalty, T has not shot a bonus free throw yet
  2 GREEN   T has been to the line on a bonus trip this period
A team's defensive view is its opponent's offensive state.

Outputs (one list of row dicts each): segments, team_state, player_games, fouls, game.
"""
from __future__ import annotations

import re
from typing import Any

from . import config  # noqa: F401  (puts NBA_Killfeed on sys.path)
from killfeed.possessions import classify, clock_seconds, period_length  # noqa: E402

from .rules import BONUS_ELIGIBLE, LAST_TWO, TEAM_FOULS, in_penalty, is_intentional

SEQ, TYPE_ID, TYPE, TEXT, PERIOD, CLOCK, TEAM, SCORE_VALUE, SCORING, SHOOTING, PTS_ATT, AWAY, HOME, P1, P2, P3 = range(16)
_FT_RE = re.compile(r"(\d)\s+of\s+(\d)")
_NO_STARTER_EVIDENCE = ("technical", "ejection", "timeout", "challenge", "review", "delay", "end period", "end game")


def _s(x: Any) -> str | None:
    if x is None:
        return None
    s = str(x)
    return None if s in ("", "None", "nan") else s


class Row:
    __slots__ = ("period", "clock", "clock_txt", "type", "tl", "text", "team", "p", "kind", "dh", "da", "home", "away", "shooting")

    def __init__(self, raw: list[Any], prev_home: int, prev_away: int, home_id: str = "", away_id: str = ""):
        self.period = int(raw[PERIOD] or 0)
        self.clock_txt = raw[CLOCK]
        self.clock = clock_seconds(raw[CLOCK])
        self.type = raw[TYPE] or ""
        self.tl = self.type.lower()
        self.text = (raw[TEXT] or "").lower()
        self.team = _s(raw[TEAM])
        self.p = [_s(raw[P1]), _s(raw[P2]), _s(raw[P3])]
        self.kind = classify(raw)
        # Running score from each scoring play's own value: ESPN's score columns go stale on some rows.
        pts = int(raw[SCORE_VALUE] or 0) if raw[SCORING] else 0
        if raw[SCORING] and pts == 0 and self.kind in ("ft", "tech_ft"):
            pts = 1  # pre-2020 feeds store 0 as the value of a made free throw
        self.dh = pts if self.team == home_id else 0
        self.da = pts if self.team == away_id else 0
        self.home = prev_home + self.dh
        self.away = prev_away + self.da
        self.shooting = bool(raw[SHOOTING])


def _ft_index(row: Row) -> tuple[int, int] | None:
    m = _FT_RE.search(row.type)
    return (int(m.group(1)), int(m.group(2))) if m else None


def _pts(row: Row, team: str, home: str) -> int:
    return row.dh if team == home else row.da


def scan_value(rows: list[Row], start: int, team: str, other: str, home: str) -> tuple[int, str | None]:
    """Points `team` scores from rows[start] until it loses the ball. Also returns who acted first."""
    period = rows[start].period if start < len(rows) else 0
    pts, first = 0, None
    for j in range(start, min(start + 80, len(rows))):
        r = rows[j]
        if r.period != period or r.kind == "end_period":
            break
        k = r.kind
        if k in ("other", "tech_ft", "sfoul"):
            continue
        if first is None and k in ("fg", "tov", "ft"):
            first = r.team
        if r.team == team:
            if k == "fg":
                if r.dh or r.da:
                    pts += _pts(r, team, home)
                    # and-one: free throws at the same clock stay with this trip
                    for q in range(j + 1, min(j + 12, len(rows))):
                        rq = rows[q]
                        if rq.clock_txt != r.clock_txt or rq.period != period:
                            break
                        if rq.kind == "ft" and rq.team == team:
                            pts += _pts(rq, team, home)
                    return pts, first
            elif k == "ft":
                pts += _pts(r, team, home)
                idx = _ft_index(r)
                if idx and idx[0] == idx[1] and "makes" in r.text:
                    return pts, first
            elif k == "tov":
                return pts, first
        elif r.team == other and k in ("reb", "fg", "tov", "ft"):
            return pts, first
    return pts, first


def _starters(prows: list[Row], team_of: dict[str, str], teams: tuple[str, str]) -> dict[str, list[str]]:
    """Players on the floor at the start of a period, strongest evidence first.

    Subbing out before ever subbing in is proof; an event before any sub-in is strong
    evidence (ESPN sometimes drops a substitution, so it can over-count). Ties go to
    whoever shows up first.
    """
    found: dict[str, dict[str, tuple[int, int]]] = {t: {} for t in teams}
    subbed_in: set[str] = set()
    for n, r in enumerate(prows):
        if r.tl == "substitution":
            inn, out = r.p[0], r.p[1]
            if out and out not in subbed_in and team_of.get(out) in found:
                found[team_of[out]].setdefault(out, (0, n))
            if inn:
                subbed_in.add(inn)
            continue
        if any(w in r.tl for w in _NO_STARTER_EVIDENCE):
            continue
        for pid in r.p:
            if pid and pid not in subbed_in and team_of.get(pid) in found:
                found[team_of[pid]].setdefault(pid, (1, n))
    return {t: sorted(v, key=v.get) for t, v in found.items()}


def _team_of(game: dict[str, Any], rows: list[Row], teams: tuple[str, str]) -> dict[str, str]:
    """Player -> team from the box score, else voted from the plays (subs and primary actors)."""
    team_of: dict[str, str] = {}
    for a in game["athletes"]:
        pid, tid = _s(a[0]), _s(a[2])
        if pid and tid in teams:
            team_of[pid] = tid
    votes: dict[str, dict[str, int]] = {}
    for r in rows:
        if r.team not in teams:
            continue
        actors = [r.p[0], r.p[1]] if r.tl == "substitution" else [r.p[0]]
        for pid in actors:
            if pid and pid not in team_of:
                votes.setdefault(pid, {}).setdefault(r.team, 0)
                votes[pid][r.team] += 1
    for pid, v in votes.items():
        team_of[pid] = max(v, key=v.get)
    return team_of


def parse_game(game: dict[str, Any]) -> dict[str, Any]:
    meta = game["meta"]
    gid = meta["game_id"]
    home, away = str(meta["home_id"]), str(meta["away_id"])
    teams = (home, away)
    other = {home: away, away: home}
    roster_order: dict[str, list[str]] = {home: [], away: []}
    for a in game["athletes"]:
        pid, tid = _s(a[0]), _s(a[2])
        if pid and tid in roster_order and pid not in roster_order[tid]:
            roster_order[tid].append(pid)

    raws = sorted(game["plays"], key=lambda r: int(r[SEQ] or 0))
    rows: list[Row] = []
    ph = pa = 0
    for raw in raws:
        r = Row(raw, ph, pa, home, away)
        if r.period < 1:
            continue
        rows.append(r)
        ph, pa = r.home, r.away
    team_of = _team_of(game, rows, teams)

    segments: list[dict[str, Any]] = []
    team_state: dict[tuple, list[float]] = {}  # (team, period, state) -> [secs, pts, fga, fta, oreb, tov]
    pg: dict[str, list[float]] = {}  # player -> [secs, secs_ob, secs_og, secs_db, secs_dg, pf_ob, pf_nob, pa_db, pa_ndb]
    fouls: list[dict[str, Any]] = []
    side_n = side_pts = 0
    forced = missing_ft = lineup_bad = 0

    by_period: dict[int, list[int]] = {}
    for i, r in enumerate(rows):
        by_period.setdefault(r.period, []).append(i)

    last_lineup: dict[str, set[str]] = {t: set() for t in teams}
    for period in sorted(by_period):
        idxs = by_period[period]
        plen = period_length(period)
        prows = [rows[i] for i in idxs]

        found = _starters(prows, team_of, teams)
        on: dict[str, set[str]] = {}
        for t in teams:
            st = found[t][:5]
            if len(st) < 5:
                subbed = {r.p[0] for r in prows if r.tl == "substitution" and r.p[0]}
                pool = [p for p in last_lineup[t] if p not in st and p not in subbed] if period > 1 else []
                pool += [p for p in roster_order[t] if p not in st and p not in pool and p not in subbed] if period == 1 else []
                st = st + pool[: 5 - len(st)]
            if len(found[t]) != 5:
                lineup_bad += 1
            on[t] = set(st)
        seen: dict[str, float] = {pid: float(plen) for t in teams for pid in on[t]}

        def heal(t: str, keep: set[str]) -> None:
            """Keep five on the floor: drop whoever has gone longest without an action."""
            while len(on[t]) > 5:
                drop = max((p for p in on[t] if p not in keep), key=lambda p: seen.get(p, plen), default=None)
                if drop is None:
                    break
                on[t].discard(drop)

        nf = {t: 0 for t in teams}
        nl2 = {t: 0 for t in teams}
        forced_pen = {t: False for t in teams}
        cashed = {t: False for t in teams}
        cashed_adj = {t: False for t in teams}

        def pen(d: str) -> bool:
            return forced_pen[d] or in_penalty(nf[d], nl2[d], period)

        def ostate(t: str, adj: bool = False) -> int:
            if not pen(other[t]):
                return 0
            return 2 if (cashed_adj[t] if adj else cashed[t]) else 1

        open_seg: dict[str, dict[str, Any]] = {}

        def seg_tick(t: str, start: float, end: float) -> None:
            s, sa = ostate(t), ostate(t, True)
            cur = open_seg.get(t)
            if cur and cur["state"] == s and cur["state_adj"] == sa and abs(cur["end"] - start) < 1e-6:
                cur["end"] = end
                return
            if cur:
                segments.append(cur)
            open_seg[t] = {"game_id": gid, "team_id": t, "period": period, "start": start, "end": end, "state": s, "state_adj": sa}

        def ts(t: str) -> list[float]:
            key = (t, period, ostate(t))
            if key not in team_state:
                team_state[key] = [0.0, 0, 0, 0, 0, 0]
            return team_state[key]

        prev_clock = float(plen)

        def accrue(to_clock: float) -> None:
            nonlocal prev_clock
            dt = prev_clock - to_clock
            if dt > 0:
                a, b = plen - prev_clock, plen - to_clock
                for t in teams:
                    seg_tick(t, a, b)
                    ts(t)[0] += dt
                    so, sd = ostate(t), ostate(other[t])
                    for pid in on[t]:
                        v = pg.setdefault(pid, [0.0] * 9 + [t])
                        v[0] += dt
                        if so:
                            v[1] += dt
                        if so == 2:
                            v[2] += dt
                        if sd:
                            v[3] += dt
                        if sd == 2:
                            v[4] += dt
                prev_clock = to_clock

        for pos, i in enumerate(idxs):
            r = rows[i]
            accrue(min(r.clock, prev_clock))

            # points: credit to the lineups and the offensive state of the scorer
            for t, d in ((home, r.dh), (away, r.da)):
                if d > 0:
                    so = ostate(t)
                    ts(t)[1] += d
                    for pid in on[t]:
                        v = pg.setdefault(pid, [0.0] * 9 + [t])
                        v[5 if so else 6] += d
                    for pid in on[other[t]]:
                        v = pg.setdefault(pid, [0.0] * 9 + [other[t]])
                        v[7 if so else 8] += d
            if r.team in teams:
                if r.kind == "fg" and r.shooting:
                    ts(r.team)[2] += 1
                elif r.kind == "ft":
                    ts(r.team)[3] += 1
                elif r.tl == "offensive rebound":
                    ts(r.team)[4] += 1
                elif r.kind == "tov":
                    ts(r.team)[5] += 1

            if r.tl == "substitution":
                t = r.team if r.team in teams else team_of.get(r.p[0] or "", None)
                if t in teams:
                    if r.p[1]:
                        on[t].discard(r.p[1])
                    if r.p[0]:
                        on[t].add(r.p[0])
                        seen[r.p[0]] = r.clock
                        heal(t, {r.p[0]})
                continue
            if not any(w in r.tl for w in _NO_STARTER_EVIDENCE):
                for pid in r.p:
                    t = team_of.get(pid or "")
                    if t in teams:
                        seen[pid] = r.clock
                        if pid not in on[t]:  # acted while we had him on the bench: a sub ESPN never logged
                            on[t].add(pid)
                            heal(t, {pid})

            if r.type in TEAM_FOULS and r.team in teams:
                d, t = r.team, other[r.team]
                before = pen(d)
                state_before = ostate(t)
                margin = (r.home - r.away) if d == home else (r.away - r.home)
                # free throws for the fouled team at the same clock
                fts: list[int] = []
                for j in range(i + 1, min(i + 30, len(rows))):
                    rj = rows[j]
                    if rj.period != period or rj.clock_txt != r.clock_txt:
                        break
                    if rj.type in TEAM_FOULS and j != i:
                        break
                    if rj.kind == "ft" and rj.team == t:
                        fts.append(j)
                two_shot = [j for j in fts if "flagrant" not in rows[j].tl and "clear path" not in rows[j].tl
                            and (_ft_index(rows[j]) or (0, 0))[1] == 2]
                trip = r.type in BONUS_ELIGIBLE and bool(two_shot)
                if trip and not before:
                    forced += 1
                    forced_pen[d] = True
                if r.type in BONUS_ELIGIBLE and before and not fts:
                    missing_ft += 1
                nf[d] += 1
                if r.clock < LAST_TWO:
                    nl2[d] += 1
                after = pen(d)
                shooter = rows[fts[0]].p[0] if fts else None
                ftm = sum(1 for j in fts if "makes" in rows[j].text)
                value = None
                intentional = bool(is_intentional(period, r.clock, margin))
                if trip:
                    value, _ = scan_value(rows, two_shot[0], t, d, home)
                    cashed[t] = True
                    if not intentional:
                        cashed_adj[t] = True
                elif r.type == "Personal Foul" and not before and not fts:
                    v, first = scan_value(rows, i + 1, t, d, home)
                    if first == t:
                        side_n += 1
                        side_pts += v
                fouls.append({
                    "game_id": gid, "period": period, "clock": r.clock, "team_id": d, "opp_id": t,
                    "fouler_id": r.p[0], "type": r.type, "foul_num": nf[d], "pen_before": before,
                    "enters_pen": (not before) and after, "opp_state": state_before, "margin": margin,
                    "trip": trip, "drawer_id": shooter, "fta": len(fts), "ftm": ftm,
                    "value": value, "intentional": intentional and trip,
                })

        accrue(0.0)
        for t in teams:
            if t in open_seg:
                segments.append(open_seg[t])
        last_lineup = {t: set(on[t]) for t in teams}

    team_rows = [
        {"game_id": gid, "team_id": t, "period": p, "state": s, "secs": v[0], "pts": v[1], "fga": v[2], "fta": v[3], "oreb": v[4], "tov": v[5]}
        for (t, p, s), v in team_state.items()
    ]
    player_rows = [
        {"game_id": gid, "player_id": pid, "team_id": v[9], "secs": v[0], "secs_ob": v[1], "secs_og": v[2], "secs_db": v[3],
         "secs_dg": v[4], "pf_ob": v[5], "pf_nob": v[6], "pa_db": v[7], "pa_ndb": v[8]}
        for pid, v in pg.items() if v[0] > 0
    ]
    final_home = rows[-1].home if rows else 0
    final_away = rows[-1].away if rows else 0
    g = {k: meta.get(k) for k in ("game_id", "season", "season_type", "game_date", "home_id", "away_id", "home_score", "away_score")}
    g.update({"home_id": home, "away_id": away, "periods": max(by_period) if by_period else 0,
              "pbp_home": final_home, "pbp_away": final_away, "sideout_n": side_n, "sideout_pts": side_pts,
              "forced_pen": forced, "missing_ft": missing_ft, "lineup_flags": lineup_bad})
    return {"segments": segments, "team_state": team_rows, "player_games": player_rows, "fouls": fouls, "game": g}
