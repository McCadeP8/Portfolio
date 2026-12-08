import json
from datetime import date

import pandas as pd

from pearson_press.league_desk import desk
from pearson_press.league_desk.facts import LeagueFacts, load
from pearson_press.league_desk.planner import Plan
from pearson_press.league_desk.store import ArticleStore, mark_printed, unprinted

TODAY = date(2026, 12, 8)
PLAN = Plan("power_rankings", "power_rankings-2027-p13", False, "brief", "cadence")
PERSONA = {"name": "Dee Vance", "title": "By the Numbers", "voice": "dry"}


def sheet_facts():
    return LeagueFacts(TODAY, 2027, 13, 14, "Regular", {}, [],
                       sheet={"standings": ["Lansing Lagoon 24-2, avg 297.2"], "period": 13})


def payload(paragraphs):
    return {"kicker": "Power Rankings", "headline": "Lansing Is Still the Team to Beat", "deck": "Deck.",
            "paragraphs": paragraphs, "teams": ["Lansing", "Nowhere"]}


def test_finish_keeps_grounded_numbers_and_shapes_the_article():
    good = ["Lansing sits at 24-2.", "The average is 297.2.", "Period 13 changed little.", "Nobody is close."]
    article = desk.finish(payload(good), PLAN, "vance", PERSONA, "claude-sonnet-5-5", 0.04, sheet_facts(),
                          log=lambda _: None)
    assert article["paragraphs"] == good
    assert article["teams"] == ["Lansing"]  # unknown teams are dropped
    assert article["byline"] == "Dee Vance, By the Numbers"
    assert article["status"] == "published" and article["date"] == "2026-12-08"
    assert article["event_key"] == PLAN.key


def test_finish_drops_invented_numbers_and_refuses_a_gutted_story():
    mixed = ["Lansing sits at 24-2.", "They scored 999 points.", "Period 13 changed little.", "More.", "Even more."]
    article = desk.finish(payload(mixed), PLAN, "vance", PERSONA, "m", 0.0, sheet_facts(), log=lambda _: None)
    assert "They scored 999 points." not in article["paragraphs"]
    bad = ["Lansing sits at 24-2.", "51 wins.", "62 losses.", "Period 13.", "Fine."]
    assert desk.finish(payload(bad), PLAN, "vance", PERSONA, "m", 0.0, sheet_facts(), log=lambda _: None) is None


def test_every_story_type_has_a_persona():
    cfg = desk.config()
    for kind in ("power_rankings", "period_recap", "team_spotlight", "playoff_race", "awards_watch", "ist",
                 "playoffs", "trade"):
        assert any(kind in p["types"] for p in cfg["personas"].values()), kind
    assert len(cfg["personas"]) >= 2


def test_store_adds_with_unique_ids_and_hides(tmp_path):
    store = ArticleStore(tmp_path / "a.json")
    store.add({"id": "x", "date": "2026-12-08", "headline": "A", "type": "trade", "event_key": "k"})
    store.add({"id": "x", "date": "2026-12-08", "headline": "B", "type": "ist", "event_key": "k2",
               "status": "hidden"})
    assert [a["id"] for a in store.all()] == ["x", "x-2"]
    assert [a["headline"] for a in store.published()] == ["A"]
    assert len(store.history()) == 2  # hidden articles still count toward the quota


def test_pearson_press_prints_each_article_once(tmp_path):
    printed = tmp_path / "printed.json"
    article = {"id": "a1", "date": "2026-12-08"}
    assert unprinted([article], date(2026, 12, 9), printed) == [article]
    mark_printed([article], date(2026, 12, 9), printed)
    assert unprinted([article], date(2026, 12, 9), printed) == [article]  # a rebuild reprints it
    assert unprinted([article], date(2026, 12, 10), printed) == []
    assert unprinted([{"id": "old", "date": "2026-11-01"}], date(2026, 12, 9), printed) == []


def test_dry_run_builds_a_sheet_from_sbc_files(tmp_path):
    root = tmp_path / "SBC_Streamlit"
    (root / "data_snapshots").mkdir(parents=True)
    days = pd.date_range("2026-10-20", "2026-10-25")
    pd.DataFrame({"Day": range(1, 7), "Year": 2027, "Date": days.strftime("%Y-%m-%d"),
                  "Period": [1, 1, 1, 2, 2, 2], "Season": "Regular"}).to_parquet(
        root / "data_snapshots" / "period_calendar.parquet")
    rows = [("Regular", "Regular Season", 2027, 1, "Lansing", "Vegas", 300.0, 113.0, 0, 1, "g1"),
            ("Regular", "Regular Season", 2027, 2, "Lansing", "Tulsa", 10.0, 5.0, 0, 0, "g2")]
    pd.DataFrame(rows, columns=["Round", "Type", "Year", "Period", "TeamA", "TeamB", "TeamAScore", "TeamBScore",
                                "DivisionGame", "ConferenceGame", "Game_ID"]).to_parquet(
        root / "all_time_scores.parquet")
    facts = load(date(2026, 10, 25), root)
    assert facts.last_period == 1 and facts.current_period == 2
    assert facts.sheet["period_1_results"] == ["Lansing Lagoon 300, Vegas Blackjack 113"]
    east = {r["team"]: r for r in facts.sheet["standings"]["East"]}
    assert east["Lansing Lagoon"]["record"] == "1-0"  # the live period-2 score is not counted
    json.dumps(facts.sheet)  # the sheet must serialize for the prompt

