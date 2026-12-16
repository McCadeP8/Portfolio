"""Bonus Stats by McCadeP8: the NBA bonus, tracked foul by foul from ESPN play-by-play."""
from __future__ import annotations

import html
import json

import altair as alt
import numpy as np
import pandas as pd
import streamlit as st

from bonus import metrics as M
from bonus.rules import INTENT_MAX_DEFICIT, INTENT_SECONDS, UP3_SECONDS

st.set_page_config(page_title="Bonus Stats | McCadeP8", page_icon="🚦", layout="wide")

# ───────────────────────── brand ─────────────────────────
BG, PANEL, GRID = "#0D1117", "#1C1F26", "#2D3748"
BORDER, LIGHT, LIGHTER, MED, DARK = "#3E92CC", "#6FB1FC", "#C3DDFD", "#326DA8", "#1D3557"
INK, MUTED = "#F0F3F5", "#8EA3C0"
RED, GOLD, GREEN, PURPLE, ORANGE = "#F94144", "#F9C74F", "#43AA8B", "#6A4C93", "#F3722C"
STATE_LABEL = {2: "Cashing the bonus", 1: "In the penalty, no FTs yet", 0: "3 or fewer fouls"}
STATE_ORDER = [STATE_LABEL[2], STATE_LABEL[1], STATE_LABEL[0]]
STATE_SCALE = alt.Scale(domain=STATE_ORDER, range=[GREEN, GOLD, RED])
FAV_TEAM = "UTAH"

CSS = f"""
<style>
@import url('https://fonts.googleapis.com/css2?family=Barlow+Semi+Condensed:wght@300;400;500;600;700;800;900&display=swap');
html, body, .stApp, .stMarkdown, p, label, input, button, textarea, select, li, [data-testid="stWidgetLabel"], [data-baseweb] {{
  font-family:'Barlow Semi Condensed', sans-serif !important;}}
.stApp {{background:
  radial-gradient(1100px 520px at 8% -8%, rgba(62,146,204,.16), transparent 62%),
  radial-gradient(900px 480px at 100% 0%, rgba(67,170,139,.10), transparent 60%),
  linear-gradient(180deg,{BG} 0%, #0A0E14 100%); color:{INK};}}
[data-testid="stHeader"] {{background:transparent;}}
.block-container {{padding-top:2.6rem; max-width:1560px;}}
[data-testid="stSidebar"] {{background:linear-gradient(180deg,#111722,#0B0F16); border-right:1px solid {DARK};}}
[data-testid="stSidebar"] h2 {{font-size:1.05rem !important; letter-spacing:2px; text-transform:uppercase; color:{LIGHTER} !important; margin:.4rem 0 .2rem;}}
h2, h3 {{color:{LIGHTER} !important; font-weight:800 !important; letter-spacing:.4px;}}
h3 {{font-size:1.45rem !important; margin-top:1.1rem !important; text-transform:uppercase; letter-spacing:1.4px;}}
h3::after {{content:''; display:block; height:3px; width:64px; margin-top:6px; border-radius:3px;
  background:linear-gradient(90deg,{RED} 0 33%,{GOLD} 33% 66%,{GREEN} 66% 100%);}}
h4 {{color:{LIGHT} !important; font-weight:700 !important; font-size:1.12rem !important; letter-spacing:.6px; text-transform:uppercase; margin:.6rem 0 .1rem !important;}}
a {{color:{LIGHT} !important;}} a:hover {{color:{LIGHTER} !important;}}

/* ── hero ── */
@keyframes bs-pan {{0%{{background-position:0% 50%}} 50%{{background-position:100% 50%}} 100%{{background-position:0% 50%}}}}
@keyframes bs-r {{0%,100%{{opacity:1; box-shadow:0 0 18px {RED},0 0 4px {RED}}} 34%,99%{{opacity:.22; box-shadow:none}}}}
@keyframes bs-y {{0%,32%{{opacity:.22; box-shadow:none}} 34%,66%{{opacity:1; box-shadow:0 0 18px {GOLD},0 0 4px {GOLD}}} 68%,100%{{opacity:.22; box-shadow:none}}}}
@keyframes bs-g {{0%,65%{{opacity:.22; box-shadow:none}} 67%,99%{{opacity:1; box-shadow:0 0 20px {GREEN},0 0 4px {GREEN}}} 100%{{opacity:.22}}}}
.bs-hero {{position:relative; overflow:hidden; border-radius:12px; padding:26px 30px 22px; margin-bottom:14px; border:2px solid {BORDER};
  background:linear-gradient(118deg,#0F1D33,{DARK},#13263F,#0F1D33); background-size:300% 300%; animation:bs-pan 18s ease infinite;}}
.bs-hero::before {{content:''; position:absolute; inset:0; pointer-events:none; opacity:.08;
  background-image:linear-gradient({LIGHTER} 1px, transparent 1px), linear-gradient(90deg,{LIGHTER} 1px, transparent 1px); background-size:34px 34px;}}
.bs-hero::after {{content:''; position:absolute; right:-80px; top:-120px; width:420px; height:420px; border-radius:50%; pointer-events:none;
  border:2px solid rgba(195,221,253,.12); box-shadow:0 0 0 46px rgba(195,221,253,.03), 0 0 0 96px rgba(195,221,253,.02);}}
.bs-top {{display:flex; align-items:center; gap:26px; position:relative; z-index:1;}}
.bs-top > div:last-child {{flex:1; min-width:0;}}
.bs-light {{display:flex; flex-direction:column; gap:9px; padding:11px 10px; border-radius:14px; background:#070A10; border:2px solid {MED};}}
.bs-light i {{display:block; width:24px; height:24px; border-radius:50%;}}
.bs-light i:nth-child(1) {{background:{RED}; animation:bs-r 4.5s infinite;}}
.bs-light i:nth-child(2) {{background:{GOLD}; animation:bs-y 4.5s infinite;}}
.bs-light i:nth-child(3) {{background:{GREEN}; animation:bs-g 4.5s infinite;}}
.bs-by {{display:inline-block; font-weight:800; font-size:.8rem; letter-spacing:3px; color:{BG}; background:{LIGHTER};
  padding:2px 12px; border-radius:4px; margin-bottom:6px; text-transform:uppercase;}}
.bs-hero h1 {{font-weight:900; font-size:clamp(2.6rem,6vw,4.6rem); line-height:.9; margin:0; padding:0; letter-spacing:3px; color:#fff; text-transform:uppercase;}}
.bs-hero h1 span {{color:{GREEN}; text-shadow:0 0 26px rgba(67,170,139,.45);}}
.bs-hero p {{color:{LIGHTER}; margin:10px 0 0; font-size:1.18rem; font-weight:500; max-width:980px; line-height:1.35;}}
.bs-chips {{display:flex; gap:10px; flex-wrap:wrap; margin-top:16px; position:relative; z-index:1;}}
.bs-chip {{font-size:.95rem; color:{INK}; padding:5px 14px; border-radius:6px; background:rgba(7,10,16,.6); border:1px solid {BORDER}; font-weight:600;}}
.bs-chip b {{color:{GOLD}; font-weight:800; margin-right:4px; font-variant-numeric:tabular-nums;}}

/* ── widgets ── */
.stTabs [data-baseweb="tab-list"] {{gap:6px; border-bottom:2px solid {DARK}; flex-wrap:wrap; padding-bottom:6px;}}
.stTabs [data-baseweb="tab"] {{background:{PANEL}; border:1px solid {DARK}; border-radius:8px; padding:7px 16px; height:auto; transition:all .15s;}}
.stTabs [data-baseweb="tab"]:hover {{border-color:{BORDER}; transform:translateY(-1px);}}
.stTabs [data-baseweb="tab"] p {{font-weight:700; font-size:1.02rem; letter-spacing:.8px; color:{LIGHTER}; text-transform:uppercase;}}
.stTabs [aria-selected="true"] {{background:linear-gradient(135deg,{MED},{BORDER}); border-color:{LIGHT};}}
.stTabs [aria-selected="true"] p {{color:#fff;}}
.stTabs [data-baseweb="tab-highlight"], .stTabs [data-baseweb="tab-border"] {{display:none;}}
[data-testid="stMetric"] {{background:linear-gradient(160deg,{PANEL},#151A22); border:1px solid {DARK}; border-left:4px solid {BORDER};
  border-radius:8px; padding:10px 16px; transition:border-color .15s, transform .15s;}}
[data-testid="stMetric"]:hover {{border-color:{BORDER}; transform:translateY(-2px);}}
[data-testid="stMetricValue"] {{color:#fff; font-weight:800; font-size:1.9rem; font-variant-numeric:tabular-nums;}}
[data-testid="stMetricLabel"] p {{color:{LIGHT}; text-transform:uppercase; letter-spacing:1.4px; font-weight:700; font-size:.84rem;}}
[data-testid="stMetricDelta"] {{font-weight:700;}}
div[data-baseweb="select"] > div, .stTextInput input, .stNumberInput input {{background:{PANEL} !important; border-color:{DARK} !important;}}
[data-testid="stExpander"] {{border:1px solid {DARK}; border-radius:8px; background:rgba(28,31,38,.55);}}
[data-testid="stCaptionContainer"] p {{color:{MUTED}; font-size:.98rem;}}
[data-testid="stVegaLiteChart"] {{background:rgba(28,31,38,.55); border:1px solid {DARK}; border-radius:10px; padding:10px 8px 4px;}}

/* ── cards ── */
.bs-card {{background:linear-gradient(160deg,{PANEL},#141922); border:1px solid {DARK}; border-radius:10px; padding:14px 18px; color:{INK};}}
.bs-def {{background:linear-gradient(90deg,rgba(62,146,204,.14),{PANEL} 45%); border-left:4px solid {BORDER}; border-radius:8px;
  padding:12px 18px; color:{INK}; margin:4px 0 12px; font-size:1.08rem; line-height:1.45;}}
.bs-def b {{color:{LIGHTER};}}
.bs-legend {{display:flex; gap:18px; flex-wrap:wrap; margin:4px 0 10px; font-weight:600; color:{INK};}}
.bs-legend span {{display:inline-flex; align-items:center; gap:8px;}}
.bs-legend i {{display:inline-block; width:16px; height:16px; border-radius:4px;}}
.bs-kpis {{display:grid; grid-template-columns:repeat(auto-fit,minmax(170px,1fr)); gap:10px; margin:6px 0 14px;}}
.bs-kpi {{background:linear-gradient(160deg,{PANEL},#141922); border:1px solid {DARK}; border-top:3px solid {BORDER}; border-radius:8px; padding:10px 14px;
  transition:transform .15s, border-color .15s;}}
.bs-kpi:hover {{transform:translateY(-2px); border-color:{BORDER};}}
.bs-kpi .l {{color:{LIGHT}; text-transform:uppercase; font-size:.8rem; letter-spacing:1.3px; font-weight:700;}}
.bs-kpi .v {{color:#fff; font-size:1.85rem; font-weight:800; line-height:1.1; font-variant-numeric:tabular-nums;}}
.bs-kpi .s {{color:{MUTED}; font-size:.9rem; font-weight:500;}}
.bs-kpi.g {{border-top-color:{GREEN};}} .bs-kpi.y {{border-top-color:{GOLD};}} .bs-kpi.r {{border-top-color:{RED};}}
.bs-team {{display:flex; align-items:center; gap:22px; border-radius:12px; padding:18px 24px; color:{INK}; flex-wrap:wrap; margin:6px 0 10px;
  border:2px solid var(--tc); background:linear-gradient(115deg, color-mix(in srgb, var(--tc) 38%, {BG}), {PANEL} 55%, color-mix(in srgb, var(--ta) 16%, {PANEL}));}}
.bs-team img {{height:96px; filter:drop-shadow(0 0 16px rgba(255,255,255,.18));}}
.bs-team .n {{font-size:2.3rem; font-weight:900; line-height:1; text-transform:uppercase; letter-spacing:1.5px;}}
.bs-team .s {{color:{LIGHTER}; font-weight:600; font-size:1.08rem; margin-top:4px;}}
.bs-team .ranks {{margin-left:auto; display:flex; gap:12px; flex-wrap:wrap;}}
.bs-team .rk {{text-align:center; min-width:108px; padding:8px 10px; border-radius:8px; background:rgba(7,10,16,.55); border:1px solid rgba(195,221,253,.18);}}
.bs-team .rk b {{display:block; font-size:1.65rem; font-weight:900; line-height:1.05;}}
.bs-team .rk span {{font-size:.76rem; text-transform:uppercase; letter-spacing:1.1px; color:{LIGHTER}; font-weight:700;}}
.bs-team .rk small {{display:block; color:{MUTED}; font-size:.8rem; font-weight:600;}}

/* ── tables ── */
.bs-tw {{border:1px solid {DARK}; border-radius:10px; overflow:auto; background:rgba(13,17,23,.85); margin:4px 0 16px;}}
.bs-tw table.bs-t {{width:100%; border-collapse:separate; border-spacing:0; font-size:1.02rem; color:{INK}; margin:0; display:table;}}
.bs-tw table.bs-t th {{position:sticky; top:0; z-index:3; background:{MED} !important; font-weight:700; font-size:.82rem; letter-spacing:1px;
  text-transform:uppercase; color:#fff; text-align:left; padding:10px 12px; white-space:nowrap; border:none !important; border-bottom:2px solid {BORDER} !important;}}
.bs-tw table.bs-t th[title] {{cursor:help;}}
.bs-tw table.bs-t td {{padding:6px 12px; border:none !important; border-bottom:1px solid #1A2130 !important; vertical-align:middle; white-space:nowrap;
  font-weight:600; color:{INK}; font-variant-numeric:tabular-nums;}}
.bs-tw table.bs-t tbody tr:nth-child(even) td {{background:rgba(28,31,38,.75);}}
.bs-tw table.bs-t tbody tr:hover td {{background:#1B2B44;}}
.bs-tw table.bs-t .r {{text-align:right;}} .bs-tw table.bs-t .c {{text-align:center;}}
.bs-tw table.bs-t td.strong {{font-weight:800; color:#fff; font-size:1.06rem;}}
.bs-tw table.bs-t td.dim {{color:{MUTED};}}
.bs-tw table.bs-t td.pos {{color:{GREEN}; font-weight:800;}} .bs-tw table.bs-t td.neg {{color:{RED}; font-weight:800;}}
.bs-tw img.av {{height:36px; width:36px; min-width:36px; max-width:none !important; border-radius:50%; object-fit:cover; background:{PANEL}; border:1.5px solid {BORDER}; display:block; margin:0 auto;}}
.bs-tw img.lg {{height:30px; width:30px; min-width:30px; max-width:none !important; object-fit:contain; display:block; margin:0 auto;}}
.bs-empty {{padding:16px; color:{MUTED}; font-weight:600;}}
.bs-bar {{position:relative; min-width:120px; height:22px; border-radius:4px; background:{BG}; overflow:hidden; border:1px solid {DARK};}}
.bs-bar i {{position:absolute; left:0; top:0; bottom:0; opacity:.92;}}
.bs-bar span {{position:relative; z-index:1; display:block; text-align:right; padding-right:8px; font-weight:800; font-size:.92rem; line-height:21px; color:#fff;
  text-shadow:0 0 4px #000,0 0 2px #000;}}
.bs-rk {{display:inline-block; min-width:30px; padding:1px 6px; border-radius:5px; font-weight:800; font-size:.92rem; text-align:center;
  background:{BG}; border:1.5px solid {DARK}; color:{MUTED};}}
.bs-rk.r1 {{border-color:{GOLD}; color:{GOLD};}} .bs-rk.r2 {{border-color:{LIGHTER}; color:{LIGHTER};}} .bs-rk.r3 {{border-color:{ORANGE}; color:{ORANGE};}}
.bs-tri {{display:flex; height:14px; min-width:130px; border-radius:3px; overflow:hidden; border:1px solid {DARK};}}
.bs-tri i {{display:block; height:100%;}}
.bs-foot {{text-align:center; color:{MUTED}; font-size:.95rem; margin:34px 0 6px; letter-spacing:.5px;}}
.bs-foot b {{color:{LIGHTER};}}
</style>
"""
st.markdown(CSS, unsafe_allow_html=True)


def chart_theme(c):
    return (c.configure(background="transparent", font="Barlow Semi Condensed")
            .configure_axis(labelColor=INK, titleColor=LIGHT, gridColor=GRID, domainColor=BORDER, tickColor=BORDER,
                            labelFontSize=13, titleFontSize=14, labelFontWeight=600, titleFontWeight=700, labelLimit=280)
            .configure_legend(labelColor=INK, titleColor=LIGHT, orient="top", labelFontSize=13, titleFontSize=13)
            .configure_title(color=LIGHTER, fontSize=17, fontWeight=800, anchor="start")
            .configure_view(strokeWidth=0))


def show(c, **kw):
    st.altair_chart(chart_theme(c), width="stretch", **kw)


# ───────────────────────── data ─────────────────────────
INFO_PATH = M.DATA / "build_info.json"
STAMP = INFO_PATH.stat().st_mtime


@st.cache_data(show_spinner=False)
def load_static(stamp: float):
    info = M.info()
    teams = pd.read_parquet(M.DATA / "teams.parquet")
    teams["team_id"] = teams.team_id.astype("string")
    players = pd.read_parquet(M.DATA / "players.parquet")
    players["player_id"] = players.player_id.astype("string")
    return info, teams, players


INFO, TEAMS_DF, PLAYERS_DF = load_static(STAMP)
TEAMS = TEAMS_DF.set_index("team_id")
ABBR = TEAMS.abbr.to_dict()
PNAME = PLAYERS_DF.set_index("player_id").player.to_dict()
HEAD = PLAYERS_DF.set_index("player_id").headshot.to_dict()
PPW = INFO["fit"]["points_per_win"]


@st.cache_data(show_spinner="Reading the whistle…", max_entries=12)
def season_data(stamp: float, season: str, types: tuple[str, ...], eg: M.Endgame):
    d = M.filter_games(M.load(season), types)
    d["fouls"] = M.tag_intentional(d["fouls"], eg)
    d["tg"] = M.game_meta(d["games"])
    for view in ("offense", "defense"):
        for adj in (False, True):
            d[f"seg_{view}_{int(adj)}"] = M.view_segments(d["segments"], d["games"], view, adj)
    base = M.baseline(INFO["seasons"][season])
    d["base"] = base
    d["players"] = M.player_bonus_table(d["player_games"], d["fouls"], base)
    oo = M.team_onoff(d["player_games"], d["tg"], d["seg_offense_0"], d["seg_defense_0"])
    d["players"] = d["players"].merge(oo, on="player_id", how="left")
    d["wins"] = M.team_wins(d["fouls"], d["tg"], base, PPW)
    return d


@st.cache_data(show_spinner=False)
def trends(stamp: float):
    return M.league_trends()


# ───────────────────────── helpers ─────────────────────────
def col(key, label=None, kind="text", fmt=None, tip=None, vmax=None, color=None, signed=False):
    return dict(key=key, label=key if label is None else label, kind=kind, fmt=fmt, tip=tip, vmax=vmax, color=color, signed=signed)


_ALIGN = {"num": "r", "img": "c", "logo": "c", "rank": "c", "tri": "c"}


def table(df: pd.DataFrame, cols: list[dict], max_height: int | None = 620, empty: str = "Nothing qualifies yet.") -> None:
    if df is None or len(df) == 0:
        st.markdown(f'<div class="bs-tw"><div class="bs-empty">{empty}</div></div>', unsafe_allow_html=True)
        return
    head = "".join(f'<th class="{_ALIGN.get(c["kind"], "")}"' + (f' title="{html.escape(c["tip"])}"' if c["tip"] else "")
                   + f'>{html.escape(c["label"])}{" ⓘ" if c["tip"] else ""}</th>' for c in cols)
    body = []
    for r in df.to_dict("records"):
        tds = []
        for c in cols:
            v, k = r.get(c["key"]), c["kind"]
            cls = f'{_ALIGN.get(k, "")} {k}'
            if k != "tri" and (v is None or (not isinstance(v, str) and pd.isna(v))):
                cell = "–"
            elif k == "html":
                cell = v
            elif k in ("img", "logo"):
                cell = f'<img class="{"av" if k == "img" else "lg"}" src="{html.escape(str(v))}">' if v else ""
            elif k == "rank":
                cell = f'<span class="bs-rk r{int(v) if int(v) <= 3 else 0}">{int(v)}</span>'
            elif k == "num":
                cell = (c["fmt"] or "{:,.0f}").format(v)
                if c["signed"]:
                    cls += " pos" if v > 0 else (" neg" if v < 0 else "")
            elif k == "bar":
                pct = 0 if not c["vmax"] else max(0.0, min(1.0, float(v) / float(c["vmax"]))) * 100
                cell = (f'<div class="bs-bar"><i style="width:{pct:.1f}%; background:linear-gradient(90deg,{DARK},{c["color"] or BORDER})"></i>'
                        f'<span>{(c["fmt"] or "{:,.0f}").format(v)}</span></div>')
            elif k == "tri":
                g, y, rr = (r.get(x, 0) or 0 for x in c["key"])
                cell = (f'<div class="bs-tri"><i style="width:{g * 100:.1f}%;background:{GREEN}"></i><i style="width:{y * 100:.1f}%;background:{GOLD}"></i>'
                        f'<i style="width:{rr * 100:.1f}%;background:{RED}"></i></div>')
            else:
                cell = html.escape(str(v))
            tds.append(f'<td class="{cls}">{cell}</td>')
        body.append(f'<tr>{"".join(tds)}</tr>')
    style = f' style="max-height:{max_height}px"' if max_height else ""
    st.markdown(f'<div class="bs-tw"{style}><table class="bs-t"><thead><tr>{head}</tr></thead><tbody>{"".join(body)}</tbody></table></div>',
                unsafe_allow_html=True)


def kpis(items: list[tuple[str, str, str, str]]) -> None:
    """items: (label, value, sub, accent g|y|r|'')"""
    cells = "".join(f'<div class="bs-kpi {a}"><div class="l">{html.escape(l)}</div><div class="v">{v}</div><div class="s">{s}</div></div>'
                    for l, v, s, a in items)
    st.markdown(f'<div class="bs-kpis">{cells}</div>', unsafe_allow_html=True)


def note(text: str) -> None:
    st.markdown(f'<div class="bs-def">{text}</div>', unsafe_allow_html=True)


def legend(view: str) -> None:
    who = "their opponent" if view == "defense" else "the team"
    st.markdown(
        f'<div class="bs-legend"><span><i style="background:{GREEN}"></i>{STATE_LABEL[2]}: {who} has shot bonus FTs this period</span>'
        f'<span><i style="background:{GOLD}"></i>{STATE_LABEL[1]}</span>'
        f'<span><i style="background:{RED}"></i>{STATE_LABEL[0]} (2 or fewer in OT)</span></div>', unsafe_allow_html=True)


def pct(x, d=1):
    return "–" if x is None or pd.isna(x) else f"{x * 100:.{d}f}%"


def name_cols(df: pd.DataFrame, pid="player_id", tid="team_id") -> pd.DataFrame:
    df = df.copy()
    df["player"] = df[pid].map(PNAME).fillna("Unknown")
    df["head"] = df[pid].map(HEAD)
    df["team"] = df[tid].map(ABBR)
    df["logo"] = df[tid].map(TEAMS.logo)
    return df


def ranked(df: pd.DataFrame, by: str, asc: bool = False, n: int | None = 60) -> pd.DataFrame:
    df = df.sort_values(by, ascending=asc).reset_index(drop=True)
    df["rk"] = np.arange(1, len(df) + 1)
    return df.head(n) if n else df


def period_label(p: int) -> str:
    return f"Q{p}" if p <= 4 else ("OT" if p == 5 else f"{p - 4}OT")


def mmss(secs: float) -> str:
    if secs is None or pd.isna(secs):
        return "–"
    return f"{int(secs // 60)}:{int(secs % 60):02d}"


# ───────────────────────── sidebar ─────────────────────────
SEASONS = M.seasons()
QP = st.query_params  # shareable links: ?season=2025-26&games=playoffs&team=UTAH&adjust=off
GAME_OPTS = ["Regular season", "Playoffs", "Everything"]
qp_games = {"regular": 0, "playoffs": 1, "everything": 2, "all": 2}.get(str(QP.get("games", "")).lower(), 0)
with st.sidebar:
    st.markdown("## 🚦 Bonus Stats")
    season = st.selectbox("Season", SEASONS, index=SEASONS.index(QP["season"]) if QP.get("season") in SEASONS else 0)
    games_pick = st.radio("Games", GAME_OPTS, index=qp_games, horizontal=True,
                          help="Regular season includes NBA Cup games. Everything adds the play-in and playoffs.")
    types = {"Regular season": ("Regular Season",), "Playoffs": ("Playoffs",),
             "Everything": ("Regular Season", "Play-In", "Playoffs")}[games_pick]
    st.markdown("## ⏰ Endgame adjustment")
    eg_on = st.toggle("Strip late-game intentional fouls", value=str(QP.get("adjust", "on")).lower() != "off",
                      help="Removes bonus trips that come from fouling on purpose late in the 4th or OT. Counting stats, Wins Added and the 'adjusted' bonus clock all follow this switch.")
    with st.expander("What counts as intentional", expanded=False):
        eg_secs = st.slider("Final seconds of Q4 / OT", 30, 300, int(INTENT_SECONDS), 15)
        eg_def = st.slider("Fouling team trails by at most", 1, 20, INTENT_MAX_DEFICIT)
        eg_up3 = st.checkbox(f"Also foul-up-3 (leading by 3, final {int(UP3_SECONDS)}s)", value=True)
    EG = M.Endgame(on=eg_on, seconds=float(eg_secs), max_deficit=int(eg_def), up3=eg_up3)
    st.markdown("## 🔎 Player filters")
    min_minutes = st.slider("Minimum minutes", 0, 2000, 400, 50)
    sinfo = INFO["seasons"][season]
    st.caption(f"Through **{sinfo['last_game_date']}** · {sinfo['games']:,} games parsed · rebuilt {INFO['built'][:10]}")

if games_pick == "Playoffs" and not M.filter_games(M.load(season), types)["games"].shape[0]:
    st.warning("No playoff games yet this season. Showing the regular season.")
    types = ("Regular Season",)
    games_pick = "Regular season"

D = season_data(STAMP, season, types, EG)
F, TG, P, W = D["fouls"], D["tg"], D["players"], D["wins"]
BASE = D["base"]
TEAM_IDS = sorted(TG.team_id.unique(), key=lambda t: ABBR.get(t, t))
trips_all = F[F.trip]
trips = F[F.counts]
n_games = TG.game_id.nunique()
trip_val = trips.value.mean() if len(trips) else np.nan

# ───────────────────────── hero ─────────────────────────
st.markdown(f"""
<div class="bs-hero">
  <div class="bs-top">
    <div class="bs-light"><i></i><i></i><i></i></div>
    <div>
      <div class="bs-by">McCadeP8 · NBA</div>
      <h1>Bonus <span>Stats</span></h1>
      <p>Every team foul of the season, tracked play by play. See who lives at the line once the opponent is in the penalty,
      who keeps their own team out of it, what happens when teams foul on purpose late, and how many wins it all adds up to.</p>
    </div>
  </div>
  <div class="bs-chips">
    <span class="bs-chip"><b>{season}</b>{games_pick.lower()}</span>
    <span class="bs-chip"><b>{n_games:,}</b>games</span>
    <span class="bs-chip"><b>{len(trips):,}</b>bonus trips{' (adjusted)' if EG.on else ''}</span>
    <span class="bs-chip"><b>{pct(trips.ftm.sum() / max(trips.fta.sum(), 1))}</b>FT% in the bonus</span>
    <span class="bs-chip"><b>{trip_val:.2f}</b>pts per trip vs <b>{BASE:.2f}</b>for a side-out</span>
    <span class="bs-chip"><b>{PPW:.1f}</b>points = 1 win</span>
  </div>
</div>""", unsafe_allow_html=True)

tabs = st.tabs(["🚦 Bonus Board", "🎯 Foul Magnets", "⏱️ Bonus Minutes", "🛡️ Keep 'Em Out", "⏰ Endgame", "🏀 Team Lab", "🏆 Wins Added", "📖 Rulebook"])


# ───────────────────────── charts ─────────────────────────
def shares_long(sh: pd.DataFrame) -> pd.DataFrame:
    sh = sh.copy()
    sh["team"] = sh.team_id.map(ABBR)
    long = sh.melt(id_vars=["team", "team_id", "total"], value_vars=["green_pct", "yellow_pct", "red_pct"], var_name="k", value_name="pct")
    long["state"] = long.k.map({"green_pct": STATE_LABEL[2], "yellow_pct": STATE_LABEL[1], "red_pct": STATE_LABEL[0]})
    long["ord"] = long.k.map({"green_pct": 0, "yellow_pct": 1, "red_pct": 2})
    long["mins"] = long.pct * long.total / 60
    return long


def sort_teams(sh: pd.DataFrame, how: str) -> list[str]:
    sh = sh.assign(team=sh.team_id.map(ABBR), bonus=sh.green_pct + sh.yellow_pct)
    if how == "Team":
        return sorted(sh.team)
    key = "green_pct" if how == "Most green" else "bonus"
    return sh.sort_values([key, "green_pct"], ascending=False).team.tolist()


def stacked_chart(sh: pd.DataFrame, title: str, how: str, height: int = 560, highlight: str | None = None, zoom: bool = False) -> alt.Chart:
    order = sort_teams(sh, how)
    long = shares_long(sh)
    if zoom:
        long = long[long.ord < 2]
    xmax = 1.0 if not zoom else min(1.0, float(long.groupby("team").pct.sum().max()) * 1.05 + 0.01)
    base = alt.Chart(long, title=title)
    bars = base.mark_bar(stroke=BG, strokeWidth=0.4).encode(
        y=alt.Y("team:N", sort=order, title=None, scale=alt.Scale(paddingInner=0.22),
                axis=alt.Axis(labelFontSize=11.5, ticks=False, domain=False, labelOverlap=False)),
        x=alt.X("pct:Q", stack="zero", title=None, scale=alt.Scale(domain=[0, xmax], nice=False), axis=alt.Axis(format="%", tickCount=5)),
        color=alt.Color("state:N", scale=STATE_SCALE, legend=None),
        order=alt.Order("ord:Q"),
        opacity=(alt.condition(alt.datum.team == highlight, alt.value(1), alt.value(0.55)) if highlight else alt.value(1)),
        tooltip=[alt.Tooltip("team:N", title="Team"), alt.Tooltip("state:N", title="State"), alt.Tooltip("pct:Q", title="Share", format=".1%"),
                 alt.Tooltip("mins:Q", title="Minutes", format=",.0f")],
    )
    g = long[long.ord == 0]
    lbl = alt.Chart(g).mark_text(align="left", dx=4, color=INK, fontSize=11, fontWeight=700).encode(
        y=alt.Y("team:N", sort=order), x=alt.value(2), text=alt.Text("pct:Q", format=".0%"))
    return (bars + lbl).properties(height=height)


def heat_chart(h: pd.DataFrame, metric: str, view: str, order: list[str]) -> alt.Chart:
    h = h.assign(team=h.team_id.map(ABBR), m1=h.minute + (h.t0.diff().fillna(60).clip(lower=0).iloc[1] / 60 if len(h) > 1 else 1))
    hi = GREEN if view == "offense" else RED
    rects = alt.Chart(h).mark_rect(stroke=None).encode(
        x=alt.X("minute:Q", title="Game minute", scale=alt.Scale(domain=[0, 48], nice=False),
                axis=alt.Axis(values=list(range(0, 49, 6)), labelExpr="datum.value == 0 ? 'Tip' : datum.value % 12 == 0 ? 'End Q' + datum.value/12 : datum.value")),
        x2="m1:Q",
        y=alt.Y("team:N", sort=order, title=None, axis=alt.Axis(ticks=False, domain=False, labelFontSize=12, labelOverlap=False)),
        color=alt.Color(f"{metric}:Q", title="Share of games", scale=alt.Scale(range=[PANEL, DARK, hi], domain=[0, 0.5, 1] if metric == "in_pen" else [0, 0.3, 0.65],
                                                                                  clamp=True), legend=alt.Legend(format="%", gradientLength=260)),
        tooltip=[alt.Tooltip("team:N", title="Team"), alt.Tooltip("minute:Q", title="Minute", format=".1f"),
                 alt.Tooltip("in_pen:Q", title="In the penalty", format=".0%"), alt.Tooltip("green:Q", title="Cashing", format=".0%")],
    )
    rules = alt.Chart(pd.DataFrame({"x": [12, 24, 36]})).mark_rule(color=LIGHTER, strokeDash=[4, 3], opacity=0.5).encode(x="x:Q")
    return (rects + rules).properties(height=600)


def game_strip_chart(gq: pd.DataFrame, order: list[str]) -> alt.Chart:
    """Thirty rows, one horizontal green/yellow/red segment per game, games end to end."""
    idx = {t: i for i, t in enumerate(order)}
    rows = []
    for k, lab, c in (("green_pct", STATE_LABEL[2], 0), ("yellow_pct", STATE_LABEL[1], 1), ("red_pct", STATE_LABEL[0], 2)):
        rows.append(gq.assign(state=lab, ord=c, val=gq[k]))
    L = pd.concat(rows, ignore_index=True)
    L = L.sort_values(["team", "game_no", "ord"])
    L["cum0"] = L.groupby(["team", "game_no"]).val.cumsum() - L.val
    L["cum1"] = L.cum0 + L.val
    L["row"] = L.team.map(idx)
    # each game fills one slot of the row, split left to right green -> yellow -> red,
    # so consecutive games run into each other like one long strip
    L["y0"] = L.row + 0.1
    L["y1"] = L.row + 0.9
    L["x0"] = L.game_no - 0.5 + L.cum0
    L["x1"] = L.game_no - 0.5 + L.cum1
    labels = json.dumps(order)
    max_g = int(L.game_no.max()) if len(L) else 82
    ch = alt.Chart(L).mark_rect(stroke=BG, strokeWidth=0.25).encode(
        x=alt.X("x0:Q", title="Game number", scale=alt.Scale(domain=[0.5, max_g + 0.5], nice=False), axis=alt.Axis(tickMinStep=1, format="d")),
        x2="x1:Q",
        y=alt.Y("y0:Q", title=None, scale=alt.Scale(domain=[len(order), 0], nice=False),
                axis=alt.Axis(values=[i + 0.5 for i in range(len(order))], labelExpr=f"{labels}[floor(datum.value)]", grid=False, ticks=False,
                              domain=False, labelFontSize=12, labelOverlap=False)),
        y2="y1:Q",
        color=alt.Color("state:N", scale=STATE_SCALE, legend=None),
        tooltip=[alt.Tooltip("team:N", title="Team"), alt.Tooltip("game_no:Q", title="Game"), alt.Tooltip("date:N", title="Date"),
                 alt.Tooltip("opp:N", title="Opponent"), alt.Tooltip("state:N", title="State"), alt.Tooltip("val:Q", title="Share", format=".0%")],
    )
    return ch.properties(height=max(560, 22 * len(order)))


def game_shares(seg: pd.DataFrame, periods: list[int] | None) -> pd.DataFrame:
    s = seg if periods is None else seg[seg.period.isin(periods)]
    sh = M.time_shares(s, ["team_id", "game_id"])
    sh = sh.merge(TG[["team_id", "game_id", "game_no", "date", "opp_id", "home"]], on=["team_id", "game_id"])
    sh["team"] = sh.team_id.map(ABBR)
    sh["opp"] = np.where(sh.home, "vs ", "@ ") + sh.opp_id.map(ABBR)
    return sh


# ═════════════════════════ TAB 1: BONUS BOARD ═════════════════════════
with tabs[0]:
    c1, c2, c3, c4 = st.columns([1.1, 1.3, 1.1, 1.1])
    view_lbl = c1.segmented_control("View", ["Offense", "Defense"], default="Offense", key="bb_view") or "Offense"
    layout = c2.segmented_control("Layout", ["Season by quarter", "Game by game"], default="Season by quarter", key="bb_layout") or "Season by quarter"
    how = c3.selectbox("Sort", ["Most green", "Most bonus time", "Team"], key="bb_sort")
    adj = c4.toggle("Endgame-adjusted clock", value=EG.on, key="bb_adj",
                    help="When on, a trip from a late intentional foul doesn't turn the light green; the team stays yellow.")
    view = view_lbl.lower()
    seg = D[f"seg_{view}_{int(adj)}"]
    if view == "offense":
        note("<b>Offense view:</b> how long each team spends with its opponent in the penalty. "
             "Green means they have already been to the line on a bonus trip that period; yellow means the opponent has 4 fouls (3 in OT) "
             "but no bonus free throws have come yet; red means the opponent is still under the limit.")
    else:
        note("<b>Defense view:</b> the same light, from the other side. How long each team spends with <b>its opponent</b> in the bonus. "
             "Lots of red here is good: a disciplined defense that stays under the foul limit.")
    legend(view)

    if layout == "Season by quarter":
        o1, o2 = st.columns([1, 3])
        zoom = o1.checkbox("Zoom to bonus time (hide red)", value=False, key="bb_zoom",
                           help="Red is about three-quarters of every game. Hide it to compare the green and yellow up close.")
        show_ot = o2.checkbox("Add an overtime chart", value=False, key="bb_ot")
        full = M.time_shares(seg, ["team_id"])
        show(stacked_chart(full, f"Full game · share of every minute, {season}", how, height=620, zoom=zoom))
        cols = st.columns(2)
        for i, q in enumerate([1, 2, 3, 4]):
            sh = M.time_shares(seg[seg.period == q], ["team_id"])
            with cols[i % 2]:
                show(stacked_chart(sh, f"{period_label(q)}", how, height=600, zoom=zoom))
        if show_ot:
            ot = seg[seg.period >= 5]
            if len(ot):
                show(stacked_chart(M.time_shares(ot, ["team_id"]), "Overtime (all OT periods)", how, height=560, zoom=zoom))
            else:
                st.info("No overtime in this sample.")

        st.markdown("### When the bonus arrives")
        st.caption("Each row is a team, each cell one minute of regulation. Brighter cells mean more of that team's games were in that state at that minute. "
                   "The ramp inside every quarter is the foul count building up; the late-quarter glow is the 2:00 rule kicking in.")
        hm = st.segmented_control("Shade by", ["In the penalty (yellow + green)", "Cashing it (green)"], default="In the penalty (yellow + green)",
                                  key="bb_heat") or "In the penalty (yellow + green)"
        heat = M.minute_heat(seg, 60)
        tot = heat.groupby("team_id")["in_pen" if hm.startswith("In") else "green"].mean().sort_values(ascending=False)
        show(heat_chart(heat, "in_pen" if hm.startswith("In") else "green", view, [ABBR[t] for t in tot.index]))
    else:
        q_pick = st.segmented_control("Quarter", ["Q1", "Q2", "Q3", "Q4", "Full game"], default="Q1", key="bb_q") or "Q1"
        periods = None if q_pick == "Full game" else [int(q_pick[1])]
        gq = game_shares(seg, periods)
        season_sh = M.time_shares(seg if periods is None else seg[seg.period.isin(periods)], ["team_id"])
        order = sort_teams(season_sh, how)
        st.caption(f"{q_pick}: each row reads left to right, one game after another. Every game's slot splits green / yellow / red by its share of that {'game' if periods is None else 'quarter'}. "
                   "Hover any bar for the date and opponent. Rows sort by the season total.")
        show(game_strip_chart(gq, order))


# ═════════════════════════ TAB 2: FOUL MAGNETS ═════════════════════════
with tabs[1]:
    st.markdown("### Who draws fouls in the bonus")
    note(f"A <b>bonus trip</b> is a common or loose-ball foul by a team already in the penalty: two free throws that would otherwise have been a side-out inbound. "
         f"<b>Pts added</b> is what each trip produced (both free throws, plus any putback after a missed second) minus the "
         f"<b>{BASE:.2f}</b> points an average side-out possession is worth this season. Shooting fouls carry their own free throws, so they never count as bonus trips.")
    pl = name_cols(P[P.trips > 0])
    league_ft = trips.ftm.sum() / max(trips.fta.sum(), 1)
    kpis([
        ("Bonus trips", f"{len(trips):,}", f"{len(trips) / max(n_games, 1) / 2:.2f} per team-game", "g"),
        ("FT% on trips", pct(league_ft), f"{int(trips.ftm.sum()):,} of {int(trips.fta.sum()):,}", ""),
        ("Pts per trip", f"{trip_val:.2f}", "FTs plus putbacks", ""),
        ("Side-out baseline", f"{BASE:.2f}", f"from {INFO['seasons'][season]['sideout_n']:,} common fouls", "y"),
        ("Added per trip", f"{trip_val - BASE:+.2f}", "the bonus premium", "g"),
        ("Late intentional trips", f"{int(F.intent.sum()):,}", "stripped" if EG.on else "kept (adjustment off)", "r"),
    ])
    c1, c2, c3 = st.columns([1, 1, 2])
    team_f = c1.selectbox("Team", ["All teams"] + [ABBR[t] for t in TEAM_IDS], key="fm_team")
    sort_opts = {"Bonus trips": ("trips", False), "Pts added": ("added", False), "Trips per 36 bonus min": ("trips_36b", False),
                 "FT% on trips": ("ft_pct", False), "All FTA in the bonus": ("b_fta", False)}
    sort_by = c2.selectbox("Sort by", list(sort_opts), key="fm_sort")
    df = pl if team_f == "All teams" else pl[pl.team == team_f]
    if sort_by in ("Trips per 36 bonus min", "FT% on trips"):
        df = df[df.trips >= 10]
    df = ranked(df, *sort_opts[sort_by], n=60)
    vmax = max(df.trips.max(), 1) if len(df) else 1
    table(df, [
        col("rk", "#", "rank"), col("head", "", "img"), col("player", "Player", "strong"), col("logo", "", "logo"), col("gp", "GP", "num"),
        col("trips", "Bonus trips", "bar", vmax=vmax, color=GREEN, tip="Non-shooting fouls drawn while the opponent was in the penalty"),
        col("fta", "FTA", "num"), col("ftm", "FTM", "num"), col("ft_pct", "FT%", "num", "{:.1%}"),
        col("added", "Pts added", "num", "{:+.1f}", tip="Trip points minus the side-out baseline", signed=True),
        col("trips_36b", "Trips / 36 bonus min", "num", "{:.2f}", tip="Bonus trips per 36 minutes played with the opponent in the penalty"),
        col("b_fta", "All bonus FTA", "num", tip="Every free throw taken with the opponent in the penalty, shooting fouls included"),
        col("i_trips", "Intentional trips", "num", tip="Late-game intentional bonus trips (shown even when stripped)"),
    ])

    st.markdown("### Volume vs. finishing")
    sc = pl[pl.trips >= 12].copy()
    if len(sc):
        sc["label"] = np.where(sc.trips.rank(ascending=False) <= 12, sc.player, "")
        pts_ = alt.Chart(sc).mark_circle(stroke=BG, strokeWidth=1, opacity=0.85).encode(
            x=alt.X("trips_36b:Q", title="Bonus trips per 36 bonus minutes", scale=alt.Scale(zero=False)),
            y=alt.Y("ft_pct:Q", title="FT% on bonus trips", axis=alt.Axis(format="%"), scale=alt.Scale(zero=False)),
            size=alt.Size("trips:Q", title="Trips", scale=alt.Scale(range=[40, 900])),
            color=alt.Color("added:Q", title="Pts added", scale=alt.Scale(range=[RED, GOLD, GREEN], domainMid=0)),
            tooltip=["player", "team", "trips", alt.Tooltip("ft_pct:Q", format=".1%"), alt.Tooltip("trips_36b:Q", format=".2f"),
                     alt.Tooltip("added:Q", format="+.1f")])
        txt = alt.Chart(sc).mark_text(dy=-14, color=LIGHTER, fontWeight=700, fontSize=12).encode(x="trips_36b:Q", y="ft_pct:Q", text="label:N")
        rule = alt.Chart(pd.DataFrame({"y": [league_ft]})).mark_rule(color=LIGHT, strokeDash=[5, 4]).encode(y="y:Q")
        show((pts_ + txt + rule).properties(height=520))
        st.caption("Dashed line: league FT% on bonus trips. Top-right is the dream: gets there often and makes them.")


# ═════════════════════════ TAB 3: BONUS MINUTES ═════════════════════════
with tabs[2]:
    st.markdown("### Who plays when the bonus is on")
    note("Bonus time is not spread evenly. It piles up at the end of quarters, which is often when coaches have their second unit or their closing group out there. "
         "<b>O-bonus %</b> is the share of a player's minutes with his team shooting in the bonus. <b>Team %</b> is the same share for his team across "
         "the exact games he played, so <b>Δ</b> shows whether his minutes lean toward bonus time or away from it.")
    bm = name_cols(P[P["min"] >= min_minutes]).copy()
    bm["ob_delta"] = bm.ob_pct - bm.team_ob_pct
    bm["db_delta"] = bm.db_pct - bm.team_db_pct
    bm["ob_min"] = bm.secs_ob / 60
    bm["pf48_ob"] = bm.pf_ob / bm.secs_ob.where(bm.secs_ob > 0) * 2880
    bm["pf48_nob"] = bm.pf_nob / (bm.secs - bm.secs_ob).where(lambda x: x > 0) * 2880
    bm["lift"] = bm.pf48_ob - bm.pf48_nob
    c1, c2 = st.columns([1, 3])
    team_b = c1.selectbox("Team", ["All teams"] + [ABBR[t] for t in TEAM_IDS], key="bm_team")
    sort_b = c2.segmented_control("Sort", ["Most bonus-heavy", "Least bonus-heavy", "Most bonus minutes", "Biggest scoring lift"],
                                  default="Most bonus-heavy", key="bm_sort") or "Most bonus-heavy"
    dfb = bm if team_b == "All teams" else bm[bm.team == team_b]
    key, asc = {"Most bonus-heavy": ("ob_delta", False), "Least bonus-heavy": ("ob_delta", True),
                "Most bonus minutes": ("ob_min", False), "Biggest scoring lift": ("lift", False)}[sort_b]
    dfb = ranked(dfb, key, asc, n=60)
    table(dfb, [
        col("rk", "#", "rank"), col("head", "", "img"), col("player", "Player", "strong"), col("logo", "", "logo"),
        col("min", "MIN", "num"), col("ob_min", "Bonus MIN", "bar", vmax=max(bm.ob_min.max(), 1), color=GREEN),
        col("ob_pct", "O-bonus %", "num", "{:.1%}"), col("team_ob_pct", "Team %", "num", "{:.1%}"),
        col("ob_delta", "Δ", "num", "{:+.1%}", signed=True, tip="Player O-bonus % minus his team's in the same games"),
        col("db_pct", "D-bonus %", "num", "{:.1%}", tip="Share of his minutes with the opponent shooting in the bonus"),
        col("db_delta", "Δ D", "num", "{:+.1%}", tip="Negative = he plays less of the time his team is in the penalty"),
        col("pf48_ob", "Team pts/48 in bonus", "num", "{:.1f}", tip="Team points per 48 with him on the floor and the opponent in the penalty"),
        col("pf48_nob", "…out of bonus", "num", "{:.1f}"),
        col("lift", "Lift", "num", "{:+.1f}", signed=True),
    ])
    st.markdown("### Leaning in vs. leaning out")
    pool = bm.dropna(subset=["ob_delta"])
    if len(pool) > 10:
        dv = pd.concat([pool.nlargest(12, "ob_delta"), pool.nsmallest(12, "ob_delta")]).drop_duplicates("player_id")
        dv["who"] = dv.player + " · " + dv.team
        bars = alt.Chart(dv).mark_bar(cornerRadius=3).encode(
            y=alt.Y("who:N", sort=alt.EncodingSortField("ob_delta", order="descending"), title=None),
            x=alt.X("ob_delta:Q", title="Share of minutes in the bonus, vs. team", axis=alt.Axis(format="+%")),
            color=alt.condition(alt.datum.ob_delta > 0, alt.value(GREEN), alt.value(RED)),
            tooltip=["player", "team", alt.Tooltip("ob_pct:Q", format=".1%", title="Player"), alt.Tooltip("team_ob_pct:Q", format=".1%", title="Team"),
                     alt.Tooltip("min:Q", format=",.0f", title="Minutes")])
        show(bars.properties(height=560))


# ═════════════════════════ TAB 4: KEEP 'EM OUT ═════════════════════════
with tabs[3]:
    st.markdown("### Keeping your team out of the bonus")
    note("Every team foul pushes the opponent closer to free throws. The best defenders keep their hands clean <i>and</i> their team under the limit. "
         "<b>On / Off</b> compares how often the opponent is in the bonus with him on the floor vs. off it (same games). Negative is good. "
         "<b>Penalty fouls</b> are the ones that put his team over the limit; <b>Trips given</b> are his fouls that sent the opponent to the line on a bonus trip.")
    ko = name_cols(P[P["min"] >= min_minutes]).copy()
    ko["onoff"] = ko.db_pct - ko.off_db_pct
    ko["gift_36"] = ko.c_trips / ko["min"] * 36
    c1, c2 = st.columns([1, 3])
    team_k = c1.selectbox("Team", ["All teams"] + [ABBR[t] for t in TEAM_IDS], key="ko_team")
    sort_k = c2.segmented_control("Sort", ["Best on / off", "Fewest fouls per 36", "Fewest trips given", "Most costly"],
                                  default="Best on / off", key="ko_sort") or "Best on / off"
    dfk = ko if team_k == "All teams" else ko[ko.team == team_k]
    key, asc = {"Best on / off": ("onoff", True), "Fewest fouls per 36": ("fouls_36", True), "Fewest trips given": ("gift_36", True),
                "Most costly": ("c_added", False)}[sort_k]
    dfk = ranked(dfk, key, asc, n=60)
    table(dfk, [
        col("rk", "#", "rank"), col("head", "", "img"), col("player", "Player", "strong"), col("logo", "", "logo"), col("min", "MIN", "num"),
        col("fouls", "Team fouls", "num", tip="Fouls that count toward the team total (no offensive fouls or technicals)"),
        col("fouls_36", "Per 36", "num", "{:.2f}"), col("enters", "Penalty fouls", "num", tip="Fouls that put his team in the penalty"),
        col("c_trips", "Trips given", "num"), col("gift_36", "Trips given / 36", "num", "{:.2f}"),
        col("c_added", "Pts conceded", "num", "{:+.1f}", tip="Value of those trips over a side-out"),
        col("db_pct", "Opp bonus % (on)", "num", "{:.1%}"), col("off_db_pct", "(off)", "num", "{:.1%}"),
        col("onoff", "On / Off", "num", "{:+.1%}", signed=False, tip="Negative = opponent in the bonus less often with him on the floor"),
    ])
    st.markdown("### Clean hands, clean team")
    sk = ko.dropna(subset=["onoff", "fouls_36"])
    if len(sk):
        sk["label"] = np.where((sk.onoff.rank() <= 8) | (sk.fouls_36.rank() <= 5) | (sk.onoff.rank(ascending=False) <= 4), sk.player, "")
        mx, my = sk.fouls_36.median(), 0
        pts_ = alt.Chart(sk).mark_circle(size=90, stroke=BG, strokeWidth=1, opacity=0.85).encode(
            x=alt.X("fouls_36:Q", title="Team fouls per 36 minutes", scale=alt.Scale(zero=False)),
            y=alt.Y("onoff:Q", title="Opponent bonus share, on minus off", axis=alt.Axis(format="+%"), scale=alt.Scale(reverse=True)),
            color=alt.Color("onoff:Q", scale=alt.Scale(range=[GREEN, GOLD, RED], domainMid=0), legend=None),
            tooltip=["player", "team", alt.Tooltip("fouls_36:Q", format=".2f"), alt.Tooltip("onoff:Q", format="+.1%"), alt.Tooltip("min:Q", format=",.0f")])
        txt = alt.Chart(sk).mark_text(dy=-12, color=LIGHTER, fontWeight=700, fontSize=12).encode(x="fouls_36:Q", y="onoff:Q", text="label:N")
        r1 = alt.Chart(pd.DataFrame({"x": [mx]})).mark_rule(color=GRID, strokeDash=[4, 4]).encode(x="x:Q")
        r2 = alt.Chart(pd.DataFrame({"y": [my]})).mark_rule(color=GRID, strokeDash=[4, 4]).encode(y="y:Q")
        show((r1 + r2 + pts_ + txt).properties(height=520))
        st.caption("Up and to the left is the sweet spot: rarely fouls, and the opponent is in the bonus less often when he plays.")


# ═════════════════════════ TAB 5: ENDGAME ═════════════════════════
with tabs[4]:
    st.markdown("### The intentional-foul adjustment")
    rule_txt = (f"in the 4th quarter or overtime, inside the final <b>{mmss(EG.seconds)}</b>, with the fouling team trailing by 1 to <b>{EG.max_deficit}</b>"
                + (f", or leading by exactly 3 inside the final {int(UP3_SECONDS)} seconds (foul-up-3)" if EG.up3 else ""))
    note(f"Late in close games, the trailing team fouls on purpose to stop the clock. Those trips pile up bonus free throws that say more about the scoreboard "
         f"than about the player drawing them. A bonus trip counts as <b>intentional</b> when it comes {rule_txt}. "
         f"The adjustment is <b>{'ON' if EG.on else 'OFF'}</b>: change it, and the definition, in the sidebar.")
    it = trips_all[trips_all.intent]
    reg = trips_all[~trips_all.intent]
    kpis([
        ("Intentional trips", f"{len(it):,}", f"{len(it) / max(len(trips_all), 1):.1%} of all bonus trips", "r"),
        ("FT% when hacked", pct(it.ftm.sum() / max(it.fta.sum(), 1)), "intentional trips", "y"),
        ("FT% otherwise", pct(reg.ftm.sum() / max(reg.fta.sum(), 1)), "every other bonus trip", "g"),
        ("Points from intent", f"{int(it.ftm.sum()):,}", f"{it.ftm.sum() / max(n_games, 1):.2f} per game", ""),
    ])
    st.markdown("#### Bonus trips by time left in the 4th")
    q4 = trips_all[trips_all.period == 4].copy()
    if len(q4):
        q4["bin"] = (q4.clock // 30) * 30
        q4["kind"] = np.where(q4.intent, "Intentional", "Regular")
        hb = q4.groupby(["bin", "kind"]).size().rename("n").reset_index()
        hb["left"] = hb.bin / 60
        ch = alt.Chart(hb).mark_bar(width={"band": 0.9}).encode(
            x=alt.X("left:Q", title="Minutes left in the 4th", scale=alt.Scale(domain=[12, 0], nice=False), bin=False),
            y=alt.Y("n:Q", title="Bonus trips", stack="zero"),
            color=alt.Color("kind:N", scale=alt.Scale(domain=["Regular", "Intentional"], range=[GREEN, RED]), title=None),
            tooltip=[alt.Tooltip("left:Q", title="Min left", format=".1f"), "kind", "n"])
        show(ch.mark_bar(size=9).properties(height=320))
        st.caption("The red wall in the final two minutes is why the adjustment exists.")
    c1, c2 = st.columns(2)
    with c1:
        st.markdown("#### Teams that foul to extend")
        tf = it.groupby("team_id").agg(n=("trip", "size"), ftm=("ftm", "sum"), fta=("fta", "sum")).reset_index()
        tf["team"] = tf.team_id.map(ABBR)
        tf["logo"] = tf.team_id.map(TEAMS.logo)
        tf["ft"] = tf.ftm / tf.fta
        tf = ranked(tf, "n", n=30)
        table(tf, [col("rk", "#", "rank"), col("logo", "", "logo"), col("team", "Team", "strong"),
                   col("n", "Intentional fouls", "bar", vmax=max(tf.n.max(), 1) if len(tf) else 1, color=RED),
                   col("ft", "Opp FT%", "num", "{:.1%}", tip="How well opponents shot when this team fouled on purpose")], max_height=520)
    with c2:
        st.markdown("#### Who gets hacked")
        ht = it.groupby("drawer_id").agg(n=("trip", "size"), ftm=("ftm", "sum"), fta=("fta", "sum")).reset_index()
        ht = name_cols(ht, "drawer_id", "drawer_id")
        ht["team_id"] = ht.drawer_id.map(P.set_index("player_id").team_id)
        ht["logo"] = ht.team_id.map(TEAMS.logo)
        ht["ft"] = ht.ftm / ht.fta
        reg_ft = reg.groupby("drawer_id").agg(rf=("ftm", "sum"), ra=("fta", "sum"))
        ht = ht.join(reg_ft, on="drawer_id")
        ht["reg_ft"] = ht.rf / ht.ra
        ht = ranked(ht, "n", n=30)
        table(ht, [col("rk", "#", "rank"), col("head", "", "img"), col("player", "Player", "strong"), col("logo", "", "logo"),
                   col("n", "Times hacked", "bar", vmax=max(ht.n.max(), 1) if len(ht) else 1, color=GOLD),
                   col("ft", "FT% hacked", "num", "{:.1%}"), col("reg_ft", "FT% other trips", "num", "{:.1%}")], max_height=520)

    st.markdown("#### How the adjustment moves the leaderboard")
    raw_ct = trips_all.groupby("drawer_id").size().rename("raw")
    adj_ct = trips_all[~trips_all.intent].groupby("drawer_id").size().rename("adj")
    mv = pd.concat([raw_ct, adj_ct], axis=1).fillna(0)
    mv["raw_rk"] = mv.raw.rank(ascending=False, method="min")
    mv["adj_rk"] = mv.adj.rank(ascending=False, method="min")
    mv["move"] = mv.raw_rk - mv.adj_rk
    mv = mv.reset_index().rename(columns={"index": "drawer_id"})
    mv = name_cols(mv, "drawer_id", "drawer_id")
    mv["team_id"] = mv.drawer_id.map(P.set_index("player_id").team_id)
    mv["logo"] = mv.team_id.map(TEAMS.logo)
    mv = mv[(mv.raw_rk <= 40) | (mv.adj_rk <= 40)].sort_values("move")
    mv["moved"] = mv.move.map(lambda x: f"▲ {int(x)}" if x > 0 else (f"▼ {int(-x)}" if x < 0 else "–"))
    mv["mcls"] = mv.move
    table(mv.head(25), [col("head", "", "img"), col("player", "Player", "strong"), col("logo", "", "logo"),
                        col("raw", "Trips (raw)", "num"), col("raw_rk", "Rank", "num"), col("adj", "Trips (adjusted)", "num"),
                        col("adj_rk", "Rank", "num"), col("move", "Moved", "num", "{:+.0f}", signed=True)], max_height=520)
    st.caption("Biggest fallers first: players whose bonus numbers lean on late-game hacks.")


# ═════════════════════════ TAB 6: TEAM LAB ═════════════════════════
with tabs[5]:
    abbrs = [ABBR[t] for t in TEAM_IDS]
    want = str(QP.get("team", FAV_TEAM)).upper()
    default_i = abbrs.index(want) if want in abbrs else (abbrs.index(FAV_TEAM) if FAV_TEAM in abbrs else 0)
    pick = st.selectbox("Team", abbrs, index=default_i, key="tl_team",
                        format_func=lambda a: f"{a} · {TEAMS.loc[TEAMS.abbr == a, 'name'].iloc[0]}")
    tid = TEAMS.index[TEAMS.abbr == pick][0]
    trow = TEAMS.loc[tid]
    so, sd = D["seg_offense_0"], D["seg_defense_0"]
    so_a, sd_a = D[f"seg_offense_{int(EG.on)}"], D[f"seg_defense_{int(EG.on)}"]
    sh_o = M.time_shares(so_a, ["team_id"]).set_index("team_id")
    sh_d = M.time_shares(sd_a, ["team_id"]).set_index("team_id")
    sh_o["bonus"] = sh_o.green_pct + sh_o.yellow_pct
    sh_d["bonus"] = sh_d.green_pct + sh_d.yellow_pct
    Wt = W.set_index("team_id")
    Wt["o_pg"] = Wt.o_trips / Wt.gp
    Wt["d_pg"] = Wt.d_trips / Wt.gp
    rec = TG[TG.team_id == tid]
    wl = f"{int(rec.win.sum())}-{int((~rec.win).sum())}"

    def rk(series: pd.Series, asc: bool) -> str:
        r = series.rank(ascending=asc, method="min")
        n = int(r.loc[tid])
        suf = "th" if 10 <= n % 100 <= 20 else {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
        return f"{n}{suf}"

    def rk_color(series: pd.Series, asc: bool) -> str:
        r = series.rank(ascending=asc, method="min").loc[tid]
        return GREEN if r <= 10 else (GOLD if r <= 20 else RED)

    cards = [
        ("Off. bonus time", pct(sh_o.bonus.loc[tid], 1), sh_o.bonus, False),
        ("Off. green time", pct(sh_o.green_pct.loc[tid], 1), sh_o.green_pct, False),
        ("Trips drawn / g", f"{Wt.o_pg.loc[tid]:.2f}", Wt.o_pg, False),
        ("Opp bonus time", pct(sh_d.bonus.loc[tid], 1), sh_d.bonus, True),
        ("Trips given / g", f"{Wt.d_pg.loc[tid]:.2f}", Wt.d_pg, True),
        ("Bonus wins", f"{Wt.net_wins.loc[tid]:+.2f}", Wt.net_wins, False),
    ]
    rk_html = "".join(f'<div class="rk"><span>{l}</span><b style="color:{rk_color(s, a)}">{v}</b><small>{rk(s, a)} of {len(s)}</small></div>'
                      for l, v, s, a in cards)
    st.markdown(f"""<div class="bs-team" style="--tc:{trow.color}; --ta:{trow.alt_color}">
      <img src="{trow.logo}"><div><div class="n">{html.escape(trow['name'])}</div>
      <div class="s">{season} · {wl} · {len(rec)} games · {games_pick.lower()}</div></div>
      <div class="ranks">{rk_html}</div></div>""", unsafe_allow_html=True)

    # quarter by quarter vs league
    st.markdown("### Quarter by quarter")
    qq = []
    for view_name, segv in (("Offense", so_a), ("Defense", sd_a)):
        s4 = segv.assign(q=np.where(segv.period <= 4, "Q" + segv.period.astype(str), "OT"))
        t_sh = M.time_shares(s4[s4.team_id == tid], ["q"]).assign(who=pick)
        l_sh = M.time_shares(s4, ["q"]).assign(who="League")
        qq.append(pd.concat([t_sh, l_sh]).assign(view=view_name))
    qq = pd.concat(qq)
    ql = qq.melt(id_vars=["q", "who", "view"], value_vars=["green_pct", "yellow_pct", "red_pct"], var_name="k", value_name="pct")
    ql["state"] = ql.k.map({"green_pct": STATE_LABEL[2], "yellow_pct": STATE_LABEL[1], "red_pct": STATE_LABEL[0]})
    ql["ord"] = ql.k.map({"green_pct": 0, "yellow_pct": 1, "red_pct": 2})
    ql["lab"] = ql.q + " · " + np.where(ql.who == "League", "league", ql.who)
    lab_order = [f"{q} · {w}" for q in ("Q1", "Q2", "Q3", "Q4", "OT") for w in (pick, "league")]
    qcols = st.columns(2)
    for i, v in enumerate(["Offense", "Defense"]):
        sub = ql[ql.view == v]
        ch = alt.Chart(sub, title=f"{v}: {'their' if v == 'Offense' else 'opponents’'} bonus light").mark_bar().encode(
            y=alt.Y("lab:N", title=None, sort=lab_order, scale=alt.Scale(paddingInner=0.18),
                    axis=alt.Axis(labelFontSize=12.5, labelOverlap=False, ticks=False, domain=False,
                                  labelColor={"condition": {"test": "indexof(datum.value, 'league') >= 0", "value": MUTED}, "value": INK})),
            x=alt.X("pct:Q", stack="zero", title=None, axis=alt.Axis(format="%"), scale=alt.Scale(domain=[0, 1], nice=False)),
            color=alt.Color("state:N", scale=STATE_SCALE, legend=None), order="ord:Q",
            opacity=alt.condition("indexof(datum.lab, 'league') >= 0", alt.value(0.55), alt.value(1)),
            tooltip=["who", "q", "state", alt.Tooltip("pct:Q", format=".1%")])
        with qcols[i]:
            show(ch.properties(height=330))
    legend("offense")

    # clock when the penalty hits
    st.markdown("### When the penalty hits")
    pc_o, pc_d = M.penalty_clock(so), M.penalty_clock(sd)

    def clock_summary(pc: pd.DataFrame) -> pd.DataFrame:
        g = pc.groupby(["team_id", "period"]).agg(n=("game_id", "size"), reached=("pen_clock", "count"), pen=("pen_clock", "mean"),
                                                 cashed=("green_clock", "count"), grn=("green_clock", "mean")).reset_index()
        g["reach_pct"] = g.reached / g.n
        g["cash_pct"] = g.cashed / g.n
        return g

    co, cd = clock_summary(pc_o), clock_summary(pc_d)
    lo, ld = co.groupby("period")[["reach_pct", "pen", "cash_pct", "grn"]].mean(), cd.groupby("period")[["reach_pct", "pen", "cash_pct", "grn"]].mean()
    rows = []
    for q in (1, 2, 3, 4):
        a = co[(co.team_id == tid) & (co.period == q)]
        b = cd[(cd.team_id == tid) & (cd.period == q)]
        if not len(a) or not len(b):
            continue
        a, b = a.iloc[0], b.iloc[0]
        rows.append({"q": f"Q{q}", "o_reach": a.reach_pct, "o_pen": a.pen, "o_cash": a.cash_pct, "lg_o_pen": lo.loc[q, "pen"],
                     "d_reach": b.reach_pct, "d_pen": b.pen, "d_cash": b.cash_pct, "lg_d_pen": ld.loc[q, "pen"]})
    ct = pd.DataFrame(rows)
    if len(ct):
        for c_ in ("o_pen", "lg_o_pen", "d_pen", "lg_d_pen"):
            ct[c_ + "_s"] = ct[c_].map(mmss)
        table(ct, [col("q", "Qtr", "strong"),
                   col("o_reach", "Opp in penalty", "num", "{:.0%}", tip="Share of quarters where the opponent reached the penalty"),
                   col("o_pen_s", "Clock left when it hit", "text"), col("lg_o_pen_s", "League", "dim"),
                   col("o_cash", "Bonus FTs drawn", "num", "{:.0%}", tip="Share of quarters with at least one bonus trip"),
                   col("d_reach", "Team in penalty", "num", "{:.0%}"), col("d_pen_s", "Clock left when it hit", "text"),
                   col("lg_d_pen_s", "League", "dim"), col("d_cash", "Bonus FTs given", "num", "{:.0%}")], max_height=None)
        st.caption("Clock left is the average game clock when the penalty began, in quarters where it began at all. More time left = earlier penalty.")

    # every game as a strip
    st.markdown("### Every game, minute by minute")
    st.caption("One skinny line per game across all 48 minutes (plus OT). Left: when the team was shooting in the bonus. Right: when it put the opponent there.")

    def strip(segv: pd.DataFrame, title: str) -> alt.Chart:
        s = segv[segv.team_id == tid].merge(TG[TG.team_id == tid][["game_id", "game_no", "date", "opp_id", "home", "win", "pts", "opp_pts"]], on="game_id")
        s["off"] = np.where(s.period <= 4, (s.period - 1) * 720, 2880 + (s.period - 5) * 300)
        s["x0"] = (s.off + s.start) / 60
        s["x1"] = (s.off + s["end"]) / 60
        s["state_l"] = s.state_v.map(STATE_LABEL)
        s["g"] = s.date.str[5:] + np.where(s.home, " vs ", " @ ") + s.opp_id.map(ABBR) + np.where(s.win, " W", " L")
        s["y0"] = s.game_no - 0.38
        s["y1"] = s.game_no + 0.38
        n = int(s.game_no.max()) if len(s) else 1
        xmax = max(48, float(s.x1.max()) if len(s) else 48)
        return alt.Chart(s, title=title).mark_rect().encode(
            x=alt.X("x0:Q", title="Game minute", scale=alt.Scale(domain=[0, xmax], nice=False), axis=alt.Axis(values=[0, 12, 24, 36, 48, 53, 58])),
            x2="x1:Q",
            y=alt.Y("y0:Q", title="Game number", scale=alt.Scale(domain=[n + 0.6, 0.4], nice=False), axis=alt.Axis(tickMinStep=1, format="d", grid=False)),
            y2="y1:Q",
            color=alt.Color("state_l:N", scale=STATE_SCALE, legend=None),
            tooltip=[alt.Tooltip("g:N", title="Game"), alt.Tooltip("period:Q", title="Period"), alt.Tooltip("state_l:N", title="State"),
                     alt.Tooltip("start:Q", title="From (sec into period)", format=".0f"), alt.Tooltip("end:Q", title="To", format=".0f")],
        ).properties(height=max(360, 9 * n))

    sc1, sc2 = st.columns(2)
    with sc1:
        show(strip(so_a, f"{pick} on offense"))
    with sc2:
        show(strip(sd_a, f"{pick} on defense"))

    # efficiency by state
    st.markdown("### Offense by bonus state")
    ts = D["team_state"]
    ts = ts.assign(poss=M.possessions(ts))
    te = ts[ts.team_id == tid].groupby("state")[["secs", "pts", "poss"]].sum()
    le = ts.groupby("state")[["secs", "pts", "poss"]].sum()
    eff = pd.DataFrame({"state": [STATE_LABEL[s] for s in (0, 1, 2)],
                        "t_ortg": [te.pts.get(s, 0) / max(te.poss.get(s, 0), 1) * 100 for s in (0, 1, 2)],
                        "l_ortg": [le.pts.get(s, 0) / max(le.poss.get(s, 0), 1) * 100 for s in (0, 1, 2)],
                        "t_min": [te.secs.get(s, 0) / 60 for s in (0, 1, 2)]})
    el = eff.melt(id_vars=["state", "t_min"], value_vars=["t_ortg", "l_ortg"], var_name="who", value_name="ortg")
    el["who"] = el.who.map({"t_ortg": pick, "l_ortg": "League"})
    e1, e2 = st.columns([1.3, 1])
    with e1:
        short = {STATE_LABEL[2]: "Green", STATE_LABEL[1]: "Yellow", STATE_LABEL[0]: "Red"}
        el["lab"] = el.state.map(short) + " · " + el.who
        lab_o = [f"{short[st_]} · {w_}" for st_ in STATE_ORDER for w_ in (pick, "League")]
        base_ = alt.Chart(el).encode(y=alt.Y("lab:N", title=None, sort=lab_o, axis=alt.Axis(labelOverlap=False, ticks=False, domain=False)))
        ch = base_.mark_bar(cornerRadiusEnd=3).encode(
            x=alt.X("ortg:Q", title="Points per 100 possessions", scale=alt.Scale(domain=[0, float(el.ortg.max()) * 1.12])),
            color=alt.Color("state:N", scale=STATE_SCALE, legend=None),
            opacity=alt.condition(alt.datum.who == "League", alt.value(0.45), alt.value(1)),
            tooltip=["who", "state", alt.Tooltip("ortg:Q", format=".1f")])
        ch = ch + base_.mark_text(align="left", dx=5, color=INK, fontWeight=700, fontSize=13).encode(x="ortg:Q", text=alt.Text("ortg:Q", format=".1f"))
        show(ch.properties(height=260))
    with e2:
        note("Possessions are estimated (FGA − OREB + TOV + 0.44 × FTA) inside each state. Offense always looks better in the bonus: "
             "free throws come with the clock stopped and every common foul now costs the defense two shots.")

    # players for this team
    st.markdown("### The roster in the bonus")
    rp = name_cols(P[(P.team_id == tid) & (P["min"] >= min(min_minutes, 100))]).copy()
    rp["ob_delta"] = rp.ob_pct - rp.team_ob_pct
    rp["onoff"] = rp.db_pct - rp.off_db_pct
    rp["net_w"] = rp.net_added / PPW
    rp = ranked(rp, "min", n=None)
    table(rp, [
        col("head", "", "img"), col("player", "Player", "strong"), col("gp", "GP", "num"), col("min", "MIN", "num"),
        col("trips", "Trips drawn", "num"), col("ft_pct", "FT%", "num", "{:.1%}"), col("added", "Pts added", "num", "{:+.1f}", signed=True),
        col("ob_pct", "O-bonus %", "num", "{:.1%}"), col("ob_delta", "Δ vs team", "num", "{:+.1%}", signed=True),
        col("fouls_36", "Fouls / 36", "num", "{:.2f}"), col("enters", "Penalty fouls", "num"), col("c_trips", "Trips given", "num"),
        col("onoff", "Opp bonus on/off", "num", "{:+.1%}"), col("net_w", "Bonus wins", "num", "{:+.2f}", signed=True),
    ], max_height=700)

    # endgame + wins
    st.markdown("### Endgame and the bottom line")
    e_for = trips_all[(trips_all.opp_id == tid) & trips_all.intent]
    e_ag = trips_all[(trips_all.team_id == tid) & trips_all.intent]
    w = Wt.loc[tid]
    kpis([
        ("Intentional fouls committed", f"{len(e_ag)}", f"opp shot {pct(e_ag.ftm.sum() / max(e_ag.fta.sum(), 1))}", "r"),
        ("Times hacked", f"{len(e_for)}", f"shot {pct(e_for.ftm.sum() / max(e_for.fta.sum(), 1))}", "y"),
        ("Bonus pts added (O)", f"{w.o_added:+.1f}", f"{int(w.o_trips)} trips, {pct(w.o_ft_pct)} FT", "g"),
        ("Bonus pts given (D)", f"{w.d_added:+.1f}", f"{int(w.d_trips)} trips, opp {pct(w.d_ft_pct)} FT", "r"),
        ("Net bonus wins", f"{w.net_wins:+.2f}", f"{w.net_pts:+.1f} pts at {PPW:.1f} per win", "g" if w.net_wins >= 0 else "r"),
    ])


# ═════════════════════════ TAB 7: WINS ADDED ═════════════════════════
with tabs[6]:
    st.markdown("### Estimated wins added from bonus play")
    fit = INFO["fit"]
    note(f"<b>How it works.</b> A bonus trip is worth what it produced (two free throws plus any putback after a miss) minus what that possession would have been "
         f"worth with no bonus: a side-out inbound, which this season averaged <b>{BASE:.2f}</b> points (measured on every common foul before the penalty). "
         f"Add that up for trips drawn, subtract it for trips given, and convert with <b>{PPW:.1f} points per win</b>, fit on "
         f"{fit['team_seasons']} team-seasons of point differential vs. wins (r = {fit['r']:.3f}). League-wide it sums to zero: one team's bonus is another's foul trouble."
         + (" Late intentional fouls are stripped." if EG.on else " Late intentional fouls are included."))
    w = W.copy()
    w["team"] = w.team_id.map(ABBR)
    w["logo"] = w.team_id.map(TEAMS.logo)
    lg_o = w.o_added.mean()
    lg_d = w.d_added.mean()
    w["o_rel_w"] = (w.o_added - lg_o) / PPW
    w["d_rel_w"] = (lg_d - w.d_added) / PPW
    order = w.sort_values("net_wins", ascending=False).team.tolist()
    long = w.melt(id_vars=["team", "net_wins"], value_vars=["o_rel_w", "d_rel_w"], var_name="k", value_name="wins")
    long["part"] = long.k.map({"o_rel_w": "Drawing trips (offense)", "d_rel_w": "Avoiding trips (defense)"})
    bars = alt.Chart(long).mark_bar(opacity=0.9).encode(
        y=alt.Y("team:N", sort=order, title=None, axis=alt.Axis(ticks=False, domain=False, labelFontSize=12, labelOverlap=False)),
        x=alt.X("wins:Q", title="Wins vs. league average", stack="zero"),
        color=alt.Color("part:N", scale=alt.Scale(domain=["Drawing trips (offense)", "Avoiding trips (defense)"], range=[GREEN, LIGHT]), title=None),
        tooltip=["team", "part", alt.Tooltip("wins:Q", format="+.2f")])
    dots = alt.Chart(w).mark_point(shape="diamond", size=110, filled=True, color=GOLD, stroke=BG, strokeWidth=1).encode(
        y=alt.Y("team:N", sort=order), x="net_wins:Q", tooltip=["team", alt.Tooltip("net_wins:Q", format="+.2f", title="Net bonus wins")])
    zero = alt.Chart(pd.DataFrame({"x": [0]})).mark_rule(color=LIGHTER, opacity=0.6).encode(x="x:Q")
    show((bars + zero + dots).properties(height=640, title="Net bonus wins (◆) = offense + defense"))
    w = ranked(w, "net_wins", n=None)
    w["rec"] = w.w.astype(int).astype(str) + "-" + (w.gp - w.w).astype(int).astype(str)
    table(w, [
        col("rk", "#", "rank"), col("logo", "", "logo"), col("team", "Team", "strong"), col("rec", "W-L", "dim"),
        col("o_trips", "Trips drawn", "num"), col("o_ft_pct", "FT%", "num", "{:.1%}"), col("o_added", "Pts added", "num", "{:+.1f}", signed=True),
        col("d_trips", "Trips given", "num"), col("d_ft_pct", "Opp FT%", "num", "{:.1%}"), col("d_added", "Pts given", "num", "{:+.1f}"),
        col("net_pts", "Net pts", "num", "{:+.1f}", signed=True), col("net_wins", "Net wins", "num", "{:+.2f}", signed=True),
    ], max_height=760)

    st.markdown("### Player bonus wins")
    st.caption("Drawn: value of bonus trips he earned. Given: value of bonus trips his fouls handed out. Net converts to wins at the same rate.")
    pw = name_cols(P[(P.trips > 0) | (P.c_trips > 0)]).copy()
    pw["d_w"] = pw.added / PPW
    pw["g_w"] = -pw.c_added / PPW
    pw["n_w"] = pw.net_added / PPW
    a1, a2 = st.columns(2)
    with a1:
        st.markdown("#### Most added")
        top = ranked(pw, "n_w", n=25)
        table(top, [col("rk", "#", "rank"), col("head", "", "img"), col("player", "Player", "strong"), col("logo", "", "logo"),
                    col("trips", "Drawn", "num"), col("c_trips", "Given", "num"),
                    col("n_w", "Net wins", "bar", "{:+.2f}", vmax=max(top.n_w.max(), 0.01), color=GREEN)], max_height=760)
    with a2:
        st.markdown("#### Most costly")
        bot = ranked(pw, "n_w", asc=True, n=25)
        bot["cost"] = -bot.n_w
        table(bot, [col("rk", "#", "rank"), col("head", "", "img"), col("player", "Player", "strong"), col("logo", "", "logo"),
                    col("trips", "Drawn", "num"), col("c_trips", "Given", "num"),
                    col("cost", "Wins lost", "bar", "{:.2f}", vmax=max(bot.cost.max(), 0.01), color=RED)], max_height=760)

    st.markdown("### The bonus across ten seasons")
    tr = trends(STAMP)
    t1 = alt.Chart(tr).mark_line(point=alt.OverlayMarkDef(size=70, filled=True), color=GREEN, strokeWidth=3).encode(
        x=alt.X("season:N", title=None), y=alt.Y("trips_pg:Q", title="Bonus trips per team-game", scale=alt.Scale(zero=False)),
        tooltip=["season", alt.Tooltip("trips_pg:Q", format=".2f"), alt.Tooltip("fouls_pg:Q", format=".1f", title="Team fouls / g")])
    t2 = alt.Chart(tr).mark_line(point=alt.OverlayMarkDef(size=70, filled=True), color=GOLD, strokeWidth=3).encode(
        x=alt.X("season:N", title=None), y=alt.Y("ft_pct:Q", title="FT% on bonus trips", axis=alt.Axis(format="%"), scale=alt.Scale(zero=False)),
        tooltip=["season", alt.Tooltip("ft_pct:Q", format=".1%")])
    g1, g2 = st.columns(2)
    with g1:
        show(t1.properties(height=280))
    with g2:
        show(t2.properties(height=280))
    st.caption("Regular season only, all bonus trips (no adjustment). The current season is partial.")


# ═════════════════════════ TAB 8: RULEBOOK ═════════════════════════
with tabs[7]:
    st.markdown("### The rules this app follows")
    st.markdown(f"""
<div class="bs-card" style="line-height:1.55; font-size:1.06rem">
<h4>The penalty (NBA Rule 12-B, Section V)</h4>
<ul>
<li>A team is <b>in the penalty</b> once it has committed <b>4 team fouls in a quarter</b> or <b>3 in an overtime period</b>.</li>
<li><b>The 2:00 rule:</b> a team that has not reached that limit before the final two minutes of a period gets one more foul free.
Its second foul inside 2:00 is penalized no matter the count.</li>
<li>Every <b>common foul</b> (a personal foul away from a shot, a take foul, an inbound foul) or <b>loose-ball foul</b> by a team in the penalty sends the
fouled player to the line for <b>two</b>. That's the bonus. The NBA has no one-and-one.</li>
</ul>
<h4>What counts toward the team total</h4>
<ul>
<li><b>Counts:</b> personal, shooting, loose-ball, take and transition-take, away-from-play, inbound, clear-path, flagrant 1 and 2, punching.</li>
<li><b>Does not count:</b> offensive fouls and charges (Section VII), technicals, double personal fouls (Section VI).</li>
<li>Shooting, flagrant, clear-path, away-from-play and transition-take fouls carry their own free throws whether or not a team is in the penalty,
so they add to the count but are never "bonus trips".</li>
</ul>
<h4>The light</h4>
<ul>
<li><span style="color:{RED}; font-weight:800">Red</span>: the opponent is under the limit (3 or fewer fouls; 2 or fewer in OT).</li>
<li><span style="color:{GOLD}; font-weight:800">Yellow</span>: the opponent is in the penalty, but no bonus free throws have come yet this period.</li>
<li><span style="color:{GREEN}; font-weight:800">Green</span>: the team has been to the line on at least one bonus trip this period. It stays green until the period ends.</li>
<li><b>Offense view</b> shows a team's own light. <b>Defense view</b> shows its opponent's, so red there means discipline.</li>
</ul>
<h4>How it's measured</h4>
<ul>
<li>Time is game-clock seconds. The five on the floor are rebuilt from every substitution, with each period's starters inferred from who acts or subs out
before subbing in. If ESPN drops a substitution, a player who records an action while "on the bench" is put back in, replacing whoever has gone longest without one.</li>
<li>The foul count is rebuilt from the feed. If a common foul is followed by two free throws while the count says the team is under the limit (a foul
missing from ESPN), the team is moved into the penalty right there.</li>
<li><b>Side-out baseline:</b> points the fouled team scored on the rest of the possession after a common foul before the penalty. This season: {BASE:.2f}
over {INFO['seasons'][season]['sideout_n']:,} possessions.</li>
<li><b>Points per win</b> is the slope of wins on point differential over every 82-game team-season in the data: {PPW:.1f}.</li>
<li><b>Intentional:</b> a bonus trip in Q4 or OT, inside the final {mmss(EG.seconds)}, with the fouling team trailing by 1–{EG.max_deficit}
{'or leading by 3 inside ' + str(int(UP3_SECONDS)) + ' seconds' if EG.up3 else ''}. Adjustable in the sidebar.</li>
</ul>
</div>""", unsafe_allow_html=True)
    st.markdown("### Data quality")
    q = pd.DataFrame([{"season": s, **{k: v[k] for k in ("games", "bonus_trips", "forced_pen", "missing_ft", "sideout_n")},
                       "skipped": len(v["skipped"]), "base": v["sideout_pts"] / max(v["sideout_n"], 1)} for s, v in INFO["seasons"].items()])
    q["forced_rate"] = q.forced_pen / q.bonus_trips.clip(lower=1)
    table(q.sort_values("season", ascending=False), [
        col("season", "Season", "strong"), col("games", "Games", "num"), col("skipped", "Skipped", "num", tip="Feeds whose points don't add up to the final score"),
        col("bonus_trips", "Bonus trips", "num"), col("forced_pen", "Count corrected", "num", tip="Times two bonus FTs arrived before the rebuilt count said the penalty had started"),
        col("forced_rate", "Rate", "num", "{:.1%}"), col("missing_ft", "Penalty foul, no FTs", "num", tip="Common fouls in the penalty with no free throws in the feed"),
        col("sideout_n", "Side-out samples", "num"), col("base", "Side-out pts", "num", "{:.3f}"),
    ], max_height=None)
    st.caption("2017-18 has the most corrections: that season's feed is missing more foul rows than any other. "
               "Source: ESPN play-by-play, shared with NBA Kill Feed. Rules: official.nba.com, Rule No. 12: Fouls and Penalties.")

st.markdown(f'<div class="bs-foot">Built by <b>McCadeP8</b> · Bonus Stats · ESPN play-by-play · rebuilt {INFO["built"][:10]}</div>', unsafe_allow_html=True)
