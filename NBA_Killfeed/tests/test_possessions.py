"""Possession and play rules, checked on a tiny hand-built game."""
from killfeed.achievements import detect_game
from killfeed.possessions import parse_game

META = dict(game_id="1", home_id="H", away_id="A", home_score=6, away_score=3)


def play(seq, ttype, text, clock, team, score=0, shooting=False, att=0, away=0, home=0, p1="p", p2=None, period=1):
    return [seq, 0, ttype, text, period, clock, team, score, score > 0, shooting, att, away, home, p1, p2, None, None]


def game(plays):
    return {"meta": META, "plays": plays, "athletes": []}


def test_offensive_rebound_is_new_play_same_possession():
    poss, plays = parse_game(game([
        play(1, "Jump Shot", "x misses 20-foot jumper", "11:40", "H", shooting=True, att=2),
        play(2, "Offensive Rebound", "x offensive rebound", "11:38", "H"),
        play(3, "Layup Shot", "x makes layup", "11:35", "H", score=2, shooting=True, att=2, home=2),
        play(4, "Jump Shot", "y makes 25-foot three point jumper", "11:20", "A", score=3, shooting=True, att=3, away=3, home=2),
        play(5, "End Period", "End of the 1st Quarter", "0.0", None, away=3, home=2),
    ]))
    assert [(p["team_id"], p["n_plays"], p["n_oreb"], p["points"], p["end_reason"]) for p in poss] == [
        ("H", 2, 1, 2, "made_fg"), ("A", 1, 0, 3, "made_fg")]
    assert [r["kind"] for r in plays] == ["2PT", "OREB", "2PT", "3PT"]
    assert plays[2]["second_chance"] and plays[2]["play_num"] == 2
    # same player grabbed the board and scored it: that is a Respawn
    found = {e["ach"]: e for e in detect_game(dict(META, home_score=2), poss, plays)}
    assert found["respawn"]["value"] == 1


def test_shooting_foul_is_credited_to_the_free_throw_shooter():
    _poss, plays = parse_game(game([
        play(1, "Shooting Foul", "y shooting foul", "11:40", "A", p1="y"),
        play(2, "Free Throw - 1 of 2", "x makes free throw 1 of 2", "11:40", "H", score=1, shooting=True, att=1, home=1, p1="x"),
        play(3, "Free Throw - 2 of 2", "x makes free throw 2 of 2", "11:40", "H", score=1, shooting=True, att=1, home=2, p1="x"),
        play(4, "End Period", "End of the 1st Quarter", "0.0", None, home=2),
    ]))
    assert [r["sf_drawn"] for r in plays] == [True, False]


def test_and_one_is_one_play_and_defensive_rebound_ends_possession():
    poss, plays = parse_game(game([
        play(1, "Layup Shot", "x makes layup", "11:40", "H", score=2, shooting=True, att=2, home=2),
        play(2, "Free Throw - 1 of 1", "x makes free throw 1 of 1", "11:40", "H", score=1, shooting=True, att=1, home=3),
        play(3, "Jump Shot", "y misses jumper", "11:20", "A", shooting=True, att=2, home=3),
        play(4, "Defensive Rebound", "x defensive rebound", "11:18", "H", home=3),
        play(5, "Bad Pass\nTurnover", "x bad pass (y steals)", "11:10", "H", home=3, p2="y"),
        play(6, "End Period", "End of the 1st Quarter", "0.0", None, home=3),
    ]))
    assert [(p["team_id"], p["n_plays"], p["points"], p["end_reason"]) for p in poss] == [
        ("H", 1, 3, "made_ft"), ("A", 1, 0, "def_reb"), ("H", 1, 0, "turnover")]
    assert plays[-1]["steal_id"] == "y"


def test_kill_streak_needs_three_straight_scores():
    rows = []
    seq = 0
    for i in range(3):
        seq += 1
        rows.append(play(seq, "Layup Shot", "x makes layup", f"{11 - i}:30", "H", score=2, shooting=True, att=2, home=2 * (i + 1)))
        seq += 1
        rows.append(play(seq, "Jump Shot", "y misses jumper", f"{11 - i}:10", "A", shooting=True, att=2, home=2 * (i + 1)))
        seq += 1
        rows.append(play(seq, "Defensive Rebound", "x defensive rebound", f"{11 - i}:08", "H", home=2 * (i + 1)))
    rows.append(play(seq + 1, "End Period", "End", "0.0", None, home=6))
    g = game(rows)
    g["meta"] = dict(META, away_score=0)
    poss, plays = parse_game(g)
    found = {e["ach"]: e for e in detect_game(g["meta"], poss, plays)}
    assert found["kill_streak"]["value"] == 3 and found["kill_streak"]["tier"] == 1
    assert found["blockade"]["value"] == 3
    assert found["domination"]["value"] == 3
