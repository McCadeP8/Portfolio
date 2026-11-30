from __future__ import annotations

import html
import json
from pathlib import Path

import altair as alt
import numpy as np
import pandas as pd
import streamlit as st

from nba_state_lab.config import CURRENT_SEASON

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data" / "processed"

st.set_page_config(page_title="NBA State Lab", page_icon="🏀", layout="wide")

st.markdown(
    """
    <style>
    .stApp { background: #07111f; color: #f5f7fb; }
    [data-testid="stSidebar"] { background: #0b1727; }
    .hero { padding: 1.2rem 1.4rem; border: 1px solid #20344c; border-radius: 16px; margin-bottom: 14px;
            background: linear-gradient(120deg,#0c1c31 0%,#102941 60%,#123d50 100%); }
    .hero h1 { margin: 0; padding: 0; letter-spacing: -0.04em; color:#fff; }
    .hero p { margin: 6px 0 0; color:#a9bbcd; }
    .eyebrow { color:#62d7d3; font-weight:700; letter-spacing:.12em; font-size:.78rem; }
    .cards { display:grid; grid-template-columns:repeat(auto-fit,minmax(190px,1fr)); gap:12px; margin:14px 0 20px; }
    .card { min-height:112px; padding:16px 18px; border:1px solid #304860; border-radius:14px;
            background:linear-gradient(145deg,#12243a,#182d44); }
    .card-label { color:#8ea5ba; font-size:11px; font-weight:900; letter-spacing:.11em; text-transform:uppercase; }
    .card-value { margin-top:10px; color:#fff; font-size:33px; font-weight:950; letter-spacing:-.035em; line-height:1; }
    .card-detail { margin-top:8px; color:#8ea5ba; font-size:12px; font-weight:600; }
    .table-shell { margin:10px 0 25px; overflow:auto; border:1px solid #263b53; border-radius:14px; background:#0c1828; }
    .lab-table { width:100%; min-width:760px; border-collapse:separate; border-spacing:0; font-size:14px; }
    .lab-table th { position:sticky; top:0; padding:11px 13px; background:#14263a; border-bottom:2px solid #2d4863;
                    color:#a9bbcd; text-align:left; font-size:11px; font-weight:900; letter-spacing:.09em;
                    text-transform:uppercase; white-space:nowrap; }
    .lab-table td { padding:9px 13px; border-bottom:1px solid #1f3449; color:#dce7f3; white-space:nowrap; }
    .lab-table tr:nth-child(even) td { background:#101f31; }
    .lab-table tr.selected td { background:#173d4d; color:#fff; font-weight:800; }
    .lab-table .num { text-align:right; font-variant-numeric:tabular-nums; }
    .team-logo { width:22px; height:22px; object-fit:contain; vertical-align:middle; margin-right:8px; }
    .note { color:#8ea5ba; font-size:13px; }
    </style>
    """,
    unsafe_allow_html=True,
)

GOLD = "#f2b84b"
MUTED = "#5b7490"
TEAL = "#62d7d3"


@st.cache_data(show_spinner=False)
def load(name: str, modified: float) -> pd.DataFrame:
    return pd.read_parquet(DATA / f"{name}.parquet")


def read(name: str) -> pd.DataFrame:
    path = DATA / f"{name}.parquet"
    return load(name, path.stat().st_mtime) if path.exists() else pd.DataFrame()


def season_label(season: int) -> str:
    return f"{season - 1}-{str(season)[-2:]}"


def logo(team: str) -> str:
    return f"https://a.espncdn.com/i/teamlogos/nba/500/{team.lower()}.png"


def cards(items: list[tuple[str, str, str]]) -> None:
    body = "".join(
        f'<div class="card"><div class="card-label">{html.escape(a)}</div>'
        f'<div class="card-value">{html.escape(b)}</div><div class="card-detail">{html.escape(c)}</div></div>'
        for a, b, c in items
    )
    st.markdown(f'<div class="cards">{body}</div>', unsafe_allow_html=True)


def table(frame: pd.DataFrame, numeric: tuple[str, ...] = (), team_column: str | None = None, selected: object = None) -> None:
    head = "".join(f'<th class="{"num" if c in numeric else ""}">{html.escape(c)}</th>' for c in frame.columns)
    rows = []
    for record in frame.to_dict("records"):
        cells = []
        for column, value in record.items():
            text = "–" if pd.isna(value) else html.escape(str(value))
            if column == team_column:
                text = f'<img class="team-logo" src="{logo(str(value))}" alt="">{text}'
            cells.append(f'<td class="{"num" if column in numeric else ""}">{text}</td>')
        marked = team_column is not None and record.get(team_column) == selected
        rows.append(f'<tr class="{"selected" if marked else ""}">{"".join(cells)}</tr>')
    st.markdown(
        f'<div class="table-shell"><table class="lab-table"><thead><tr>{head}</tr></thead>'
        f'<tbody>{"".join(rows)}</tbody></table></div>',
        unsafe_allow_html=True,
    )


def dark(chart: alt.Chart) -> alt.Chart:
    return (
        chart.configure(background="transparent")
        .configure_view(strokeWidth=0)
        .configure_axis(labelColor="#a9bbcd", titleColor="#a9bbcd", gridColor="#1b2d42", domainColor="#304860", tickColor="#304860")
        .configure_legend(labelColor="#dce7f3", titleColor="#a9bbcd")
    )


def ordinal(value: int) -> str:
    suffix = "th" if 10 <= value % 100 <= 20 else {1: "st", 2: "nd", 3: "rd"}.get(value % 10, "th")
    return f"{value}{suffix}"


team_seasons = read("team_seasons")
scores = read("game_scores")
through = read("through_n")
if team_seasons.empty:
    st.error("No data yet. Run: python -m nba_state_lab.pipeline")
    st.stop()
manifest = json.loads((DATA / "manifest.json").read_text(encoding="utf-8"))

with st.sidebar:
    st.markdown("### NBA State Lab")
    seasons = sorted(team_seasons["season"].unique(), reverse=True)
    season = st.selectbox("Season", seasons, format_func=season_label)
    teams = sorted(team_seasons.loc[team_seasons["season"] == season, "team"].unique())
    team = st.selectbox("Team", teams, index=teams.index("UTAH") if "UTAH" in teams else 0)
    st.caption(f"Data through {manifest['latest_game']}. {manifest['games']:,} games. Source: ESPN.")
    st.caption(f"Updated {manifest['updated_utc'].replace('T', ' ')} (UTC)")

league = team_seasons[team_seasons["season"] == season].sort_values("chaos_index", ascending=False)
row = league[league["team"] == team].iloc[0]
team_scores = scores[(scores["season"] == season) & (scores["team"] == team) & (scores["season_type"] == 2)].sort_values("game_no")
early = int(league["games"].median()) < 20

st.markdown(
    f"""<div class="hero"><div class="eyebrow">COACHING ROTATION LAB</div><h1>NBA State Lab</h1>
    <p>Who sticks to a plan, and who keeps reshuffling, after removing garbage time and forced changes.
    {season_label(season)} {team}: {html.escape(str(row['coach']))}.</p></div>""",
    unsafe_allow_html=True,
)

tab1, tab2, tab3, tab4, tab5 = st.tabs(["League Rankings", "Rotation Map", "Season Trend", "Warning Signs", "Method & Reliability"])

with tab1:
    cards(
        [
            ("Chaos Index", f"{row['chaos_index']:.0f}", "100 = league average; higher is more chaotic"),
            ("League rank", f"{ordinal(int(row['rank']))} of {len(league)}", "1st = most chaotic"),
            ("90% range", f"{row['low']:.0f}–{row['high']:.0f}", f"based on {int(row['games'])} scored games"),
            ("Most chaotic", league.iloc[0]["team"], f"{league.iloc[0]['coach']}, {league.iloc[0]['chaos_index']:.0f}"),
            ("Most consistent", league.iloc[-1]["team"], f"{league.iloc[-1]['coach']}, {league.iloc[-1]['chaos_index']:.0f}"),
        ]
    )
    if early:
        st.info(
            "Early season: small samples are pulled toward the league average and ranges are wide. "
            "Most of the middle of this table can't be separated yet."
        )
    plot = league.assign(chosen=league["team"] == team)
    order = plot["team"].tolist()
    y = alt.Y("team:N", sort=order, title=None, axis=alt.Axis(labelOverlap=False))
    tips = [
        alt.Tooltip("team:N", title="Team"), alt.Tooltip("coach:N", title="Coach"),
        alt.Tooltip("chaos_index:Q", title="Chaos Index", format=".1f"),
        alt.Tooltip("low:Q", title="Low", format=".1f"), alt.Tooltip("high:Q", title="High", format=".1f"),
        alt.Tooltip("games:Q", title="Games"),
    ]
    color = alt.condition("datum.chosen", alt.value(GOLD), alt.value(MUTED))
    x_scale = alt.Scale(domain=[float(plot["low"].min()) - 3, float(plot["high"].max()) + 3], zero=False)
    ranges = alt.Chart(plot).mark_rule(strokeWidth=2).encode(y=y, x=alt.X("low:Q", scale=x_scale, title="Chaos Index (100 = league average)"), x2="high:Q", color=color, tooltip=tips)
    dots = alt.Chart(plot).mark_circle(size=90, opacity=1, stroke="#07111f", strokeWidth=2).encode(y=y, x=alt.X("chaos_index:Q", scale=x_scale), color=color, tooltip=tips)
    center = alt.Chart(pd.DataFrame({"x": [100]})).mark_rule(color="#a9bbcd", strokeDash=[4, 4]).encode(x=alt.X("x:Q", scale=x_scale))
    st.altair_chart(dark(alt.layer(center, ranges, dots).properties(height=26 * len(plot))), width='stretch')
    display = pd.DataFrame(
        {
            "Rank": league["rank"], "Team": league["team"], "Coach": league["coach"], "Games": league["games"],
            "Chaos Index": league["chaos_index"].map("{:.1f}".format),
            "90% range": league["low"].map("{:.0f}".format) + "–" + league["high"].map("{:.0f}".format),
            "Before shrinkage": league["raw_index"].map("{:.1f}".format),
            "Hard-cutoff version": league["hard_index"].map("{:.1f}".format),
        }
    )
    table(display, ("Rank", "Games", "Chaos Index", "Before shrinkage", "Hard-cutoff version"), "Team", team)

with tab2:
    path = DATA / f"cells_{season}.parquet"
    cells = pd.read_parquet(path, filters=[("team_id", "==", int(row["team_id"]))])
    players = pd.read_parquet(DATA / f"player_games_{season}.parquet", filters=[("team_id", "==", int(row["team_id"]))])
    regular_ids = team_scores["game_id"].tolist()
    cells = cells[cells["game_id"].isin(regular_ids)]
    labels = {"Usual pattern (all games)": None}
    for item in team_scores.iloc[::-1].to_dict("records"):
        labels[f"{item['game_date']} {'vs' if item['home'] else 'at'} {item['opp']}"] = item["game_id"]
    picked = st.selectbox("View", list(labels), help="A single game shows the difference from this team's usual pattern.")
    game_id = labels[picked]
    names = players.drop_duplicates("player_id").set_index("player_id")["player"]
    matrix = {pid: np.vstack([np.array(v.split(","), dtype=float) for v in block["cells"]]) for pid, block in cells.groupby("player_id")}
    games_total = max(len(regular_ids), 1)
    usual = {pid: values.sum(axis=0) / games_total for pid, values in matrix.items()}
    long_rows = []
    if game_id is None:
        keep = sorted(usual, key=lambda p: -usual[p].sum())[:15]
        for pid in keep:
            for minute, value in enumerate(usual[pid]):
                long_rows.append({"Player": names.get(pid, pid), "Minute": minute + 1, "On floor": round(float(value), 2)})
        heat = pd.DataFrame(long_rows)
        fill = alt.Color("On floor:Q", scale=alt.Scale(domain=[0, 1], range=["#14263a", TEAL]), title="Share of games on floor", legend=alt.Legend(format="%"))
        sort = [names.get(p, p) for p in keep]
        tip_title = "On floor"
    else:
        current = cells[cells["game_id"] == game_id]
        keep = sorted(current["player_id"], key=lambda p: -usual.get(p, np.zeros(48)).sum())
        for record in current.to_dict("records"):
            actual = np.array(record["cells"].split(","), dtype=float)
            base = usual.get(record["player_id"], np.zeros(48))
            for minute in range(48):
                long_rows.append({"Player": names.get(record["player_id"], record["player_id"]), "Minute": minute + 1, "On floor": round(float(actual[minute] - base[minute]), 2)})
        heat = pd.DataFrame(long_rows)
        fill = alt.Color("On floor:Q", scale=alt.Scale(domain=[-1, 0, 1], range=["#d9604f", "#14263a", "#62d7d3"]), title="Versus usual")
        sort = [names.get(p, p) for p in keep]
        tip_title = "Versus usual"
        game_row = team_scores[team_scores["game_id"] == game_id].iloc[0]
        value = "n/a" if pd.isna(game_row["chaos_index"]) else f"{game_row['chaos_index']:.0f}"
        cards(
            [
                ("Game chaos", value, "100 = average game"),
                ("Baseline missing", f"{game_row['missing_share']:.0%}", "of usual minutes unavailable"),
                ("New or returning", f"{int(game_row['new_players'] + game_row['returners'])}", "players left out of the score"),
                ("Early exits", f"{int(game_row['early_exits'])}", "possible injury or ejection"),
            ]
        )
    chart = (
        alt.Chart(heat)
        .mark_rect(stroke="#07111f", strokeWidth=1)
        .encode(
            x=alt.X("Minute:O", title="Game minute (regulation)", axis=alt.Axis(values=[1, 12, 24, 36, 48], labelAngle=0)),
            y=alt.Y("Player:N", sort=sort, title=None, axis=alt.Axis(labelOverlap=False)),
            color=fill,
            tooltip=["Player", "Minute", alt.Tooltip("On floor:Q", title=tip_title, format=".0%")],
        )
        .properties(height=max(30 * heat["Player"].nunique(), 240))
    )
    st.altair_chart(dark(chart), width='stretch')
    st.markdown('<p class="note">Single-game colors compare with the team\'s season pattern. The score itself compares only with games before it.</p>', unsafe_allow_html=True)

with tab3:
    current = through[(through["season"] == season) & (through["team"] == team)].copy()
    past = through[through["season"] < season]
    if past.empty and season != CURRENT_SEASON:
        past = through[through["season"] > season]
    if not current.empty:
        band = past.groupby("game_no")["through_index"].quantile([0.1, 0.5, 0.9]).unstack().reset_index()
        band.columns = ["game_no", "p10", "p50", "p90"]
        limit = int(max(current["game_no"].max(), 10))
        band = band[band["game_no"] <= limit]
        x = alt.X("game_no:Q", title="Team game number", scale=alt.Scale(domain=[2, limit]), axis=alt.Axis(format="d", tickMinStep=1))
        layers = []
        if not band.empty:
            layers.append(alt.Chart(band).mark_area(color=MUTED, opacity=0.25).encode(x=x, y=alt.Y("p10:Q", title="Season-to-date Chaos Index", scale=alt.Scale(zero=False)), y2="p90:Q", tooltip=[alt.Tooltip("game_no:Q", title="Game"), alt.Tooltip("p10:Q", title="10th pct", format=".0f"), alt.Tooltip("p90:Q", title="90th pct", format=".0f")]))
            layers.append(alt.Chart(band).mark_line(color="#a9bbcd", strokeDash=[4, 4], strokeWidth=2).encode(x=x, y="p50:Q"))
        layers.append(alt.Chart(current).mark_line(color=GOLD, strokeWidth=2, point=alt.OverlayMarkDef(size=70, color=GOLD)).encode(x=x, y=alt.Y("through_index:Q", title="Season-to-date Chaos Index", scale=alt.Scale(zero=False)), tooltip=[alt.Tooltip("game_no:Q", title="Game"), "game_date:N", alt.Tooltip("through_index:Q", title="To date", format=".0f")]))
        st.altair_chart(dark(alt.layer(*layers).properties(height=380)), width='stretch')
        st.markdown(f'<p class="note"><b style="color:{GOLD}">{team}</b> against the middle 80% (band) and median (dashed) of teams in the comparison season at the same game number.</p>', unsafe_allow_html=True)
        latest = current.iloc[-1]
        n = int(latest["game_no"])
        at_n = past[past["game_no"] == n]
        if len(at_n) >= 10:
            percentile = (at_n["through_index"] < latest["through_index"]).mean()
            finals = past.sort_values("game_no").groupby(["season", "team_id"])
            rest_rows = []
            for key, block in finals:
                early_block = block[block["game_no"] == n]
                final_value = block.iloc[-1]
                if not early_block.empty and final_value["game_no"] >= 40:
                    rest_rows.append((float(early_block["through_index"].iloc[0]), float(final_value["through_index"])))
            rest = pd.DataFrame(rest_rows, columns=["early", "final"])
            top = rest[rest["early"] >= rest["early"].quantile(0.75)]
            cards(
                [
                    (f"Through game {n}", f"{latest['through_index']:.0f}", "season-to-date, before shrinkage"),
                    ("Versus comparison teams", f"{percentile:.0%}", "of teams were calmer at this point"),
                    ("Past top-quartile teams", f"{top['final'].mean():.0f}", f"later season-end index (started at {top['early'].mean():.0f})"),
                    ("Early-to-final link", f"r = {rest['early'].corr(rest['final']):.2f}", f"game {n} score vs. season-end score"),
                ]
            )
    frame = team_scores.copy()
    table(
        pd.DataFrame(
            {
                "Game": frame["game_no"], "Date": frame["game_date"],
                "Opponent": np.where(frame["home"], "vs ", "at ") + frame["opp"],
                "Chaos": frame["chaos_index"].map(lambda v: "–" if pd.isna(v) else f"{v:.0f}"),
                "Usual min. missing": frame["missing_share"].map("{:.0%}".format),
                "New": frame["new_players"], "Returning": frame["returners"],
                "Unclear DNP": frame["unclear_dnp"], "Early exits": frame["early_exits"],
            }
        ).iloc[::-1],
        ("Game", "Chaos", "Usual min. missing", "New", "Returning", "Unclear DNP", "Early exits"),
    )

with tab4:
    def league_rank(column: str, high_is_chaos: bool = True) -> str:
        ranked = league[column].rank(ascending=not high_is_chaos, method="min")
        value = ranked[league["team"] == team].iloc[0]
        return "–" if pd.isna(value) else f"{ordinal(int(value))} most chaotic of {len(league)}"

    def show(value: object, pattern: str = "{:.1f}") -> str:
        return "–" if pd.isna(value) else pattern.format(value)

    cards(
        [
            ("Unforced lineup changes", f"{int(row['unforced_start_changes'])}", league_rank("unforced_start_changes")),
            ("Closers kept", show(row["closer_overlap"]) + " of 5", league_rank("closer_overlap", False)),
            ("Big minute swings", show(row["minute_swings"]), "per game; " + league_rank("minute_swings")),
            ("First sub timing spread", show(row["first_sub_sd"]) + " min", league_rank("first_sub_sd")),
            ("Players used 8+ min", show(row["rotation_used"]), "average per game"),
            ("Unclear DNPs", f"{int(row['unclear_dnp'])}", "regulars out for unknown reason"),
        ]
    )
    st.markdown("##### Game log")
    frame = team_scores
    table(
        pd.DataFrame(
            {
                "Date": frame["game_date"], "Opponent": np.where(frame["home"], "vs ", "at ") + frame["opp"],
                "Starting change": np.select([frame["forced_start_change"], frame["start_change"]], ["Forced", "Unforced"], "–"),
                "Closers kept": frame["closer_overlap"].map(lambda v: "–" if pd.isna(v) else f"{v:.0f} of 5"),
                "Minute swings": frame["minute_swings"],
                "First sub (min)": frame["first_sub_min"].map(lambda v: "–" if pd.isna(v) else f"{v + 1:.0f}"),
                "Used 8+ min": frame["rotation_used"],
            }
        ).iloc[::-1],
        ("Minute swings", "First sub (min)", "Used 8+ min"),
    )
    injuries = read("injuries_today")
    if season == CURRENT_SEASON and not injuries.empty:
        report = injuries[injuries["team_id"] == row["team_id"]]
        st.markdown("##### Today's injury report (context only, not used in the score)")
        if report.empty:
            st.markdown('<p class="note">No one listed.</p>', unsafe_allow_html=True)
        else:
            table(report.rename(columns={"player": "Player", "status": "Status", "detail": "Detail", "updated": "Updated"})[["Player", "Status", "Detail", "Updated"]])

with tab5:
    quality = manifest["reconstruction"]
    trust = manifest["reliability"]
    cards(
        [
            ("Split-half r", f"{trust['split_half_r']:.2f}", "odd vs. even games, same team-season"),
            ("Full-season reliability", f"{trust['full_season_reliability']:.2f}", "split-half stepped up to a whole season"),
            ("Minutes accuracy", f"{quality['mean_abs_minutes_error']:.2f}", "avg. minutes off from the box score"),
            ("Five on floor", f"{quality['share_seconds_with_five']:.2%}", "of rebuilt regulation seconds"),
        ]
    )
    st.markdown(
        """
**The score.** Each regulation minute is a grid of who was on the floor. Every game is compared with that team's
previous 10 games at most, so gradual change isn't punished. The score is the squared gap between actual and expected,
weighted by how much each minute mattered.

**Garbage time.** Minute weight = 1 − |2 × win probability − 1|, using ESPN's win probability. Rankings are also
calculated with a hard cutoff as a check.

**Injuries and forced changes.**
- Players missing from the box score count as unavailable.
- A regular (15+ expected minutes) listed as did-not-play is left out, since ESPN can't say why. Deep-bench scratches count.
- First appearances and a player's first three games back from a 3+ game absence are left out.
- Bench time in foul trouble is excused, as is time after an early exit or ejection.
- A league-wide regression then removes the effect of missing minutes, new and returning players, back-to-backs, game
  closeness and baseline length. Team-season scores are pulled toward average according to sample size.

**What it can't tell you.**
- It measures unsettled rotations, not whether the decisions are good or why they were made.
- ESPN has no historical injury reports, so a dressed-but-hurt player can look like a coaching choice.
- Matchup-based changes, tanking and deliberate auditions all still count as chaos.
- Overtime is excluded from the score. Coach labels come from ESPN's season listing, so a midseason change may be misattributed.
- With two seasons loaded, the data can't test whether a score follows a coach to a new team.
"""
    )
    coaches = read("coach_summary").sort_values("chaos_index", ascending=False)
    if not coaches.empty:
        st.markdown("##### Coaches, 20+ scored games in a season")
        table(
            pd.DataFrame(
                {
                    "Coach": coaches["coach"], "Teams": coaches["teams"], "Seasons": coaches["seasons"],
                    "Games": coaches["games"], "Chaos Index": coaches["chaos_index"].map("{:.1f}".format),
                }
            ),
            ("Seasons", "Games", "Chaos Index"),
        )
