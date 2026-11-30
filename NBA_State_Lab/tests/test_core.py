import unittest

import numpy as np

from nba_state_lab.metrics import score_team_season
from nba_state_lab.transform import build_on_floor, elapsed, foul_trouble_minutes


def play(kind, period, clock, who):
    return {"type": kind, "period": period, "clock": clock, "who": who, "home": 0, "away": 0, "wp": 0.5}


def fake_game(cells_by_player, leverage=None):
    played = {
        player: {
            "cells": cells, "trouble": np.zeros(48, dtype=bool), "last_on_min": 47, "ejected": False,
            "starter": True, "box_min": float(cells.sum()), "first_on": 0,
        }
        for player, cells in cells_by_player.items()
    }
    return {
        "game_id": "g", "date": __import__("pandas").Timestamp("2026-11-01"),
        "leverage": np.ones(48) * 0.5 if leverage is None else leverage,
        "margin_m43": 0.0, "played": played, "dnp": set(), "starters": set(played), "closers": set(played),
    }


class TransformTests(unittest.TestCase):
    def test_elapsed(self):
        self.assertEqual(elapsed(1, "12:00"), 0)
        self.assertEqual(elapsed(2, "6:00"), 1080)
        self.assertEqual(elapsed(5, "0.0"), 3180)

    def test_period_lineup_inferred_and_sub_applied(self):
        players = [{"id": str(i), "name": str(i), "starter": i < 5, "dnp": False, "ejected": False, "min": "20"} for i in range(6)]
        plays = [play("Jump Shot", 1, "11:00", [str(i)]) for i in range(5)]
        plays.append(play("Substitution", 1, "6:00", ["5", "0"]))
        ids, grid = build_on_floor({"plays": plays}, {"players": players})
        self.assertEqual(int(grid[ids.index("0"), :720].sum()), 360)
        self.assertEqual(int(grid[ids.index("5"), :720].sum()), 360)
        self.assertEqual(int(grid[:, :720].sum(axis=0).min()), 5)

    def test_same_clock_subs_apply_in_any_order(self):
        players = [{"id": str(i), "name": str(i), "starter": i < 5, "dnp": False, "ejected": False, "min": "20"} for i in range(7)]
        plays = [play("Jump Shot", 1, "11:00", [str(i)]) for i in range(5)]
        plays += [play("Substitution", 1, "6:00", ["6", "5"]), play("Substitution", 1, "6:00", ["5", "0"])]
        ids, grid = build_on_floor({"plays": plays}, {"players": players})
        self.assertEqual(int(grid[:, :720].sum(axis=0).min()), 5)
        self.assertEqual(int(grid[ids.index("6"), 360:720].sum()), 360)
        self.assertEqual(int(grid[ids.index("0"), 360:720].sum()), 0)

    def test_technical_foul_is_not_foul_trouble(self):
        game = {"plays": [play("Technical Foul", 1, "10:00", ["a"]), play("Technical Foul", 1, "9:00", ["a"])]}
        self.assertFalse(foul_trouble_minutes(game, "a").any())


class ScoreTests(unittest.TestCase):
    def test_identical_rotation_scores_zero_and_swap_scores_higher(self):
        first_half = np.r_[np.ones(24), np.zeros(24)]
        second_half = 1 - first_half
        same = [fake_game({"a": first_half, "b": second_half}) for _ in range(3)]
        self.assertEqual(score_team_season(same)[-1]["chaos_lev"], 0.0)
        swapped = same[:2] + [fake_game({"a": second_half, "b": first_half})]
        self.assertGreater(score_team_season(swapped)[-1]["chaos_lev"], 0.5)

    def test_zero_leverage_minutes_do_not_count(self):
        decided = np.r_[np.ones(36) * 0.5, np.zeros(12)]
        regular = np.r_[np.ones(36), np.zeros(12)]
        garbage = np.r_[np.ones(36), np.ones(12)]
        rows = score_team_season([fake_game({"a": regular}, decided), fake_game({"a": garbage}, decided)])
        self.assertEqual(rows[-1]["chaos_lev"], 0.0)
        self.assertGreater(rows[-1]["chaos_raw"], 0.0)


if __name__ == "__main__":
    unittest.main()
