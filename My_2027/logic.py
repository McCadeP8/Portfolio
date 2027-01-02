"""Dates, scores, streaks and goal progress. No Streamlit in here, so it is easy to test."""
from __future__ import annotations

import math
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

import pandas as pd

START, END = date(2027, 1, 1), date(2027, 12, 31)
ROLLOVER_HOURS = 4  # a 12:30am check-in belongs to the night before


def today_in(tz, now=None):
    now = now or datetime.now(ZoneInfo(tz))
    return min(max((now - timedelta(hours=ROLLOVER_HOURS)).date(), START), END)


def to_number(value):
    text = str(value).strip().replace(",", "").replace("$", "")
    text = {"true": "1", "yes": "1", "false": "0", "no": "0"}.get(text.lower(), text)
    try:
        number = float(text)
        return number if math.isfinite(number) else None
    except ValueError:
        return None


def clean_goals(rows):
    goals = []
    for row in rows:
        goal = {**dict.fromkeys(["id", "name", "area", "cadence", "measure", "unit", "habit_id", "days"], ""), **row}
        goal["target"] = to_number(goal.get("target")) or 0
        goal["active"] = to_number(goal.get("active", 1)) != 0
        if goal["id"] and goal["name"]:
            goals.append(goal)
    return goals


def checkin_frame(rows, goals):
    """One row per day, indexed by date, with a 0-100 score from the daily habits."""
    df = pd.DataFrame(rows)
    for col in ["date", "mood", "energy", "stress", "digestion", "followed_through", "day_off"]:
        if col not in df:
            df[col] = None
    for col in ["moods", "win", "tomorrow", "food", "digestion_note"]:
        df[col] = df[col].fillna("").astype(str) if col in df else ""
    parsed = [pd.to_datetime(v, errors="coerce") for v in df["date"]]
    df["date"] = [None if pd.isna(p) else p.date() for p in parsed]
    df = df[df["date"].notna()].drop_duplicates("date", keep="last").set_index("date").sort_index()
    for goal in goals:
        col = column(goal)
        if col and col not in df:
            df[col] = None
    numeric = ["mood", "energy", "stress", "digestion", "followed_through", "day_off"]
    numeric += [c for c in df.columns if c.startswith(("h_", "n_"))]
    for col in numeric:
        df[col] = pd.to_numeric(df[col].map(to_number), errors="coerce").astype(float)
    habits = [c for c in df.columns if c.startswith("h_")]
    df["score"] = df[habits].mean(axis=1) * 100 if habits else float("nan")
    return df


def column(goal):
    return {"check": "h_", "number": "n_"}.get(goal["measure"], "") + goal["id"] if goal["measure"] != "habit" else ""


def is_scheduled(goal, day, day_off=False):
    return goal["days"] != "weekdays" or (day.weekday() < 5 and not day_off)


def habit_value(goal, day, done, day_off=False):
    """1 done, 0 missed, blank when it was not expected that day, so it never hurts the score."""
    if done:
        return 1
    return 0 if is_scheduled(goal, day, day_off) else ""


def period(cadence, day):
    if cadence == "Weekly":
        start = day - timedelta(days=day.weekday())
        end = start + timedelta(days=6)
    elif cadence == "Monthly":
        start = day.replace(day=1)
        end = (start + timedelta(days=32)).replace(day=1) - timedelta(days=1)
    else:
        start, end = START, END
    return max(start, START), min(end, END)


def progress(goal, df, day):
    """Value, target and status for the week, month or year that contains `day`."""
    start, end = period(goal["cadence"], day)
    length = (end - start).days + 1
    target = goal["target"]
    if goal["cadence"] == "Weekly" and length < 7:
        target = math.ceil(target * length / 7)  # the short weeks at each end of the year
    col = f"h_{goal['habit_id']}" if goal["measure"] == "habit" else column(goal)
    window = df[(df.index >= start) & (df.index <= min(end, day))]
    value = float(window[col].sum()) if col in window else 0.0
    # Pace only counts finished days, so you are never "behind" before tonight's check-in.
    expected = target * (day - start).days / length
    if goal["unit"] != "$":
        expected = math.floor(expected)
    if target <= 0:
        status = "No target"
    elif value >= target:
        status = "Done"
    else:
        status = "On pace" if value >= expected else "Behind"
    return dict(value=value, target=target, status=status, expected=expected, end=end,
                days_left=(end - day).days + 1, pct=min(max(value / target, 0), 1) if target > 0 else 0)


def streaks(df, day):
    """(current, best) run of nightly check-ins. Tonight not being done yet does not break it."""
    days = {d for d in df.index if d <= day}
    cursor = day if day in days else day - timedelta(days=1)
    current = 0
    while cursor in days:
        current += 1
        cursor -= timedelta(days=1)
    best = run = 0
    for d in sorted(days):
        run = run + 1 if d - timedelta(days=1) in days else 1
        best = max(best, run)
    return current, best


def window_mean(df, col, day, days=7, back=0):
    last = day - timedelta(days=back)
    part = df[(df.index <= last) & (df.index > last - timedelta(days=days))][col].dropna()
    return float(part.mean()) if len(part) else None


def mood_lift(df, habits, min_days=5):
    """Average mood on days a habit happened minus days it was missed."""
    rows = []
    for goal in habits:
        part = df[["mood", column(goal)]].dropna()
        yes, no = part[part[column(goal)] == 1]["mood"], part[part[column(goal)] == 0]["mood"]
        if len(yes) >= min_days and len(no) >= min_days:
            rows.append(dict(name=goal["name"], lift=yes.mean() - no.mean(), yes=len(yes), no=len(no)))
    return sorted(rows, key=lambda r: r["lift"])
