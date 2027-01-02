import sys
from datetime import date, datetime, timedelta
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import logic
from defaults import STARTER_GOALS
from store import LocalStore, SheetStore

GOALS = logic.clean_goals(STARTER_GOALS)
BY_ID = {g["id"]: g for g in GOALS}


class FakeWorksheet:
    def __init__(self, title, rows, cols):
        self.title, self.row_count, self.col_count, self.cells = title, rows, cols, []

    def get_all_values(self):
        return [[str(c) for c in row] for row in self.cells]

    def resize(self, rows, cols):
        self.row_count, self.col_count = rows, cols

    def batch_update(self, updates, value_input_option):
        assert value_input_option == "RAW"
        for u in updates:
            i = int(u["range"][1:]) - 1
            assert i < self.row_count and len(u["values"][0]) <= self.col_count
            while len(self.cells) <= i:
                self.cells.append([])
            self.cells[i] = list(u["values"][0])


class FakeBook:
    def __init__(self):
        self.tabs = []

    def worksheets(self):
        return self.tabs

    def add_worksheet(self, title, rows, cols):
        self.tabs.append(FakeWorksheet(title, rows, cols))
        return self.tabs[-1]


@pytest.fixture(params=["local", "sheet"])
def store(request, tmp_path):
    return LocalStore(tmp_path / "x.json") if request.param == "local" else SheetStore(FakeBook())


def frame(rows):
    return logic.checkin_frame(rows, GOALS)


def test_upsert_updates_appends_and_adds_columns(store):
    store.upsert("checkins", "date", [{"date": "2027-01-01", "mood": 3}])
    store.upsert("checkins", "date", [{"date": "2027-01-02", "mood": 4, "h_new": 1}])
    store.upsert("checkins", "date", [{"date": "2027-01-01", "mood": 5}])
    rows = store.read("checkins")
    assert [str(r["mood"]) for r in rows] == ["5", "4"]
    assert str(rows[1]["h_new"]) == "1"


def test_partial_goal_update_keeps_other_fields(store):
    store.upsert("goals", "id", STARTER_GOALS)
    store.upsert("goals", "id", [{"id": "y_saved", "target": 5000}])
    goals = {g["id"]: g for g in logic.clean_goals(store.read("goals"))}
    assert goals["y_saved"]["target"] == 5000 and goals["y_saved"]["name"] == "Money saved"
    assert len(goals) == len(STARTER_GOALS)


def test_sheet_grows_and_matches_hand_edited_dates():
    store = SheetStore(FakeBook())
    ws = store._sheet("checkins")
    ws.row_count, ws.col_count = 2, 2
    store.upsert("checkins", "date", [{"date": f"2027-01-0{i}", "a": 1, "b": 2} for i in range(1, 6)])
    ws.cells[1][0] = "1/1/2027"
    store.upsert("checkins", "date", [{"date": "2027-01-01", "a": 9}])
    assert len(store.read("checkins")) == 5 and str(ws.cells[1][1]) == "9"


def test_late_night_belongs_to_previous_day():
    assert logic.today_in("America/Denver", datetime(2027, 3, 5, 0, 30)) == date(2027, 3, 4)
    assert logic.today_in("America/Denver", datetime(2027, 3, 5, 4, 0)) == date(2027, 3, 5)
    assert logic.today_in("America/Denver", datetime(2027, 1, 1, 1, 0)) == date(2027, 1, 1)


def test_unexpected_habits_never_hurt_the_score():
    work, sat, mon = BY_ID["deep_work"], date(2027, 1, 2), date(2027, 1, 4)
    assert logic.habit_value(work, sat, False) == ""
    assert logic.habit_value(work, sat, True) == 1
    assert logic.habit_value(work, mon, False) == 0
    assert logic.habit_value(work, mon, False, day_off=True) == ""
    df = frame([{"date": "2027-01-02", "h_workout": 1, "h_read": 0, "h_deep_work": ""}])
    assert df["score"].iloc[0] == 50


def test_periods_and_short_first_week():
    assert logic.period("Weekly", date(2027, 1, 1)) == (date(2027, 1, 1), date(2027, 1, 3))
    assert logic.period("Monthly", date(2027, 2, 10)) == (date(2027, 2, 1), date(2027, 2, 28))
    assert logic.period("Monthly", date(2027, 12, 31)) == (date(2027, 12, 1), date(2027, 12, 31))
    assert logic.progress(BY_ID["w_workout"], frame([]), date(2027, 1, 1))["target"] == 2
    assert logic.progress(BY_ID["w_workout"], frame([]), date(2027, 1, 5))["target"] == 4


def test_progress_sums_only_its_period_and_sets_status():
    rows = [{"date": f"2027-01-{d:02d}", "h_workout": 1, "n_y_saved": 100} for d in range(4, 12)]
    df = frame(rows)
    week = logic.progress(BY_ID["w_workout"], df, date(2027, 1, 11))
    assert week["value"] == 1 and week["status"] == "On pace"
    assert logic.progress(BY_ID["w_workout"], df, date(2027, 1, 10))["status"] == "Done"
    assert logic.progress(BY_ID["w_workout"], frame([]), date(2027, 1, 8))["status"] == "Behind"
    assert logic.progress(BY_ID["y_saved"], df, date(2027, 1, 11))["status"] == "No target"
    money = {**BY_ID["y_saved"], "target": 36500}
    p = logic.progress(money, df, date(2027, 1, 11))
    assert p["value"] == 800 and p["expected"] == pytest.approx(1000) and p["status"] == "Behind"


def test_streak_survives_until_tonight_is_missed():
    df = frame([{"date": d} for d in ["2027-01-01", "2027-01-02", "2027-01-03", "2027-01-05", "2027-01-06"]])
    assert logic.streaks(df, date(2027, 1, 7)) == (2, 3)
    assert logic.streaks(df, date(2027, 1, 8)) == (0, 3)


def test_mood_lift_needs_enough_days():
    rows = [{"date": f"2027-01-{d:02d}", "mood": 5 if d % 2 else 3, "h_workout": d % 2} for d in range(1, 11)]
    assert logic.mood_lift(frame(rows), [BY_ID["workout"]])[0]["lift"] == 2
    assert logic.mood_lift(frame(rows[:8]), [BY_ID["workout"]]) == []


def app(tmp_path, monkeypatch, view="Tonight", rows=(), **secrets):
    path = tmp_path / "app.json"
    monkeypatch.setenv("MY_2027_DATA", str(path))
    if rows:
        LocalStore(path).upsert("checkins", "date", rows)
    import streamlit as st
    st.cache_data.clear()
    st.cache_resource.clear()
    at = AppTest.from_file(str(ROOT / "app.py"), default_timeout=30)
    at.session_state["view"] = view
    for k, v in secrets.items():
        at.secrets[k] = v
    return at, path


SAMPLE = [{"date": (date(2027, 1, 1) + timedelta(days=i)).isoformat(), "mood": 1 + i % 5, "energy": 3, "stress": "",
           "moods": "Happy, Calm", "win": "<b>$5 & $6</b>", "food": "Eggs <i>& toast", "digestion": 1 + i % 5, "digestion_note": "ok", "tomorrow": "x", "h_workout": i % 2, "n_y_saved": 50} for i in range(40)]


@pytest.mark.parametrize("view", ["Tonight", "Dashboard", "Goals"])
@pytest.mark.parametrize("rows", [(), SAMPLE[:1], SAMPLE])
def test_pages_render(tmp_path, monkeypatch, view, rows):
    monkeypatch.setattr(logic, "today_in", lambda tz: date(2027, 2, 9))
    at, _ = app(tmp_path, monkeypatch, view, rows)
    at.run()
    assert not at.exception and not at.error


def test_password_gate_hides_everything(tmp_path, monkeypatch):
    at, path = app(tmp_path, monkeypatch, app_password="test-only-pass")
    at.run()
    assert len(at.text_input) == 1 and not path.exists()
    at.text_input[0].set_value("wrong")
    at.button[0].click().run()
    assert at.error and not path.exists()
    at.text_input[0].set_value("test-only-pass")
    at.button[0].click().run()
    assert not at.error and len(at.text_input) > 1


def test_sheet_without_password_is_refused(tmp_path, monkeypatch):
    at, _ = app(tmp_path, monkeypatch, sheet_url="https://example.test", gcp_service_account={"type": "x"})
    at.run()
    assert "app_password" in at.error[0].value


def test_submitting_saves_the_night(tmp_path, monkeypatch):
    monkeypatch.setattr(logic, "today_in", lambda tz: date(2027, 1, 2))
    at, path = app(tmp_path, monkeypatch)
    at.run()
    next(t for t in at.text_input if t.label.startswith("Best thing")).set_value("Shipped it")
    next(t for t in at.text_area if t.label.startswith("What did you eat")).set_value("Eggs\nTacos")
    for group in at.button_group:  # AppTest can only resend button groups whose value is a list
        if not isinstance(group.value, list):
            group.set_value([] if group.value is None else [group.value])
    next(b for b in at.button if b.label == "Save my night").click().run()
    assert not at.exception and "1-night streak" in at.success[0].value
    row = LocalStore(path).read("checkins")[0]
    assert row["food"] == "Eggs\nTacos" and row["digestion"] == "" and row["digestion_note"] == ""
    assert row["win"] == "Shipped it" and row["h_workout"] == 0 and row["h_deep_work"] == ""
