import json
import tempfile
import unittest
from pathlib import Path

import pandas as pd

from sbc_backend.league_articles import COLUMNS, load_league_articles, merge_articles


def store(path: Path, articles: list[dict]) -> Path:
    path.write_text(json.dumps({"articles": articles}), encoding="utf-8")
    return path


class LeagueArticlesTest(unittest.TestCase):
    def test_published_articles_become_feed_rows(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = store(Path(tmp) / "a.json", [
                {"date": "2026-12-08", "byline": "Dee Vance, By the Numbers", "headline": "Lansing Rolls",
                 "deck": "D", "kicker": "Power Rankings", "paragraphs": ["One.", "Two."],
                 "teams": ["Lansing", "Vegas"], "status": "published"},
                {"date": "2026-12-09", "headline": "Hidden", "paragraphs": ["x"], "status": "hidden"},
            ])
            frame = load_league_articles(path)
        self.assertEqual(list(frame.columns), COLUMNS)
        self.assertEqual(frame["Headline"].tolist(), ["Lansing Rolls"])
        row = frame.iloc[0]
        self.assertEqual(row["Body"], "One.\nTwo.")
        self.assertEqual(row["Author"], "Dee Vance, By the Numbers")
        self.assertEqual(row["Teams"], "Lansing,Vegas")

    def test_missing_or_broken_store_is_empty(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertTrue(load_league_articles(Path(tmp) / "none.json").empty)
            bad = Path(tmp) / "bad.json"
            bad.write_text("{not json", encoding="utf-8")
            self.assertTrue(load_league_articles(bad).empty)

    def test_merge_keeps_sheet_articles_and_skips_duplicates(self):
        sheet = pd.DataFrame([{"Date": "July 2", "Author": "SBC Staff", "Headline": "Draft Grades", "Body": "b"}])
        desk = pd.DataFrame([
            {"Date": "2026-12-08", "Author": "A", "Headline": "Draft Grades", "Body": "dup"},
            {"Date": "2026-12-08", "Author": "A", "Headline": "New One", "Body": "n", "Kicker": "K"},
        ])
        merged = merge_articles(sheet, desk)
        self.assertEqual(merged["Headline"].tolist(), ["Draft Grades", "New One"])
        self.assertEqual(merged.loc[0, "Body"], "b")
        self.assertEqual(merged.loc[1, "Kicker"], "K")
        self.assertEqual(merged.loc[0, "Kicker"], "")


if __name__ == "__main__":
    unittest.main()
