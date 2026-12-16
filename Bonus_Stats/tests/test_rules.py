"""Bonus rules on hand-built games: run with `python -m pytest tests` from Bonus_Stats/."""
from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from bonus.parse import parse_game  # noqa: E402
from bonus.rules import is_intentional  # noqa: E402

HOME, AWAY = "1", "2"
H = ["h1", "h2", "h3", "h4", "h5", "h6"]
A = ["a1", "a2", "a3", "a4", "a5", "a6"]


class G:
    """Tiny play-by-play builder. Clocks are 'M:SS' strings like ESPN's."""

    def __init__(self):
        self.rows, self.seq, self.score = [], 0, {HOME: 0, AWAY: 0}

    def add(self, typ, team, period, clock, p1=None, p2=None, text="", pts=0, shooting=False):
        self.seq += 1
        if pts:
            self.score[team] += pts
        self.rows.append([self.seq, 0, typ, text, period, clock, team, pts, bool(pts), shooting, 0,
                          self.score[AWAY], self.score[HOME], p1, p2, None, None])
        return self

    def tip(self, period=1):
        clock = "12:00" if period <= 4 else "5:00"
        for p in H[:5]:
            self.add("Jump Shot", HOME, period, clock, p, text=f"{p} misses jumper", shooting=True)
        for p in A[:5]:
            self.add("Jump Shot", AWAY, period, clock, p, text=f"{p} misses jumper", shooting=True)
        return self

    def foul(self, team, period, clock, typ="Personal Foul", who=None):
        return self.add(typ, team, period, clock, who or (H[0] if team == HOME else A[0]), text=f"{typ.lower()}")

    def fts(self, team, period, clock, n=2, made=2, kind=""):
        shooter = H[1] if team == HOME else A[1]
        for i in range(1, n + 1):
            ok = i <= made
            self.add(f"Free Throw -{kind} {i} of {n}", team, period, clock, shooter,
                     text=f"{shooter} {'makes' if ok else 'misses'} free throw {i} of {n}", pts=1 if ok else 0)
        return self

    def end(self, period):
        return self.add("End Period", None, period, "0.0")

    def game(self):
        meta = {"game_id": "g1", "season": "2025-26", "season_type": "Regular Season", "game_date": "2025-11-01",
                "home_id": HOME, "away_id": AWAY, "home_score": self.score[HOME], "away_score": self.score[AWAY]}
        athletes = [[p, p, HOME, None] for p in H] + [[p, p, AWAY, None] for p in A]
        return {"meta": meta, "plays": self.rows, "athletes": athletes}


def run(g: G):
    out = parse_game(g.game())
    return pd.DataFrame(out["fouls"]), pd.DataFrame(out["segments"]), out


def test_fifth_foul_is_the_first_bonus_trip():
    g = G().tip()
    for c in ("11:00", "10:00", "9:00", "8:00"):
        g.foul(AWAY, 1, c)
    g.foul(AWAY, 1, "7:00").fts(HOME, 1, "7:00")
    g.end(1)
    f, s, _ = run(g)
    assert list(f.pen_before) == [False, False, False, False, True]
    assert list(f.enters_pen) == [False, False, False, True, False]
    assert f.trip.tolist() == [False, False, False, False, True]
    home = s[s.team_id == HOME].sort_values("start")
    # red until the 4th foul (8:00 = 240s in), yellow until the trip (7:00 = 300s), then green
    assert home[["start", "end", "state"]].values.tolist() == [[0, 240, 0], [240, 300, 1], [300, 720, 2]]


def test_offensive_and_technical_fouls_do_not_count():
    g = G().tip()
    for c in ("11:00", "10:00", "9:00"):
        g.foul(AWAY, 1, c)
    g.foul(AWAY, 1, "8:30", "Offensive Foul").foul(AWAY, 1, "8:20", "Technical Foul").foul(AWAY, 1, "8:10", "Offensive Foul Turnover")
    g.end(1)
    f, s, _ = run(g)
    assert len(f) == 3  # only team fouls are logged
    assert not f.enters_pen.any()
    assert (s[s.team_id == HOME].state == 0).all()


def test_two_minute_rule_second_foul_is_penalized():
    g = G().tip()
    g.foul(AWAY, 1, "6:00")  # 1 foul before the last 2:00
    g.foul(AWAY, 1, "1:50")  # free foul inside 2:00 -> now in the penalty
    g.foul(AWAY, 1, "1:30").fts(HOME, 1, "1:30")
    g.end(1)
    f, _, _ = run(g)
    assert f.enters_pen.tolist() == [False, True, False]
    assert f.trip.tolist() == [False, False, True]


def test_overtime_quota_is_three():
    g = G().tip()
    g.end(1)
    g.tip(5)
    g.foul(AWAY, 5, "4:50").foul(AWAY, 5, "4:40").foul(AWAY, 5, "4:30")
    g.foul(AWAY, 5, "4:20").fts(HOME, 5, "4:20")
    g.end(5)
    f, _, _ = run(g)
    ot = f[f.period == 5]
    assert ot.enters_pen.tolist() == [False, False, True, False]
    assert ot.trip.iloc[-1]


def test_shooting_foul_counts_but_is_never_a_bonus_trip():
    g = G().tip()
    for c in ("11:00", "10:00", "9:00", "8:00"):
        g.foul(AWAY, 1, c)
    g.foul(AWAY, 1, "7:00", "Shooting Foul").fts(HOME, 1, "7:00")
    g.end(1)
    f, s, _ = run(g)
    assert f.foul_num.tolist() == [1, 2, 3, 4, 5]
    assert not f.trip.any()
    assert (s[s.team_id == HOME].state <= 1).all()  # never green: no bonus trip yet


def test_missing_foul_in_feed_forces_the_penalty():
    g = G().tip()
    g.foul(AWAY, 1, "11:00")
    g.foul(AWAY, 1, "7:00").fts(HOME, 1, "7:00")  # 2 FTs on a 2nd foul: ESPN dropped some fouls
    g.end(1)
    f, _, out = run(g)
    assert f.trip.iloc[-1]
    assert out["game"]["forced_pen"] == 1


def test_player_minutes_add_up_to_five_on_the_floor():
    g = G().tip()
    g.add("Substitution", HOME, 1, "6:00", H[5], H[0], text="h6 enters the game for h1")
    g.end(1)
    _, _, out = run(g)
    pg = pd.DataFrame(out["player_games"]).set_index("player_id")
    assert pg.loc[pg.team_id == HOME, "secs"].sum() == 5 * 720
    assert pg.loc["h1", "secs"] == 360 and pg.loc["h6", "secs"] == 360


def test_intentional_window():
    s = pd.Series
    late = is_intentional(s([4, 4, 4, 3, 5]), s([60.0, 60.0, 8.0, 60.0, 100.0]), s([-4, 5, 3, -4, -11]))
    assert late.tolist() == [True, False, True, False, False]


if __name__ == "__main__":  # python tests/test_rules.py (no pytest needed)
    names = [n for n in dir() if n.startswith("test_")]
    for n in names:
        globals()[n]()
        print("PASS", n)
    print(f"{len(names)} passed")
