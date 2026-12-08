from datetime import date, timedelta

from pearson_press.league_desk.facts import LeagueFacts, Matchup
from pearson_press.league_desk.planner import Plan, Settings, plan, routine_options, triggers

TODAY = date(2026, 12, 10)


def routine(kind="period_recap", key="period_recap-2027-p13"):
    return Plan(kind, key, False, "brief", "cadence")


def event(key="ist-2027-ist-quarterfinals", big=False):
    return Plan("ist", key, big, "brief", "trigger")


def history(*days, kind="period_recap"):
    return [{"date": d.isoformat(), "type": kind, "event_key": f"{kind}-{d}"} for d in days]


# --------------------------------------------------------------------------
# Quota and cadence


def test_first_article_of_the_month_is_due():
    assert plan(TODAY, [], [routine()], []).type == "period_recap"


def test_waits_for_the_cadence_between_routine_articles():
    on_pace = history(date(2026, 12, 2), date(2026, 12, 5), date(2026, 12, 8))  # 7 to go in 22 days
    assert plan(date(2026, 12, 10), [], [routine()], on_pace) is None
    assert plan(date(2026, 12, 11), [], [routine()], on_pace) is not None


def test_never_two_articles_in_one_day():
    assert plan(TODAY, [event()], [routine()], history(TODAY)) is None


def test_stops_routine_articles_at_the_monthly_target():
    ten = history(*(date(2026, 12, d) for d in range(1, 11)))
    assert plan(date(2026, 12, 20), [], [routine()], ten) is None


def test_last_month_does_not_count_against_this_month():
    november = history(*(date(2026, 11, d) for d in range(1, 30, 3)))
    assert len(november) == 10
    assert plan(date(2026, 12, 1), [], [routine()], november) is not None


def test_catches_up_when_behind_pace():
    # Dec. 25 with 2 articles: 8 to go in 7 days, so the 3-day gap shrinks to 1.
    past = history(date(2026, 12, 3), date(2026, 12, 24))
    assert plan(date(2026, 12, 25), [], [routine()], past) is not None


def test_settings_change_the_target():
    past = history(date(2026, 12, 1), date(2026, 12, 4))
    assert plan(date(2026, 12, 20), [], [routine()], past, Settings(monthly_target=2)) is None


# --------------------------------------------------------------------------
# Triggers


def test_a_trigger_beats_the_cadence():
    yesterday = history(TODAY - timedelta(days=1))
    assert plan(TODAY, [event()], [routine()], yesterday).type == "ist"


def test_a_trigger_is_written_once():
    done = [{"date": "2026-12-05", "type": "ist", "event_key": "ist-2027-ist-quarterfinals"}]
    result = plan(TODAY, [event()], [routine()], done)
    assert result is not None and result.type == "period_recap"


def test_triggers_may_pass_the_target_but_not_the_max():
    past = history(*(date(2026, 12, d) for d in range(1, 11)))  # 10 written
    assert plan(date(2026, 12, 20), [event()], [routine()], past).type == "ist"
    past += history(date(2026, 12, 11), date(2026, 12, 12), kind="trade")  # 12 written
    assert plan(date(2026, 12, 20), [event()], [routine()], past) is None


def test_routine_rotation_picks_the_least_recent_type():
    options = [routine("power_rankings", "pr-1"), routine("period_recap", "rc-1")]
    past = history(date(2026, 12, 1), kind="power_rankings")
    assert plan(TODAY, [], options, past).type == "period_recap"


# --------------------------------------------------------------------------
# Reading triggers from the schedule


def facts(matchups, *, today=TODAY, phase="Regular", trades=()):
    ends = {13: date(2026, 12, 2), 14: date(2026, 12, 8), 15: date(2026, 12, 13), 16: date(2026, 12, 16)}
    return LeagueFacts(today, 2027, max(p for p, e in ends.items() if e < today), 0, phase, ends, matchups,
                       trades=list(trades))


def ist(round_name, period, a, b, sa=0.0, sb=0.0):
    return Matchup(f"{period}{a}", 2027, period, "In-Season Tournament", round_name, a, b, sa, sb)


def test_finished_ist_round_triggers_a_story():
    rows = [ist("IST Quarterfinals", 14, "Lansing", "Vegas", 300, 113),
            ist("IST Quarterfinals", 14, "Vancouver", "Tulsa", 250, 163),
            ist("IST Semifinals", 15, "TBD", "TBD")]
    found = triggers(facts(rows))
    assert [e.key for e in found] == ["ist-2027-ist-quarterfinals"]
    assert not found[0].big


def test_placeholder_teams_do_not_trigger():
    rows = [ist("IST Quarterfinals", 14, "Wild Card", "#1 Seed")]
    assert triggers(facts(rows)) == []


def test_the_cup_final_is_a_big_event_and_leads():
    rows = [ist("IST Semifinals", 15, "Lansing", "Vancouver", 250, 163),
            ist("IST Championship", 16, "Lansing", "El Paso", 220, 193)]
    found = triggers(facts(rows, today=date(2026, 12, 17)))
    assert found[0].key == "ist-2027-ist-championship" and found[0].big


def test_unfinished_round_does_not_trigger():
    rows = [ist("IST Semifinals", 15, "Lansing", "Vancouver", 150, 100)]  # live scores, period not over
    assert triggers(facts(rows)) == []


def test_bracket_set_when_group_stage_ends():
    rows = [ist("Group Stage", 13, "Lansing", "Vegas", 300, 113),
            ist("IST Quarterfinals", 14, "Lansing", "Vegas")]
    found = triggers(facts(rows, today=date(2026, 12, 4)))
    assert [e.key for e in found] == ["ist-2027-bracket-set"]


def test_recent_trades_trigger_once_per_set_of_trades():
    one = triggers(facts([], trades=[{"id": "a", "date": "2026-12-09", "receives": {}}]))
    two = triggers(facts([], trades=[{"id": "a", "date": "2026-12-09", "receives": {}}]))
    assert one[0].type == "trade" and one[0].key == two[0].key


def test_no_routine_stories_in_the_offseason():
    assert routine_options(facts([], phase="Offseason")) == []
    kinds = [p.type for p in routine_options(facts([]))]
    assert kinds[:2] == ["power_rankings", "period_recap"] and "awards_watch" in kinds
