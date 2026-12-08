from __future__ import annotations

import unittest

import pandas as pd

from data import team_info
from sbc_backend import brackets


TEAM_CONF = {team: info["conf"] for team, info in team_info.items()}


def game(round_name, type_name, period, game_id, a, b, sa=0.0, sb=0.0):
    return {
        "Round": round_name, "Type": type_name, "Year": 2027, "Period": period,
        "TeamA": a, "TeamB": b, "TeamAScore": sa, "TeamBScore": sb, "Game_ID": f"2027_{game_id}",
    }


def ist_template():
    return pd.DataFrame([
        game("IST Quarterfinals", "In-Season Tournament", 14, 1141, "Wild Card", "#1 Seed"),
        game("IST Quarterfinals", "In-Season Tournament", 14, 1142, "#3 Seed", "#2 Seed"),
        game("IST Quarterfinals", "In-Season Tournament", 14, 1143, "Wild Card", "#1 Seed"),
        game("IST Quarterfinals", "In-Season Tournament", 14, 1144, "#3 Seed", "#2 Seed"),
        game("IST Semifinals", "In-Season Tournament", 15, 1145, "TBD", "TBD"),
        game("IST Semifinals", "In-Season Tournament", 15, 1146, "TBD", "TBD"),
        game("IST Championship", "In-Season Tournament", 16, 1147, "TBD", "TBD"),
    ])


IST_SEEDS = {
    "West": {1: "Anchorage", 2: "Anaheim", 3: "St. Louis", 4: "Honolulu"},
    "East": {1: "Providence", 2: "Pittsburgh", 3: "Cincinnati", 4: "Kentucky"},
}


def teams(frame, game_id):
    row = frame[frame["Game_ID"] == f"2027_{game_id}"].iloc[0]
    return row["TeamA"], row["TeamB"]


class IstBracketTests(unittest.TestCase):
    def test_seeds_fill_quarterfinals_only(self):
        update = brackets.resolve_brackets(ist_template(), 2027, ist_seeds=IST_SEEDS, playoff_seeds={}, completed_periods=set())
        out = update.schedule
        self.assertEqual(teams(out, 1141), ("Honolulu", "Anchorage"))
        self.assertEqual(teams(out, 1142), ("St. Louis", "Anaheim"))
        self.assertEqual(teams(out, 1143), ("Kentucky", "Providence"))
        self.assertEqual(teams(out, 1144), ("Cincinnati", "Pittsburgh"))
        self.assertEqual(teams(out, 1145), ("TBD", "TBD"))
        self.assertEqual(len(update.changes), 8)

    def test_winners_advance_with_better_seed_at_home(self):
        # 2025-26 results: Honolulu, Anaheim, Kentucky and Pittsburgh won the quarters.
        schedule = brackets.resolve_brackets(ist_template(), 2027, ist_seeds=IST_SEEDS, playoff_seeds={}, completed_periods=set()).schedule
        scores = {"2027_1141": (243.5, 169.5), "2027_1142": (171.0, 242.0), "2027_1143": (238.0, 175.0), "2027_1144": (31.0, 382.0)}
        for game_id, (a, b) in scores.items():
            schedule.loc[schedule["Game_ID"] == game_id, ["TeamAScore", "TeamBScore"]] = [a, b]
        out = brackets.resolve_brackets(schedule, 2027, ist_seeds=IST_SEEDS, playoff_seeds={}, completed_periods={14}).schedule
        self.assertEqual(teams(out, 1145), ("Honolulu", "Anaheim"))
        self.assertEqual(teams(out, 1146), ("Kentucky", "Pittsburgh"))
        self.assertEqual(teams(out, 1147), ("TBD", "TBD"))

        out.loc[out["Game_ID"] == "2027_1145", ["TeamAScore", "TeamBScore"]] = [237.0, 176.0]
        out.loc[out["Game_ID"] == "2027_1146", ["TeamAScore", "TeamBScore"]] = [135.0, 278.0]
        final = brackets.resolve_brackets(out, 2027, ist_seeds=IST_SEEDS, playoff_seeds={}, completed_periods={14, 15}).schedule
        self.assertEqual(teams(final, 1147), ("Honolulu", "Pittsburgh"))

    def test_live_period_does_not_advance(self):
        schedule = brackets.resolve_brackets(ist_template(), 2027, ist_seeds=IST_SEEDS, playoff_seeds={}, completed_periods=set()).schedule
        schedule.loc[schedule["Round"] == "IST Quarterfinals", ["TeamAScore", "TeamBScore"]] = [100.0, 90.0]
        out = brackets.resolve_brackets(schedule, 2027, ist_seeds=IST_SEEDS, playoff_seeds={}, completed_periods={13}).schedule
        self.assertEqual(teams(out, 1145), ("TBD", "TBD"))

    def test_hand_entered_team_is_kept_and_reported(self):
        schedule = ist_template()
        schedule.loc[schedule["Game_ID"] == "2027_1141", "TeamA"] = "Vancouver"
        update = brackets.resolve_brackets(schedule, 2027, ist_seeds=IST_SEEDS, playoff_seeds={}, completed_periods=set())
        self.assertEqual(teams(update.schedule, 1141), ("Vancouver", "Anchorage"))
        self.assertTrue(any("Vancouver" in warning for warning in update.warnings))

    def test_sheet_seeds_parse_numbers_and_wild_card(self):
        sheet = pd.DataFrame([
            {"Year": 2027, "Team": "Vancouver", "Playoff Seed": None, "IST Seed": "No. 1 Seed"},
            {"Year": 2027, "Team": "El Paso", "Playoff Seed": None, "IST Seed": "Wild Card"},
            {"Year": 2026, "Team": "Pittsburgh", "Playoff Seed": None, "IST Seed": "No. 2 Seed"},
        ])
        seeds = brackets.seeds_from_sheet(sheet, 2027, "IST Seed", TEAM_CONF)
        self.assertEqual(seeds["West"], {1: "Vancouver", 4: "El Paso"})
        self.assertEqual(seeds["East"], {})

    def test_group_stage_seeds_use_record_then_point_diff(self):
        rows = []
        # One five-team West group: Anaheim 4-0, Anchorage 3-1 (best runner-up).
        group = ["Anaheim", "Anchorage", "Boise", "Austin", "Albuquerque"]
        gid = 1000
        for i, a in enumerate(group):
            for b in group[i + 1:]:
                gid += 1
                rows.append(game("Group Stage", "In-Season Tournament", 9, gid, a, b, 200.0, 100.0))
        seeds = brackets.ist_seeds_from_groups(pd.DataFrame(rows), 2027, TEAM_CONF)
        self.assertEqual(seeds["West"][1], "Anaheim")
        self.assertEqual(seeds["West"][4], "Anchorage")


class PlayoffBracketTests(unittest.TestCase):
    def template(self):
        rows = []
        gid = 1147
        for _ in range(2):
            for a, b in (("#10 Seed", "#9 Seed"), ("#8 Seed", "#7 Seed")):
                gid += 1
                rows.append(game("Play-In Round 1", "Play-In", 37, gid, a, b))
        for _ in range(2):
            gid += 1
            rows.append(game("Play-In Round 2", "Play-In", 38, gid, "TBD", "TBD"))
        for _ in range(2):
            for a, b in (("TBD", "#1 Seed"), ("TBD", "#2 Seed"), ("#6 Seed", "#3 Seed"), ("#5 Seed", "#4 Seed")):
                gid += 1
                rows.append(game("Conference Quarterfinals", "Playoffs", 39, gid, a, b))
        for _ in range(4):
            gid += 1
            rows.append(game("Conference Semifinals", "Playoffs", 40, gid, "TBD", "TBD"))
        for _ in range(2):
            gid += 1
            rows.append(game("Conference Finals", "Playoffs", 41, gid, "TBD", "TBD"))
        rows.append(game("SBCFBL Finals", "Playoffs", 42, 1168, "TBD", "TBD"))
        return pd.DataFrame(rows)

    SEEDS = {
        "West": {1: "Boise", 2: "Vancouver", 3: "St. Louis", 4: "Honolulu", 5: "Anaheim", 6: "Seattle",
                 7: "Anchorage", 8: "Albuquerque", 9: "Lincoln", 10: "Vegas"},
        "East": {1: "Cincinnati", 2: "Pittsburgh", 3: "Tampa Bay", 4: "Lansing", 5: "Kentucky", 6: "Providence",
                 7: "Columbus", 8: "Baltimore", 9: "Des Moines", 10: "Buffalo"},
    }

    def set_score(self, frame, game_id, a, b):
        frame.loc[frame["Game_ID"] == f"2027_{game_id}", ["TeamAScore", "TeamBScore"]] = [a, b]

    def test_play_in_feeds_first_round_as_seven_and_eight(self):
        out = brackets.resolve_brackets(self.template(), 2027, ist_seeds={}, playoff_seeds=self.SEEDS, completed_periods=set()).schedule
        self.assertEqual(teams(out, 1148), ("Vegas", "Lincoln"))
        self.assertEqual(teams(out, 1156), ("Seattle", "St. Louis"))
        self.assertEqual(teams(out, 1154), ("TBD", "Boise"))

        # 2025-26 West play-in: Lincoln beat Vegas, Anchorage beat Albuquerque, Lincoln won round 2.
        self.set_score(out, 1148, 139.5, 273.5)
        self.set_score(out, 1149, 98.5, 314.5)
        out = brackets.resolve_brackets(out, 2027, ist_seeds={}, playoff_seeds=self.SEEDS, completed_periods={37}).schedule
        self.assertEqual(teams(out, 1152), ("Lincoln", "Albuquerque"))
        self.assertEqual(teams(out, 1155), ("Anchorage", "Vancouver"))

        self.set_score(out, 1152, 242.5, 170.5)
        out = brackets.resolve_brackets(out, 2027, ist_seeds={}, playoff_seeds=self.SEEDS, completed_periods={37, 38}).schedule
        self.assertEqual(teams(out, 1154), ("Lincoln", "Boise"))

        # Boise and Honolulu win; the eight seed's slot pairs 1/8 with 4/5.
        self.set_score(out, 1154, 52.0, 361.0)
        self.set_score(out, 1157, 186.0, 227.0)
        out = brackets.resolve_brackets(out, 2027, ist_seeds={}, playoff_seeds=self.SEEDS, completed_periods={37, 38, 39}).schedule
        self.assertEqual(teams(out, 1162), ("Honolulu", "Boise"))


class CompletedPeriodTests(unittest.TestCase):
    def test_period_counts_once_its_last_day_is_past(self):
        calendar = pd.DataFrame({
            "Year": [2027] * 4,
            "Period": [14, 14, 15, 15],
            "Date": ["2026-12-07", "2026-12-08", "2026-12-09", "2026-12-10"],
        })
        self.assertEqual(brackets.completed_periods_from_calendar(calendar, 2027, pd.Timestamp("2026-12-08")), set())
        self.assertEqual(brackets.completed_periods_from_calendar(calendar, 2027, pd.Timestamp("2026-12-09")), {14})


if __name__ == "__main__":
    unittest.main()
