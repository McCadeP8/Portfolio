"""My 2027: a one-minute nightly check-in and a dashboard for the year."""
from __future__ import annotations

import hmac
import os
import time
from datetime import datetime, timedelta
from html import escape
from pathlib import Path
from uuid import uuid4

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

import logic
from defaults import AREAS, CADENCES, GOAL_FIELDS, GOOD_MOODS, HARD_MOODS, STARTER_GOALS
from store import LocalStore, SheetStore

HERE = Path(__file__).parent
FACES = {1: "😞", 2: "😕", 3: "😐", 4: "🙂", 5: "😄"}
AREA_ICONS = {"Self-care": "🪥", "Faith": "🙏", "Personal": "💪", "Work": "💼", "Financial": "💰"}
STATUS_ICONS = {"Done": "✓", "On pace": "●", "Behind": "▲", "No target": "○"}

st.set_page_config(page_title="My 2027", page_icon="🚀", layout="centered")

LIGHT = st.context.theme.type == "light"
INK, MUTED = ("#191919", "#666666") if LIGHT else ("#efefef", "#9c9c9c")
GRID, SURFACE = ("#e7e7e7", "#ffffff") if LIGHT else ("#303030", "#191919")
BLUE, ORANGE = ("#257de0", "#f47230") if LIGHT else ("#338ced", "#e76624")
RAMP = ["#84b9f3", "#257de0", "#0e3d7e"] if LIGHT else ["#1757ac", "#519ced", "#cce3fd"]
GOOD, WARN = ("#006c10", "#a35a00") if LIGHT else ("#53c556", "#fbb315")

st.html(f"""<style>
.block-container {{ max-width: 680px; padding: 3.5rem 1rem 5rem; }}
[data-testid="stForm"] {{ border: 0; padding: 0; }}
[data-testid="stForm"] button[kind^="pills"], [data-testid="stForm"] button[kind^="segmented"] {{ min-height: 44px; }}
[data-testid="stFormSubmitButton"] button {{ min-height: 54px; font-weight: 700; }}
.tiles {{ display: grid; grid-template-columns: 1fr 1fr; gap: 10px; }}
.tile, .goal {{ background: {SURFACE}; border: 1px solid {GRID}; border-radius: 12px; padding: 12px 14px; }}
.tile b {{ display: block; font-size: 1.7rem; line-height: 1.25; color: {INK}; }}
.tile span, .goal small {{ color: {MUTED}; font-size: .82rem; }}
.goal {{ margin-bottom: 8px; }}
.goal .top {{ display: flex; justify-content: space-between; gap: 12px; color: {INK}; font-weight: 600; }}
.goal .top span {{ white-space: nowrap; font-variant-numeric: tabular-nums; }}
.bar {{ height: 8px; border-radius: 4px; background: {GRID}; margin: 8px 0 6px; overflow: hidden; }}
.bar i {{ display: block; height: 100%; border-radius: 4px; background: {BLUE}; }}
.note {{ background: {SURFACE}; border-left: 3px solid {BLUE}; border-radius: 6px; padding: 10px 14px; margin-bottom: 8px; color: {INK}; }}
.note small {{ color: {MUTED}; display: block; }}
</style>""")


# ---------- private access and storage ----------

def secret(name, default=None):
    try:
        return st.secrets.get(name, default)
    except FileNotFoundError:
        return default


@st.cache_resource
def failed_logins():
    return {"count": 0, "until": 0.0}


def require_password():
    expected = secret("app_password")
    has_sheet = bool(secret("gcp_service_account") and secret("sheet_url"))
    hosted = str(HERE).replace("\\", "/").startswith("/mount/src")
    if (hosted or has_sheet) and not expected:
        st.error("Add app_password to this app's secrets before using it. Without one, anyone could open your data.")
        st.stop()
    if hosted and not has_sheet:
        st.error("Connect your Google Sheet in this app's secrets first. Streamlit Cloud erases local files.")
        st.stop()
    if not expected or st.session_state.get("unlocked"):
        return
    st.title("My 2027")
    with st.form("login"):
        typed = st.text_input("Password", type="password", autocomplete="current-password")
        submitted = st.form_submit_button("Open", type="primary", width="stretch")
    if submitted:
        fails = failed_logins()
        if time.time() < fails["until"]:
            st.error("Too many tries. Wait five minutes.")
        elif hmac.compare_digest(typed.encode(), str(expected).encode()):
            fails["count"] = 0
            st.session_state["unlocked"] = True
            st.rerun()
        else:
            fails["count"] += 1
            if fails["count"] >= 10:
                fails.update(count=0, until=time.time() + 300)
            st.error("That password didn't match.")
    st.stop()


@st.cache_resource
def get_store():
    if secret("gcp_service_account") and secret("sheet_url"):
        return SheetStore.connect(secret("gcp_service_account"), secret("sheet_url"))
    return LocalStore(os.environ.get("MY_2027_DATA", HERE / "data" / "my_2027.json"))


@st.cache_data(ttl=600, show_spinner="Loading your year...")
def read_table(table):
    return get_store().read(table)


def save(table, key, rows):
    """True when saved. On failure the form keeps what was typed so it can be sent again."""
    try:
        get_store().upsert(table, key, rows)
    except Exception as error:
        st.error(f"That didn't save, so nothing changed. Check your connection and try again. ({type(error).__name__})")
        return False
    read_table.clear()
    return True


# ---------- small display helpers ----------

def amount(value, unit, with_unit=True):
    if unit == "$":
        return f"-${abs(value):,.0f}" if value < 0 else f"${value:,.0f}"
    return f"{value:,.10g}" + (f" {unit}" if with_unit and unit else "")


def goal_card(goal, df, day):
    p = logic.progress(goal, df, day)
    icon = AREA_ICONS.get(goal["area"], "🎯")
    if p["status"] == "No target":
        figures, detail = amount(p["value"], goal["unit"]), "No target yet. Set one on the Goals page."
    else:
        figures = f"{amount(p['value'], goal['unit'], False)} of {amount(p['target'], goal['unit'])}"
        left = max(p["target"] - p["value"], 0)
        detail = "Target hit"
        if p["status"] != "Done":
            days = p["days_left"]
            detail = f"{p['status']} · {amount(left, goal['unit'])} to go · {days} day{'s' if days != 1 else ''} left"
            if goal["unit"] == "$" and days > 31:
                detail = f"{p['status']} · about {amount(left / (days / 30.4), '$')} a month to get there"
    color = {"Done": GOOD, "Behind": WARN}.get(p["status"], BLUE)
    return f"""<div class="goal"><div class="top"><div>{icon} {escape(goal['name'])}</div><span>{escape(figures)}</span></div>
<div class="bar"><i style="width:{p['pct'] * 100:.1f}%"></i></div>
<small><span style="color:{color}">{STATUS_ICONS[p['status']]}</span> {escape(detail)}</small></div>"""


def chart(fig, height, key):
    fig.update_layout(height=height, margin=dict(l=0, r=8, t=8, b=0), showlegend=False, dragmode=False,
                      paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)", font=dict(color=MUTED, size=12),
                      hoverlabel=dict(bgcolor=SURFACE, bordercolor=GRID, font=dict(color=INK)))
    fig.update_xaxes(fixedrange=True, automargin=True)
    fig.update_yaxes(fixedrange=True, automargin=True, zeroline=False)
    st.plotly_chart(fig, width="stretch", theme=None, key=key, config={"displayModeBar": False, "scrollZoom": False})


# ---------- pages ----------

def tonight_page(df, goals, today):
    day = st.date_input("Night", value=today, min_value=logic.START, max_value=today, format="MM/DD/YYYY",
                        help="Missed a night? Pick it here and fill it in.")
    saved = df.loc[day] if day in df.index else None
    flash = st.session_state.pop("flash", None)
    if saved is not None and not flash:
        st.info("This night is saved. Change anything and save again to update it.")

    def was(col, default=None):
        if saved is None or col not in saved.index or pd.isna(saved[col]):
            return default
        return saved[col]

    previous = day - timedelta(days=1)
    plan = df.loc[previous, "tomorrow"] if previous in df.index else ""
    daily = [g for g in goals if g["active"] and g["measure"] == "check"]
    numbers = [g for g in goals if g["active"] and g["measure"] == "number"]
    row = {"date": day.isoformat()}
    key = day.isoformat()

    with st.form(f"checkin-{key}"):
        st.subheader("How was today?")

        def scale(col, label, icons=None):
            default = was(col)
            row[col] = st.segmented_control(label, [1, 2, 3, 4, 5], default=int(default) if default in (1, 2, 3, 4, 5) else None,
                                            format_func=(lambda n, i=icons: i[n] if i else str(n)),
                                            key=f"{key}-{col}", width="stretch")

        scale("mood", "Mood", FACES)
        scale("energy", "Energy, low to high")
        scale("stress", "Stress, low to high")
        words = [w for w in was("moods", "").split(", ") if w]
        options = GOOD_MOODS + HARD_MOODS + [w for w in words if w not in GOOD_MOODS + HARD_MOODS]
        picked = st.pills("What moods were you in?", options, default=words, selection_mode="multi", key=f"{key}-moods")

        st.subheader("Tap everything you did")
        if plan:
            st.html(f'<div class="note"><small>Your one thing for today was</small>{escape(plan)}</div>')
            row["followed_through"] = int(st.toggle("I got it done", value=bool(was("followed_through", 0)), key=f"{key}-ft"))
        done, day_off = {}, False
        for area in AREAS:
            mine = {g["id"]: g for g in daily if g["area"] == area}
            if not mine:
                continue
            chosen = st.pills(f"{AREA_ICONS[area]} {area}", list(mine), selection_mode="multi",
                              default=[i for i in mine if was(f"h_{i}", 0) == 1],
                              format_func=lambda i, m=mine: m[i]["name"], key=f"{key}-{area}")
            done.update({i: i in chosen for i in mine})
            if any(g["days"] == "weekdays" for g in mine.values()):
                if day.weekday() < 5:
                    day_off = day_off or st.toggle("Day off, don't count what I skipped", value=bool(was("day_off", 0)),
                                                   key=f"{key}-off-{area}")
                else:
                    st.caption("It's the weekend, so these only count if you tap them.")

        if numbers:
            with st.expander("Add to your totals", expanded=any(was(f"n_{g['id']}", 0) for g in numbers)):
                st.caption("Just today's amounts. The app adds them up.")
                for g in numbers:
                    money = g["unit"] == "$"
                    row[f"n_{g['id']}"] = st.number_input(
                        f"{g['name']} ({g['unit']})" if g["unit"] else g["name"], value=float(was(f"n_{g['id']}", 0)),
                        min_value=None if money else 0.0, step=25.0 if money else 1.0, format="%.2f" if money else "%g",
                        key=f"{key}-n-{g['id']}")

        st.subheader("Food and digestion")
        row["food"] = st.text_area("What did you eat today?", value=was("food", ""), key=f"{key}-food", max_chars=1500,
                                   height=110, placeholder="Breakfast, lunch, dinner, snacks, drinks")
        scale("digestion", "How was your digestion? Rough to great")
        row["digestion_note"] = st.text_area("Anything to note about it?", value=was("digestion_note", ""), max_chars=1000,
                                             key=f"{key}-digestion_note", height=80, placeholder="Bloating, heartburn, timing, or all good")

        st.subheader("Close out the day")
        row["win"] = st.text_input("Best thing about today", value=was("win", ""), key=f"{key}-win", max_chars=300)
        row["tomorrow"] = st.text_input("One thing that would make tomorrow great", value=was("tomorrow", ""),
                                        key=f"{key}-tomorrow", max_chars=300)
        submitted = st.form_submit_button("Save my night", type="primary", width="stretch")

    if flash:
        st.success(flash)  # right under the button, where you are looking

    if submitted:
        row = {k: "" if v is None else v for k, v in row.items()}
        row["moods"] = ", ".join(picked)
        row["day_off"] = int(day_off)
        row["saved_at"] = datetime.now().astimezone().isoformat(timespec="seconds")
        for g in daily:
            row[f"h_{g['id']}"] = logic.habit_value(g, day, done.get(g["id"], False), day_off)
        if save("checkins", "date", [row]):
            fresh = logic.checkin_frame(read_table("checkins"), goals)
            current, _ = logic.streaks(fresh, today)
            hit = sum(done.values())
            st.session_state["flash"] = f"Saved. {hit} habit{'s' if hit != 1 else ''} done, {current}-night streak."
            st.rerun()


def dashboard_page(df, goals, today):
    df = df[df.index <= today]
    if df.empty:
        st.subheader("Your year starts tonight")
        st.write("Save your first check-in and this page starts filling in. Charts show up after three nights.")
    current, best = logic.streaks(df, today)
    week, before = logic.window_mean(df, "score", today), logic.window_mean(df, "score", today, back=7)
    mood = logic.window_mean(df, "mood", today)
    change = "habits done, last 7 days"
    if week is not None and before is not None:
        points = round(week - before)
        change = f"habits done, {f'{points:+d} pts vs' if points else 'same as'} prior 7 days"
    elapsed = (today - logic.START).days + 1
    st.html(f"""<div class="tiles">
<div class="tile"><b>{current} 🔥</b><span>night streak, best {best}</span></div>
<div class="tile"><b>{'–' if week is None else f'{week:.0f}%'}</b><span>{change}</span></div>
<div class="tile"><b>{'–' if mood is None else f'{mood:.1f} {FACES[min(max(round(mood), 1), 5)]}'}</b><span>average mood out of 5, last 7 days</span></div>
<div class="tile"><b>{len(df)} of {elapsed}</b><span>nights checked in</span></div></div>""")

    active = [g for g in goals if g["active"]]
    for cadence, title in [("Weekly", "This week"), ("Monthly", "This month"), ("Yearly", "This year")]:
        mine = [g for g in active if g["cadence"] == cadence]
        if mine:
            st.subheader(title)
            st.html("".join(goal_card(g, df, today) for g in mine))

    if len(df) >= 3:
        st.subheader("Every day of 2027")
        st.caption("Share of habits done. Brighter is better." if not LIGHT else "Share of habits done. Darker is better.")
        months = [pd.Timestamp(2027, m, 1).strftime("%b") for m in range(1, 13)]
        grid, tips = [[None] * 31 for _ in months], [[""] * 31 for _ in months]
        for d, score in df["score"].dropna().items():
            grid[d.month - 1][d.day - 1] = score
            tips[d.month - 1][d.day - 1] = f"{d:%a, %b} {d.day}<br>{score:.0f}% of habits"
        fig = go.Figure(go.Heatmap(z=[[0] * pd.Timestamp(2027, m, 1).days_in_month for m in range(1, 13)], x=list(range(1, 32)),
                                   y=months, colorscale=[[0, GRID], [1, GRID]], showscale=False, xgap=2, ygap=2, hoverinfo="skip"))
        fig.add_heatmap(z=grid, x=list(range(1, 32)), y=months, text=tips, hovertemplate="%{text}<extra></extra>",
                        zmin=0, zmax=100, xgap=2, ygap=2, hoverongaps=False, showscale=False,
                        colorscale=[[0, RAMP[0]], [0.5, RAMP[1]], [1, RAMP[2]]])
        fig.update_yaxes(autorange="reversed", showgrid=False)
        fig.update_xaxes(showgrid=False, tickvals=[1, 5, 10, 15, 20, 25, 30])
        chart(fig, 290, "year")

        st.subheader("How you've felt")
        metric = st.segmented_control("Show", ["Mood", "Energy", "Stress", "Digestion"], default="Mood", label_visibility="collapsed") or "Mood"
        series = df[metric.lower()].dropna()
        if len(series):
            dates = pd.to_datetime(pd.Index(series.index))
            average = pd.Series(series.values, index=dates).rolling("7D").mean()
            fig = go.Figure(go.Scatter(x=dates, y=series.values, mode="markers", marker=dict(size=8, color=MUTED, opacity=.45),
                                       hovertemplate="%{x|%b %-d}: %{y:.0f}<extra></extra>"))
            fig.add_scatter(x=average.index, y=average.values, mode="lines", line=dict(width=2, color=BLUE),
                            hovertemplate="7-day average %{y:.1f}<extra></extra>")
            fig.update_yaxes(range=[0.7, 5.3], tickvals=[1, 2, 3, 4, 5], gridcolor=GRID)
            fig.update_xaxes(showgrid=False, tickformat="%b %-d", nticks=5)
            chart(fig, 220, "feel")
            st.caption("Dots are each night. The line is the 7-day average.")

        st.subheader("Habit hit rate, last 30 days")
        recent = df[df.index > today - timedelta(days=30)]
        daily = [g for g in active if g["measure"] == "check"]
        rates = [(g["name"], recent[logic.column(g)].dropna()) for g in daily]
        rates = sorted([(n, s.mean() * 100, int(s.sum()), len(s)) for n, s in rates if len(s)], key=lambda r: r[1])
        if rates:
            fig = go.Figure(go.Bar(x=[r[1] for r in rates], y=[r[0] for r in rates], orientation="h", marker=dict(color=BLUE, cornerradius=4),
                                   text=[f"{r[1]:.0f}%" for r in rates], textposition="outside", textfont=dict(color=INK), cliponaxis=False,
                                   customdata=[[r[2], r[3]] for r in rates], hovertemplate="%{y}<br>%{customdata[0]} of %{customdata[1]} days<extra></extra>"))
            fig.update_xaxes(range=[0, 115], visible=False, zeroline=False)
            fig.update_yaxes(showgrid=False, tickfont=dict(color=INK), ticksuffix="  ")
            fig.update_layout(bargap=.45)
            chart(fig, 30 * len(rates) + 20, "rates")

        st.subheader("What lifts your mood")
        lift = logic.mood_lift(df, daily)
        if lift:
            size = max(0.5, max(abs(r["lift"]) for r in lift)) * 1.35
            fig = go.Figure(go.Bar(x=[r["lift"] for r in lift], y=[r["name"] for r in lift], orientation="h",
                                   marker=dict(color=[BLUE if r["lift"] >= 0 else ORANGE for r in lift], cornerradius=4),
                                   text=[f"{r['lift']:+.1f}" if abs(r["lift"]) >= .05 else "0" for r in lift], textposition="outside", textfont=dict(color=INK), cliponaxis=False,
                                   customdata=[[r["yes"], r["no"]] for r in lift],
                                   hovertemplate="%{y}<br>%{x:+.2f} mood points<br>%{customdata[0]} days done, %{customdata[1]} missed<extra></extra>"))
            fig.update_xaxes(range=[-size, size], showgrid=False, showticklabels=False, zeroline=True, zerolinecolor=MUTED)
            fig.update_yaxes(showgrid=False, tickfont=dict(color=INK), ticksuffix="  ")
            fig.update_layout(bargap=.45)
            chart(fig, 30 * len(lift) + 20, "lift")
            st.caption("Mood points on days you did it, compared with days you didn't. A pattern to notice, not proof of cause.")
        else:
            st.caption("Shows up once a habit has at least 5 days done and 5 days missed.")

        counts = pd.Series([w for text in recent["moods"] for w in text.split(", ") if w]).value_counts()
        if len(counts):
            st.subheader("Your moods, last 30 days")
            st.write(" · ".join(f"{word} {n}" for word, n in counts.items()))

    meals = df[(df["food"].str.strip() != "") | (df["digestion_note"].str.strip() != "") | df["digestion"].notna()].iloc[::-1]
    if len(meals):
        st.subheader("Food and digestion")
        cards = []
        for d, entry in meals.iterrows():
            rating = "" if pd.isna(entry["digestion"]) else f" · digestion {entry['digestion']:.0f} of 5"
            note = f"<small>{escape(entry['digestion_note'])}</small>" if entry["digestion_note"].strip() else ""
            cards.append(f'<div class="note"><small>{d:%a, %b} {d.day}{rating}</small>{escape(entry["food"])}{note}</div>')
        rough = [card for card, value in zip(cards, meals["digestion"]) if value <= 2]
        st.html("".join(cards[:3]))
        if len(cards) > 3:
            with st.expander("Earlier days"):
                st.html("".join(cards[3:]))
        if rough:
            with st.expander(f"Rough days only ({len(rough)})"):
                st.html("".join(rough))

    wins = df[df["win"].str.strip() != ""]["win"].iloc[::-1]
    if len(wins):
        st.subheader("Win jar")
        cards = [f'<div class="note"><small>{d:%a, %b} {d.day}</small>{escape(text)}</div>' for d, text in wins.items()]
        st.html("".join(cards[:5]))
        if len(cards) > 5:
            with st.expander(f"All {len(cards)} wins"):
                st.html("".join(cards[5:]))
    if len(df):
        with st.expander("All entries as a table"):
            names = {logic.column(g): g["name"] for g in goals if logic.column(g)}
            table = df.rename(columns=names).iloc[::-1]
            st.dataframe(table.loc[:, ~table.columns.duplicated()], width="stretch")


def goals_page(df, goals, today):
    unset = [g for g in goals if g["active"] and g["measure"] != "check" and g["target"] <= 0]
    if unset:
        st.subheader("Set these targets first")
        with st.form("targets"):
            values = {g["id"]: st.number_input(f"{g['name']}, {g['cadence'].lower()} target ({g['unit']})", min_value=0.0,
                                               step=100.0 if g["unit"] == "$" else 1.0, format="%.0f") for g in unset}
            if st.form_submit_button("Save targets", type="primary", width="stretch"):
                rows = [{"id": i, "target": v} for i, v in values.items() if v > 0]
                if rows and save("goals", "id", rows):
                    st.rerun()

    area = st.pills("Area", ["All"] + AREAS, default="All", label_visibility="collapsed") or "All"
    shown = [g for g in goals if g["active"] and area in ("All", g["area"])]
    for cadence in CADENCES:
        mine = [g for g in shown if g["cadence"] == cadence]
        if not mine:
            continue
        st.subheader(cadence)
        if cadence != "Daily":
            st.html("".join(goal_card(g, df, today) for g in mine))
            continue
        start, _ = logic.period("Weekly", today)
        cards = []
        for g in mine:
            values = df[(df.index >= start) & (df.index <= today)][logic.column(g)].dropna()
            pct = values.mean() * 100 if len(values) else 0
            when = "Weekdays" if g["days"] == "weekdays" else "Every day"
            cards.append(f'<div class="goal"><div class="top"><div>{AREA_ICONS.get(g["area"], "🎯")} {escape(g["name"])}</div>'
                         f'<span>{int(values.sum())} of {len(values)}</span></div><div class="bar"><i style="width:{pct:.0f}%"></i></div>'
                         f"<small>{when} · nights logged this week</small></div>")
        st.html("".join(cards))

    st.subheader("Make it yours")
    habits = {g["id"]: g["name"] for g in goals if g["measure"] == "check" and g["active"]}
    with st.expander("Change or retire a goal"):
        by_id = {g["id"]: g for g in goals}
        pick = st.selectbox("Goal", list(by_id), format_func=lambda i: f"{by_id[i]['name']} ({by_id[i]['cadence'].lower()})"
                            + ("" if by_id[i]["active"] else ", retired"))
        g = by_id[pick]
        with st.form(f"edit-{pick}"):
            change = {"id": pick, "name": st.text_input("Name", g["name"], max_chars=60).strip()}
            if g["measure"] == "check":
                weekdays = st.toggle("Only expected on weekdays", g["days"] == "weekdays")
                change["days"] = "weekdays" if weekdays else "every"
            else:
                change["target"] = st.number_input(f"Target ({g['unit']})", min_value=0.0, value=float(g["target"]), format="%g")
            change["active"] = int(st.toggle("Active", g["active"], help="Retired goals keep their history."))
            if st.form_submit_button("Save changes", width="stretch"):
                if not change["name"]:
                    st.error("Give the goal a name.")
                elif save("goals", "id", [change]):
                    st.rerun()
    with st.expander("Add a goal"):
        cadence = st.selectbox("How often", CADENCES)
        kind = "check"
        if cadence != "Daily":
            kind = st.radio("How to measure it", ["habit", "number"],
                            format_func={"habit": "Count days I do a daily habit", "number": "Add up a number I log"}.get)
        with st.form(f"add-{cadence}-{kind}", clear_on_submit=True):
            new = dict.fromkeys(GOAL_FIELDS, "")
            new.update(cadence=cadence, measure=kind, active=1)
            new["name"] = st.text_input("Name", max_chars=60).strip()
            new["area"] = st.selectbox("Area", AREAS)
            if kind == "check":
                new["days"] = "weekdays" if st.toggle("Only expected on weekdays") else "every"
            else:
                if kind == "habit":
                    new["habit_id"] = st.selectbox("Habit", list(habits), format_func=habits.get)
                    new["unit"] = "days"
                else:
                    new["unit"] = st.text_input("Unit", placeholder="$, miles, books", max_chars=20).strip()
                new["target"] = st.number_input("Target", min_value=0.0, format="%g")
            if st.form_submit_button("Add goal", type="primary", width="stretch"):
                if not new["name"]:
                    st.error("Give the goal a name.")
                else:
                    new["id"] = f"g{uuid4().hex[:8]}"
                    if save("goals", "id", [new]):
                        st.rerun()


# ---------- run ----------

require_password()
try:
    goal_rows = read_table("goals")
    if not goal_rows:
        get_store().upsert("goals", "id", STARTER_GOALS)
        read_table.clear()
        goal_rows = read_table("goals")
    checkin_rows = read_table("checkins")
except Exception as error:
    st.error(f"Couldn't open your data ({type(error).__name__}). Check that the Sheet is shared with the service account "
             "email as an Editor, then reload.")
    st.stop()

all_goals = logic.clean_goals(goal_rows)
checkins = logic.checkin_frame(checkin_rows, all_goals)
today = logic.today_in(secret("timezone", "America/Denver"))

st.title("My 2027")
PAGES = {"Tonight": tonight_page, "Dashboard": dashboard_page, "Goals": goals_page}
view = st.segmented_control("Page", list(PAGES), default="Tonight", key="view", label_visibility="collapsed", width="stretch")
if not get_store().private_cloud:
    st.caption("Saving to this computer only. Connect your Google Sheet to use it from your phone.")
PAGES[view or "Tonight"](checkins, all_goals, today)
