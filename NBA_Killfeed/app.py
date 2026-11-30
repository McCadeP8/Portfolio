"""NBA Killfeed by McCadeP8: video-game achievements mined from NBA play-by-play, possession by possession."""
from __future__ import annotations

import html
import json
from pathlib import Path

import altair as alt
import numpy as np
import pandas as pd
import pyarrow.parquet as pq
import streamlit as st

from killfeed.achievements import BY_KEY, CATALOG, TIER_EMOJI, TIER_NAMES, TIER_XP

DATA = Path(__file__).parent / "data" / "processed"
ALL = "All seasons"
TIER_COLOR = {1: "#E08A4A", 2: "#D5DBEA", 3: "#FFD23F", 4: "#7DF9FF"}
BG, PANEL, EDGE = "#07060F", "#110F22", "#2C2757"
INK, MUTED = "#F4F2FF", "#9D98C9"
PINK, CYAN, VOLT, GREEN = "#FF2E88", "#22E4FF", "#FFE94A", "#3DFFA2"
HOME_C, AWAY_C = CYAN, PINK
SCOPE = {a["key"]: a["scope"] for a in CATALOG}

st.set_page_config(page_title="NBA Killfeed | McCadeP8", page_icon="🎮", layout="wide")

CSS = f"""
<style>
@import url('https://fonts.googleapis.com/css2?family=Bungee&family=Rajdhani:wght@500;600;700&family=JetBrains+Mono:wght@500;700&display=swap');
html, body, .stMarkdown, p, label, input, button, [data-testid="stWidgetLabel"] {{font-family:'Rajdhani','Poppins','Segoe UI',sans-serif;}}
.stApp {{background:
  radial-gradient(900px 500px at 12% -5%, rgba(255,46,136,.16), transparent 60%),
  radial-gradient(900px 520px at 95% 0%, rgba(34,228,255,.14), transparent 60%),
  linear-gradient(180deg,{BG} 0%,#0B0920 100%); color:{INK};}}
[data-testid="stHeader"] {{background:transparent;}}
[data-testid="stSidebar"] {{background:linear-gradient(180deg,#0D0B1E,#090716); border-right:1px solid {EDGE};}}
.block-container {{padding-top:3.2rem; max-width:1520px;}}
h2, h3 {{font-family:'Bungee',sans-serif !important; letter-spacing:.5px; font-weight:400 !important; color:{INK} !important;}}
h3 {{font-size:1.25rem !important; margin-top:.6rem;}}
h3::before {{content:''; display:inline-block; width:10px; height:22px; margin-right:10px; vertical-align:-3px;
  background:linear-gradient(180deg,{PINK},{CYAN}); border-radius:3px; box-shadow:0 0 12px {PINK};}}

/* hero */
@keyframes kf-pan {{0%{{background-position:0% 50%}} 50%{{background-position:100% 50%}} 100%{{background-position:0% 50%}}}}
@keyframes kf-glow {{0%,100%{{text-shadow:0 0 12px rgba(255,46,136,.9),0 0 34px rgba(255,46,136,.55)}} 50%{{text-shadow:0 0 18px rgba(34,228,255,.95),0 0 44px rgba(34,228,255,.6)}}}}
@keyframes kf-shine {{0%{{background-position:-200% 0}} 100%{{background-position:200% 0}}}}
.kf-hero {{position:relative; overflow:hidden; border-radius:20px; padding:26px 30px 22px; margin-bottom:16px;
  background:linear-gradient(115deg,#1A0B33,#2A0A3E,#06243B,#1A0B33); background-size:300% 300%; animation:kf-pan 16s ease infinite;
  border:1px solid rgba(255,46,136,.55); box-shadow:0 0 0 1px rgba(34,228,255,.18) inset, 0 12px 48px rgba(255,46,136,.20);}}
.kf-hero::after {{content:''; position:absolute; inset:0; pointer-events:none;
  background:repeating-linear-gradient(0deg,rgba(255,255,255,.035) 0 1px,transparent 1px 4px);}}
.kf-hero h1 {{font-family:'Bungee',sans-serif; font-weight:400; font-size:clamp(2.2rem,5vw,4rem); line-height:1; margin:0; padding:0; color:#fff; letter-spacing:2px;}}
.kf-hero h1 span {{color:{VOLT}; animation:kf-glow 4s ease-in-out infinite;}}
.kf-hero p {{color:#D9D4FF; margin:10px 0 0; font-size:1.12rem; font-weight:600; max-width:900px;}}
.kf-by {{display:inline-block; font-family:'Bungee',sans-serif; font-size:.78rem; letter-spacing:2px; color:#0A0612;
  background:linear-gradient(90deg,{VOLT},{GREEN}); padding:3px 12px; border-radius:999px; margin-bottom:10px; box-shadow:0 0 18px rgba(255,233,74,.55);}}
.kf-chips {{display:flex; gap:10px; flex-wrap:wrap; margin-top:14px;}}
.kf-chip {{font-family:'JetBrains Mono',monospace; font-size:.8rem; color:{INK}; padding:4px 12px; border-radius:8px;
  background:rgba(0,0,0,.4); border:1px solid rgba(34,228,255,.45);}}
.kf-chip b {{color:{CYAN};}}

/* streamlit pieces */
[data-testid="stMetric"] {{background:linear-gradient(160deg,#16132E,#0D0B1E); border:1px solid {EDGE}; border-radius:14px; padding:12px 16px;
  box-shadow:0 0 0 1px rgba(255,46,136,.10) inset; transition:transform .15s, box-shadow .15s;}}
[data-testid="stMetric"]:hover {{transform:translateY(-2px); box-shadow:0 8px 26px rgba(34,228,255,.18);}}
[data-testid="stMetricValue"] {{font-family:'Bungee',sans-serif; color:{VOLT}; font-size:1.7rem;}}
[data-testid="stMetricLabel"] p {{color:{MUTED}; text-transform:uppercase; letter-spacing:1.2px; font-weight:700; font-size:.78rem;}}
.stTabs [data-baseweb="tab-list"] {{gap:8px; border-bottom:none; flex-wrap:wrap;}}
.stTabs [data-baseweb="tab"] {{background:#131129; border:1px solid {EDGE}; border-radius:12px; padding:6px 16px; height:auto;}}
.stTabs [data-baseweb="tab"] p {{font-family:'Bungee',sans-serif; font-size:.82rem; letter-spacing:.6px; color:{MUTED};}}
.stTabs [aria-selected="true"] {{background:linear-gradient(120deg,{PINK},#8A2BE2); border-color:transparent; box-shadow:0 0 22px rgba(255,46,136,.55);}}
.stTabs [aria-selected="true"] p {{color:#fff;}}
.stTabs [data-baseweb="tab-highlight"], .stTabs [data-baseweb="tab-border"] {{display:none;}}

/* cards */
.kf-grid {{display:grid; grid-template-columns:repeat(auto-fill,minmax(255px,1fr)); gap:12px; margin:8px 0 18px;}}
.kf-card {{background:linear-gradient(160deg,#17142F,#0E0C20); border:1px solid {EDGE}; border-radius:16px; padding:14px 16px; position:relative; color:{INK};
  transition:transform .15s, box-shadow .15s, border-color .15s;}}
.kf-card:hover {{transform:translateY(-3px); border-color:{CYAN}; box-shadow:0 10px 30px rgba(34,228,255,.20); z-index:50;}}
.kf-card.locked {{opacity:.38; filter:grayscale(.7);}}
.kf-card .top {{display:flex; align-items:center; gap:10px;}}
.kf-card .emo {{font-size:2.1rem; line-height:1; filter:drop-shadow(0 0 8px rgba(255,255,255,.25));}}
.kf-card .nm {{font-family:'Bungee',sans-serif; font-size:.98rem; color:{INK}; letter-spacing:.4px;}}
.kf-card .tag {{color:{MUTED}; font-size:.86rem; line-height:1.2; font-weight:600;}}
.kf-card .big {{font-family:'Bungee',sans-serif; font-size:1.55rem; color:{VOLT}; margin-left:auto;}}
.kf-card .rule {{color:#CFCAF5; font-size:.95rem; margin-top:10px; line-height:1.35; font-weight:500;}}
.kf-pills {{display:flex; gap:6px; margin-top:10px; flex-wrap:wrap;}}
.kf-pill {{border-radius:999px; padding:2px 10px; font-size:.86rem; font-weight:700; background:#0A0817; border:1.5px solid {EDGE}; color:{INK}; white-space:nowrap; cursor:help;}}
.kf-pill.t1 {{border-color:{TIER_COLOR[1]};}} .kf-pill.t2 {{border-color:{TIER_COLOR[2]};}}
.kf-pill.t3 {{border-color:{TIER_COLOR[3]}; box-shadow:0 0 8px rgba(255,210,63,.35);}}
.kf-pill.t4 {{border-color:{TIER_COLOR[4]}; box-shadow:0 0 12px rgba(125,249,255,.6);}}
.kf-pill.zero {{opacity:.3; box-shadow:none;}}
.kf-tip {{position:relative; display:inline-block;}}
.kf-tip .kf-tt {{visibility:hidden; opacity:0; transition:opacity .12s; position:absolute; z-index:9999; bottom:calc(100% + 8px); left:50%;
  transform:translateX(-50%); width:280px; background:#04030A; color:{INK}; border:1px solid {CYAN}; border-radius:12px; padding:10px 12px;
  font-family:'Rajdhani',sans-serif; font-size:.9rem; font-weight:500; line-height:1.35; white-space:normal; text-align:left; letter-spacing:0;
  box-shadow:0 10px 30px rgba(0,0,0,.75), 0 0 18px rgba(34,228,255,.25);}}
.kf-tip.left .kf-tt {{left:0; transform:none;}}
.kf-tip:hover .kf-tt {{visibility:visible; opacity:1;}}
.kf-tt b {{color:{VOLT};}}

/* killfeed */
.kf-feed {{background:rgba(6,5,14,.85); border:1px solid {EDGE}; border-radius:16px; padding:6px; max-height:660px; overflow-y:auto;}}
.kf-row {{display:flex; align-items:center; gap:10px; padding:7px 12px; margin:3px 0; border-radius:10px; color:{INK}; font-size:1rem;
  background:#100E22; border-left:4px solid {TIER_COLOR[1]}; transition:transform .12s, background .12s;}}
.kf-row:hover {{transform:translateX(3px); background:#18153A;}}
.kf-row.t2 {{border-left-color:{TIER_COLOR[2]};}}
.kf-row.t3 {{border-left-color:{TIER_COLOR[3]}; background:linear-gradient(90deg,rgba(255,210,63,.13),#100E22 55%);}}
.kf-row.t4 {{border-left-color:{TIER_COLOR[4]}; background:linear-gradient(90deg,rgba(125,249,255,.22),rgba(255,46,136,.10) 45%,#100E22 80%);
  box-shadow:0 0 14px rgba(125,249,255,.18);}}
.kf-row .when {{color:{MUTED}; font-family:'JetBrains Mono',monospace; font-size:.74rem; min-width:104px; flex-shrink:0; line-height:1.25; cursor:help; display:inline-block;}}
.kf-row .when b {{color:{INK}; font-weight:700;}}
.kf-row .tm {{font-family:'Bungee',sans-serif; font-size:.8rem; width:46px; flex-shrink:0; color:{CYAN};}}
.kf-row .who {{font-weight:700; color:{VOLT};}}
.kf-row .what {{color:#CFCAF5; font-weight:500;}}
.kf-row .tier {{margin-left:auto; flex-shrink:0; font-family:'Bungee',sans-serif; font-size:.7rem; letter-spacing:.5px;}}
.kf-row.t4 .tier {{background:linear-gradient(90deg,{TIER_COLOR[4]},#fff,{TIER_COLOR[4]}); background-size:200% 100%; -webkit-background-clip:text;
  background-clip:text; color:transparent !important; animation:kf-shine 2.5s linear infinite;}}

/* headers */
.kf-score {{display:flex; align-items:center; justify-content:center; gap:30px; border-radius:18px; padding:18px; margin-bottom:12px; color:{INK};
  background:linear-gradient(120deg,rgba(255,46,136,.16),#110F22 35%,#110F22 65%,rgba(34,228,255,.16)); border:1px solid {EDGE};}}
.kf-score img {{height:80px; filter:drop-shadow(0 0 14px rgba(255,255,255,.18));}}
.kf-score .pts {{font-family:'Bungee',sans-serif; font-size:3.2rem; color:{VOLT}; text-shadow:0 0 22px rgba(255,233,74,.4);}}
.kf-score .lose {{color:{MUTED}; text-shadow:none;}}
.kf-score .mid {{text-align:center; color:{MUTED}; font-size:.92rem; font-weight:700; letter-spacing:.6px;}}
.kf-score .tn {{font-family:'Bungee',sans-serif; font-size:.95rem;}}
.kf-id {{display:flex; align-items:center; gap:20px; border-radius:18px; padding:16px 22px; color:{INK}; flex-wrap:wrap;
  background:linear-gradient(120deg,rgba(255,46,136,.18),#110F22 45%,rgba(34,228,255,.10)); border:1px solid {EDGE};}}
.kf-id img {{height:104px; border-radius:14px; background:#0A0817; border:2px solid {PINK}; box-shadow:0 0 22px rgba(255,46,136,.45);}}
.kf-id .n {{font-family:'Bungee',sans-serif; font-size:1.8rem; line-height:1.05;}}
.kf-id .s {{color:{MUTED}; font-weight:700; font-size:1rem; margin-top:2px;}}
.kf-lvl {{margin-top:8px; width:340px; max-width:100%;}}
.kf-lvl .bar {{height:9px; border-radius:999px; background:#0A0817; border:1px solid {EDGE}; overflow:hidden;}}
.kf-lvl .bar i {{display:block; height:100%; background:linear-gradient(90deg,{PINK},{VOLT}); box-shadow:0 0 12px {PINK};}}
.kf-lvl .lab {{font-family:'JetBrains Mono',monospace; font-size:.72rem; color:{MUTED}; margin-top:3px;}}
.kf-id .stats {{margin-left:auto; display:flex; gap:24px; text-align:center; flex-wrap:wrap;}}
.kf-id .stats div b {{display:block; font-family:'Bungee',sans-serif; font-size:1.5rem; color:{VOLT};}}
.kf-id .stats div span {{color:{MUTED}; font-size:.78rem; text-transform:uppercase; letter-spacing:.8px; font-weight:700;}}
.kf-def {{background:linear-gradient(90deg,rgba(34,228,255,.10),#110F22 40%); border-left:4px solid {CYAN}; border-radius:10px; padding:12px 16px;
  color:{INK}; margin-bottom:10px; font-size:1.02rem; font-weight:500;}}
.kf-def b {{color:{VOLT};}}

/* tables */
.kf-tw {{border:1px solid {EDGE}; border-radius:16px; overflow:auto; background:rgba(6,5,14,.85); margin:4px 0 16px;
  box-shadow:0 0 0 1px rgba(255,46,136,.08) inset;}}
.kf-tw table.kf-t {{width:100%; border-collapse:separate; border-spacing:0; font-size:1rem; color:{INK}; margin:0; display:table;}}
.kf-tw table.kf-t th {{position:sticky; top:0; z-index:3; background:#1A1638 !important; font-family:'Bungee',sans-serif; font-weight:400;
  font-size:.68rem; letter-spacing:.9px; color:{CYAN}; text-align:left; padding:10px 12px; white-space:nowrap;
  border:none !important; border-bottom:2px solid {PINK} !important;}}
.kf-tw table.kf-t th[title] {{cursor:help;}}
.kf-tw table.kf-t td {{padding:6px 12px; border:none !important; border-bottom:1px solid #1B1838 !important; vertical-align:middle;
  white-space:nowrap; font-weight:600; color:{INK};}}
.kf-tw table.kf-t tbody tr:nth-child(even) td {{background:rgba(255,255,255,.025);}}
.kf-tw table.kf-t tbody tr:hover td {{background:#1D1946;}}
.kf-tw table.kf-t tbody tr:last-child td {{border-bottom:none !important;}}
.kf-tw table.kf-t .r {{text-align:right;}} .kf-tw table.kf-t .c {{text-align:center;}}
.kf-tw table.kf-t td.num {{font-family:'JetBrains Mono',monospace; font-weight:700; font-size:.9rem;}}
.kf-tw table.kf-t td.dim {{font-family:'JetBrains Mono',monospace; font-size:.82rem; color:{MUTED};}}
.kf-tw table.kf-t td.strong {{font-weight:700; color:#fff; font-size:1.04rem;}}
.kf-tw table.kf-t td.wrap {{white-space:normal; color:#CFCAF5; font-weight:500; line-height:1.25; min-width:120px;}}
.kf-tw table.kf-t td.hl {{font-family:'Bungee',sans-serif; color:{VOLT}; font-size:1rem;}}
.kf-tw img.av {{height:36px; width:36px; border-radius:50%; object-fit:cover; background:#0A0817; border:1.5px solid {EDGE}; display:block; margin:0 auto;}}
.kf-tw img.lg {{height:32px; display:block; margin:0 auto;}}
.kf-tw.tight table.kf-t th {{padding:9px 7px; font-size:.62rem;}}
.kf-tw.tight table.kf-t td {{padding:5px 7px;}}
.kf-tw.tight .kf-bar {{min-width:70px;}}
.kf-tw.tight .kf-badges {{max-width:124px;}}
.kf-tw.tight img.av {{height:30px; width:30px;}}
.kf-empty {{padding:16px; color:{MUTED}; font-weight:600;}}
.kf-bar {{position:relative; min-width:130px; height:22px; border-radius:6px; background:#0A0817; overflow:hidden; border:1px solid {EDGE};}}
.kf-bar i {{position:absolute; left:0; top:0; bottom:0; background:linear-gradient(90deg,{PINK},#8A2BE2 55%,{CYAN}); opacity:.9;}}
.kf-bar span {{position:relative; z-index:1; display:block; text-align:right; padding-right:8px; font-family:'JetBrains Mono',monospace;
  font-weight:700; font-size:.82rem; line-height:21px; color:#fff; text-shadow:0 0 4px #000,0 0 2px #000;}}
.kf-rk {{display:inline-block; min-width:28px; padding:1px 6px; border-radius:8px; font-family:'Bungee',sans-serif; font-size:.78rem; text-align:center;
  background:#0A0817; border:1.5px solid {EDGE}; color:{MUTED};}}
.kf-rk.r1 {{border-color:{TIER_COLOR[3]}; color:{TIER_COLOR[3]}; box-shadow:0 0 10px rgba(255,210,63,.45);}}
.kf-rk.r2 {{border-color:{TIER_COLOR[2]}; color:{TIER_COLOR[2]};}}
.kf-rk.r3 {{border-color:{TIER_COLOR[1]}; color:{TIER_COLOR[1]};}}
.kf-wl {{font-family:'Bungee',sans-serif; font-size:.8rem;}} .kf-wl.W {{color:{GREEN};}} .kf-wl.L {{color:{PINK};}}
.kf-b {{display:inline-flex; width:27px; height:27px; align-items:center; justify-content:center; border-radius:8px; margin:1px 2px 1px 0;
  background:#0A0817; border:2px solid {TIER_COLOR[1]}; font-size:.92rem; line-height:1; cursor:help; vertical-align:middle; transition:transform .1s;}}
.kf-b:hover {{transform:scale(1.25);}}
.kf-b.t2 {{border-color:{TIER_COLOR[2]};}}
.kf-b.t3 {{border-color:{TIER_COLOR[3]}; box-shadow:0 0 8px rgba(255,210,63,.45);}}
.kf-b.t4 {{border-color:{TIER_COLOR[4]}; box-shadow:0 0 12px rgba(125,249,255,.75); background:#0B2030;}}
.kf-badges {{display:flex; flex-wrap:wrap; max-width:420px;}}
.kf-ach {{font-family:'Bungee',sans-serif; font-size:.8rem; letter-spacing:.3px; color:{INK};}}
/* box score star cards */
.kf-star {{display:flex; gap:12px; align-items:center;}}
.kf-star img {{height:62px; width:62px; border-radius:50%; object-fit:cover; background:#0A0817; border:2px solid {PINK}; box-shadow:0 0 14px rgba(255,46,136,.4); flex-shrink:0;}}
.kf-star .xp {{margin-left:auto; text-align:right; font-family:'Bungee',sans-serif; color:{VOLT}; font-size:1.5rem; line-height:1;}}
.kf-star .xp small {{display:block; font-family:'JetBrains Mono',monospace; font-size:.66rem; color:{MUTED}; letter-spacing:1px;}}
.kf-star .ln {{font-family:'JetBrains Mono',monospace; font-size:.76rem; color:{MUTED};}}
/* win-rate cards */
.kf-wr {{border-radius:16px; padding:14px 16px; background:linear-gradient(160deg,#17142F,#0E0C20); border:2px solid {EDGE}; color:{INK}; text-align:center;}}
.kf-wr .t {{font-family:'Bungee',sans-serif; font-size:.9rem; letter-spacing:.6px;}}
.kf-wr .p {{font-family:'Bungee',sans-serif; font-size:2rem; line-height:1.1; margin:6px 0 2px; white-space:nowrap;}}
.kf-wr .l {{color:#CFCAF5; font-size:.92rem; font-weight:600; line-height:1.2; min-height:2.3em;}}
.kf-wr .n {{font-family:'JetBrains Mono',monospace; font-size:.74rem; color:{MUTED}; margin-top:6px;}}
/* pyramid */
.kf-ladder {{display:flex; align-items:flex-end; gap:6px; margin:6px 0 22px; overflow-x:auto; padding-bottom:4px;}}
.kf-step {{flex:1 1 0; min-width:84px; text-align:center; color:{INK};}}
.kf-step .e {{font-size:1.5rem; line-height:1.1;}}
.kf-step .nm {{font-family:'Bungee',sans-serif; font-size:.62rem; letter-spacing:.3px; white-space:nowrap;}}
.kf-step .x {{font-family:'JetBrains Mono',monospace; font-size:.68rem; color:{VOLT}; font-weight:700;}}
.kf-step .c {{font-family:'JetBrains Mono',monospace; font-size:.66rem; color:{MUTED};}}
.kf-step i {{display:block; margin-top:5px; border-radius:6px 6px 0 0; background:linear-gradient(180deg,{PINK},#8A2BE2 60%,rgba(34,228,255,.55)); box-shadow:0 0 12px rgba(255,46,136,.35);}}
.kf-pyr {{display:flex; flex-direction:column; align-items:center; gap:10px; margin-top:6px;}}
.kf-prow {{display:flex; gap:10px; justify-content:center; flex-wrap:wrap; max-width:100%;}}
.kf-pc {{width:148px; padding:10px 8px; border-radius:14px; text-align:center; color:{INK}; background:linear-gradient(160deg,#17142F,#0E0C20);
  border:1px solid {EDGE}; transition:transform .15s, box-shadow .15s, border-color .15s;}}
.kf-pc:hover {{transform:translateY(-3px); border-color:{CYAN}; box-shadow:0 10px 26px rgba(34,228,255,.2);}}
.kf-pc img {{height:72px; width:72px; border-radius:50%; object-fit:cover; background:#0A0817; border:2px solid {PINK};}}
.kf-pc .rk {{font-family:'JetBrains Mono',monospace; font-size:.68rem; color:{MUTED};}}
.kf-pc .nm {{font-family:'Bungee',sans-serif; font-size:.74rem; line-height:1.15; margin-top:4px;}}
.kf-pc .xp {{font-family:'Bungee',sans-serif; color:{VOLT}; font-size:.95rem;}}
.kf-pc .lv {{font-size:.8rem; color:#CFCAF5; font-weight:700;}}
.kf-pc.top {{width:230px; padding:16px 10px; border:2px solid {VOLT}; box-shadow:0 0 34px rgba(255,233,74,.35);}}
.kf-pc.top img {{height:132px; width:132px; border-color:{VOLT}; box-shadow:0 0 22px rgba(255,233,74,.55);}}
.kf-pc.top .nm {{font-size:1.05rem;}} .kf-pc.top .xp {{font-size:1.5rem;}}
.kf-pn {{padding:4px 10px; border-radius:999px; background:#131129; border:1px solid {EDGE}; color:{INK}; font-weight:700; font-size:.88rem; white-space:nowrap; cursor:help;}}
.kf-pn small {{font-family:'JetBrains Mono',monospace; color:{MUTED}; font-size:.7rem; margin-right:5px;}}
.kf-pn b {{font-family:'JetBrains Mono',monospace; color:{VOLT}; font-size:.74rem; margin-left:6px;}}
.kf-band {{border-radius:14px; padding:10px 16px; background:linear-gradient(160deg,#141129,#0C0A1C); border:1px solid {EDGE}; color:{INK}; text-align:center; box-sizing:border-box;}}
.kf-band .h {{font-family:'Bungee',sans-serif; font-size:.82rem; letter-spacing:.5px;}}
.kf-band .h span {{font-family:'JetBrains Mono',monospace; font-size:.72rem; color:{MUTED}; margin-left:8px;}}
.kf-band .names {{color:#CFCAF5; font-size:.92rem; font-weight:600; line-height:1.45; margin-top:4px;}}
.kf-band .cnt {{font-family:'Bungee',sans-serif; font-size:1.5rem; color:{CYAN}; margin-top:2px;}}
.kf-foot {{text-align:center; color:{MUTED}; font-family:'JetBrains Mono',monospace; font-size:.76rem; margin:30px 0 6px;}}
.kf-foot b {{color:{PINK};}}
</style>
"""
st.markdown(CSS, unsafe_allow_html=True)

STAMP = (DATA / "build_info.json").stat().st_mtime
INFO = json.loads((DATA / "build_info.json").read_text())


# ───────────────────────── data ─────────────────────────
@st.cache_data(show_spinner="Loading the killfeed…")
def load_core(stamp: float) -> dict[str, pd.DataFrame]:
    d = {n: pd.read_parquet(DATA / f"{n}.parquet") for n in ("games", "players", "teams", "alltime_counts", "records")}
    d["alltime_counts"]["scope"] = d["alltime_counts"]["ach"].map(SCOPE)
    return d


@st.cache_data(show_spinner="Loading season…", max_entries=12)
def load_season(stamp: float, season: str) -> dict[str, pd.DataFrame]:
    base = DATA / f"season={season}"
    ev = pd.read_parquet(base / "events.parquet")
    ev["scope"] = ev["ach"].map(SCOPE)
    for c in ("ach", "team_id", "player_id", "detail", "scope"):
        ev[c] = ev[c].astype("string[pyarrow]")
    return {"events": ev, "team_games": pd.read_parquet(base / "team_games.parquet"),
            "player_games": pd.read_parquet(base / "player_games.parquet")}


@st.cache_data(show_spinner=False, max_entries=64)
def game_flow(stamp: float, season: str, gid: int) -> pd.DataFrame:
    return pq.read_table(DATA / f"season={season}" / "possessions.parquet", filters=[("game_id", "=", gid)]).to_pandas()


C = load_core(STAMP)
GAMES = C["games"]
GI = GAMES.set_index("game_id")
TEAMS = C["teams"].set_index("team_id")
PLAYERS = C["players"].set_index("player_id")
ABBR = TEAMS["abbr"].to_dict()
PNAME = PLAYERS["player"].to_dict()


def period_label(p: float) -> str:
    p = int(p)
    return f"Q{p}" if p <= 4 else ("OT" if p == 5 else f"{p - 4}OT")


def clock_str(c: float) -> str:
    return f"{int(c // 60)}:{int(c % 60):02d}"


def start_str(r) -> str:
    return "" if pd.isna(r["period"]) else f"{period_label(r['period'])} {clock_str(r['clock'])}"


def end_str(r) -> str:
    return "" if pd.isna(r["end_period"]) else f"{period_label(r['end_period'])} {clock_str(r['end_clock'])}"


def span_str(r) -> str:
    """'Q2 8:14 → 6:02' (or just the moment when it starts and ends together)."""
    if pd.isna(r["period"]):
        return "full game"
    s, e = start_str(r), end_str(r)
    if not e or s == e:
        return s
    return f"{s} → {clock_str(r['end_clock'])}" if r["period"] == r["end_period"] else f"{s} → {e}"


def enrich(ev: pd.DataFrame) -> pd.DataFrame:
    """Attach names, dates and opponents. Only ever called on a filtered slice."""
    ev = ev.copy()
    for c in ("ach", "team_id", "player_id", "detail", "scope"):
        if c in ev:
            ev[c] = ev[c].astype(object)
    g = GI.reindex(ev["game_id"].to_numpy())
    tid = ev["team_id"].to_numpy()
    home, away = g["home_id"].to_numpy(), g["away_id"].to_numpy()
    is_home = tid == home
    ev["game_date"] = g["game_date"].to_numpy()
    ev["season"] = g["season"].to_numpy()
    ev["team"] = [ABBR.get(t, "") for t in tid]
    ev["opp"] = [("vs " if h else "@ ") + ABBR.get(o, "") for h, o in zip(is_home, np.where(is_home, away, home))]
    ev["player"] = [None if pd.isna(p) else PNAME.get(p, "Unknown") for p in ev["player_id"]]
    ev["name"] = [BY_KEY[k]["name"] for k in ev["ach"]]
    ev["emoji"] = [BY_KEY[k]["emoji"] for k in ev["ach"]]
    return ev


def tier_ladder(a: dict) -> list[tuple[int, str]]:
    if a["tiers"] is None:
        return [(t, a["tier_labels"][t]) for t in sorted(a["tier_labels"])]
    return [(t, f"{cut}+ {a['unit']}") for t, cut in zip((1, 2, 3, 4), a["tiers"])]


def tip(inner: str, tooltip: str, cls: str = "") -> str:
    return f'<span class="kf-tip {cls}">{inner}<span class="kf-tt">{tooltip}</span></span>'


def ach_tooltip(a: dict) -> str:
    ladder = "<br>".join(f"{TIER_EMOJI[t]} <b>{TIER_NAMES[t]}</b>: {html.escape(lbl)}" for t, lbl in tier_ladder(a))
    return f"<b>{a['emoji']} {a['name']}</b><br>{html.escape(a['rule'])}<br><br>{ladder}"


def last_times(ev: pd.DataFrame) -> dict:
    """Most recent medal per (achievement, tier) and per achievement, as a tooltip line. ev must be enriched."""
    m = ev[ev["tier"] > 0].sort_values(["game_date", "game_id", "elapsed"])
    out = {}
    for r in m.to_dict("records"):
        when = "" if pd.isna(r["period"]) else f" · {span_str(r)}"
        line = f"<b>{r['game_date']}</b> {r['opp']}{when}<br>{html.escape(r['detail'])}"
        out[(r["ach"], int(r["tier"]))] = line
        out[r["ach"]] = f"{line} ({TIER_EMOJI[int(r['tier'])]} {TIER_NAMES[int(r['tier'])]})"
    return out


def trophy_grid(counts: pd.DataFrame, scope: str, best: pd.Series | None = None, last: dict | None = None) -> str:
    cards = []
    last = last or {}
    for a in CATALOG:
        if a["scope"] != scope:
            continue
        row = counts.loc[a["key"]] if a["key"] in counts.index else {}
        total = int(sum(row.get(t, 0) for t in (1, 2, 3, 4)))
        pills = ""
        for t, lbl in tier_ladder(a):
            n = int(row.get(t, 0))
            pills += tip(f'<span class="kf-pill t{t} {"zero" if n == 0 else ""}">{TIER_EMOJI[t]} {n}</span>',
                         f"<b>{TIER_NAMES[t]}</b>: {html.escape(lbl)}<br>Earned {n} time{'s' if n != 1 else ''} · {TIER_XP[t]} XP each"
                         + (f"<br><br><b>Last time</b><br>{last[(a['key'], t)]}" if (a["key"], t) in last else ("<br><br>Not yet" if last is not None and n == 0 else "")))
        extra = ""
        if best is not None and a["key"] in best.index and a["tiers"] is not None:
            extra = f'<div class="tag" style="margin-top:8px">Best: {best[a["key"]]:g} {a["unit"]}</div>'
        cards.append(
            f'<div class="kf-card {"locked" if total == 0 else ""}"><div class="top">'
            f'{tip(f"""<span class="emo" style="cursor:help">{a["emoji"]}</span>""", ach_tooltip(a) + (f"<br><br><b>Last time</b><br>{last[a['key']]}" if a["key"] in last else ""), "left")}'
            f'<div><div class="nm">{a["name"]}</div><div class="tag">{a["tagline"]}</div></div>'
            f'<div class="big">{total}</div></div><div class="kf-pills">{pills}</div>{extra}</div>'
        )
    return f'<div class="kf-grid">{"".join(cards)}</div>'


def feed_html(ev: pd.DataFrame, show_game: bool = False, limit: int = 250) -> str:
    """ev must be enriched. Every row shows when it started and ended; hover the time for the full stamp."""
    rows = []
    for r in ev.head(limit).to_dict("records"):
        a = BY_KEY[r["ach"]]
        who = f'<span class="who">{html.escape(r["player"])}</span> ' if isinstance(r.get("player"), str) else ""
        span = span_str(r)
        if pd.isna(r["period"]):
            stamp = "Counted over the whole game"
        else:
            stamp = f"<b>Started</b> {start_str(r)}<br><b>Ended</b> {end_str(r) or start_str(r)}"
        stamp = f"<b>{r['game_date']}</b> · {r['team']} {r['opp']}<br>{stamp}"
        when = (f'<b>{r["game_date"][2:]} {r["opp"]}</b><br>{span}' if show_game else f"<b>{span}</b>")
        t = int(r["tier"])
        rows.append(
            f'<div class="kf-row t{t}">{tip(f"""<span class="when">{when}</span>""", stamp, "left")}<span class="tm">{r["team"]}</span>'
            f'{tip(f"""<span style="font-size:1.3rem;cursor:help">{a["emoji"]}</span>""", ach_tooltip(a), "left")}'
            f'<span>{who}<b>{a["name"]}</b> <span class="what">· {html.escape(r["detail"])}</span></span>'
            f'<span class="tier" style="color:{TIER_COLOR[t]}">{TIER_EMOJI[t]} {TIER_NAMES[t]}</span></div>'
        )
    if not rows:
        return '<div class="kf-feed"><div class="kf-row"><span class="what">Nothing here yet.</span></div></div>'
    return f'<div class="kf-feed">{"".join(rows)}</div>'


def col(key: str, label: str | None = None, kind: str = "text", fmt: str | None = None, tip: str | None = None, vmax: float | None = None) -> dict:
    """One column of kf_table. kind: text, strong, wrap, dim, hl, num, bar, img, logo, rank, wl, html."""
    return dict(key=key, label=key if label is None else label, kind=kind, fmt=fmt, tip=tip, vmax=vmax)


_ALIGN = {"num": "r", "img": "c", "logo": "c", "wl": "c", "rank": "c", "hl": "r"}


def kf_table(df: pd.DataFrame, cols: list[dict], max_height: int | None = None, empty: str = "Nothing here yet.", tight: bool = False) -> str:
    """A styled HTML table that always fits its container: long text wraps, everything else scrolls inside the card."""
    if df is None or len(df) == 0:
        return f'<div class="kf-tw"><div class="kf-empty">{empty}</div></div>'
    head = "".join(
        f'<th class="{_ALIGN.get(c["kind"], "")}"' + (f' title="{html.escape(c["tip"])}"' if c["tip"] else "")
        + f'>{html.escape(c["label"])}{" ⓘ" if c["tip"] else ""}</th>' for c in cols)
    body = []
    for r in df.to_dict("records"):
        tds = []
        for c in cols:
            v, k = r.get(c["key"]), c["kind"]
            cls = f'{_ALIGN.get(k, "")} {k}'
            if v is None or (not isinstance(v, str) and pd.isna(v)):
                cell = ""
            elif k == "html":
                cell = v
            elif k in ("img", "logo"):
                cell = f'<img class="{"av" if k == "img" else "lg"}" src="{html.escape(str(v))}">' if v else ""
            elif k == "rank":
                cell = f'<span class="kf-rk r{int(v) if int(v) <= 3 else 0}">{int(v)}</span>'
            elif k == "wl":
                cell = f'<span class="kf-wl {v}">{v}</span>'
            elif k == "num":
                cell = (c["fmt"] or "{:,.0f}").format(v)
            elif k == "bar":
                pct = 0 if not c["vmax"] else max(0.0, min(1.0, float(v) / float(c["vmax"]))) * 100
                cell = f'<div class="kf-bar"><i style="width:{pct:.1f}%"></i><span>{(c["fmt"] or "{:,.0f}").format(v)}</span></div>'
            else:
                cell = html.escape(str(v))
            tds.append(f'<td class="{cls}">{cell}</td>')
        body.append(f'<tr>{"".join(tds)}</tr>')
    style = f' style="max-height:{max_height}px"' if max_height else ""
    return f'<div class="kf-tw{" tight" if tight else ""}"{style}><table class="kf-t"><thead><tr>{head}</tr></thead><tbody>{"".join(body)}</tbody></table></div>'


def show_table(df: pd.DataFrame, cols: list[dict], max_height: int | None = None, where=st, **kw) -> None:
    where.markdown(kf_table(df, cols, max_height, **kw), unsafe_allow_html=True)


def badges(ev: pd.DataFrame) -> str:
    """Medal badges: achievement emoji in a tier-colored frame. Hover one for what happened and when."""
    out = []
    for r in ev[ev["tier"] > 0].sort_values("tier", ascending=False).to_dict("records"):
        a, t = BY_KEY[r["ach"]], int(r["tier"])
        title = f"{a['name']} · {TIER_NAMES[t]}"
        if isinstance(r.get("detail"), str):
            title += f"\n{r['detail']}"
            title += "\nCounted over the whole game" if pd.isna(r.get("period")) else f"\n{start_str(r)} → {end_str(r) or start_str(r)}"
        out.append(f'<span class="kf-b t{t}" title="{html.escape(title)}">{a["emoji"]}</span>')
    return f'<div class="kf-badges">{"".join(out)}</div>' if out else ""


def badge_map(ev: pd.DataFrame, by: str | list[str]) -> dict:
    return {k: badges(g) for k, g in ev.groupby(by)} if len(ev) else {}


def elapsed_secs(period, clock) -> np.ndarray:
    """Game seconds elapsed at (period, clock). Overtimes are five minutes."""
    p, c = np.asarray(period, dtype="float64"), np.asarray(clock, dtype="float64")
    return np.where(p <= 4, (p - 1) * 720 + 720 - c, 2880 + (p - 5) * 300 + 300 - c)


def medal_counts(ev: pd.DataFrame) -> pd.DataFrame:
    m = ev[ev["tier"] > 0]
    if m.empty:
        return pd.DataFrame(columns=[1, 2, 3, 4])
    return m.pivot_table(index="ach", columns="tier", values="game_id", aggfunc="size", fill_value=0)


def chart_theme(c):
    return (c.configure(background="transparent", font="Rajdhani")
            .configure_axis(labelColor=MUTED, titleColor=MUTED, gridColor="#211D45", domainColor=EDGE, tickColor=EDGE,
                            labelFontSize=13, titleFontSize=13, labelFontWeight=600)
            .configure_legend(labelColor=INK, titleColor=MUTED, orient="top", labelFontSize=13)
            .configure_view(strokeWidth=0))


# Two XP ladders with the same twelve levels. Both double at every step; a season is far shorter than a career,
# so its ladder tops out at 7,680 XP where the career ladder tops out at 51,200.
RANK_NAMES = [("🐣", "Newbie"), ("🌱", "Rookie"), ("🪑", "Benchwarmer"), ("🔧", "Role Player"), ("🔋", "Sixth Man"), ("⭐", "Starter"),
              ("🏀", "Baller"), ("🌟", "All-Star"), ("💫", "Superstar"), ("🏆", "MVP"), ("👑", "Legend"), ("🐐", "GOAT")]
CAREER_CUTS = [0] + [50 * 2 ** k for k in range(11)]             # 50, 100, 200 ... 51,200
SEASON_CUTS = [0, 10] + [15 * 2 ** k for k in range(10)]         # 10 (one Bronze), 15, 30, 60 ... 7,680
CAREER_RANKS = [(c, e, n) for c, (e, n) in zip(CAREER_CUTS, RANK_NAMES)]
SEASON_RANKS = [(c, e, n) for c, (e, n) in zip(SEASON_CUTS, RANK_NAMES)]


def rank_idx(xp: float, ranks: list) -> int:
    i = 0
    for j, (cut, _e, _n) in enumerate(ranks):
        if xp >= cut:
            i = j
    return i


def rank_range(i: int, ranks: list) -> str:
    return f"{ranks[i][0]:,}+ XP" if i + 1 == len(ranks) else f"{ranks[i][0]:,} to {ranks[i + 1][0] - 1:,} XP"


def lvl_bar(xp: int) -> str:
    """Level bar on the page's ladder: season levels when one season is selected, career levels for All seasons."""
    ranks = PAGE_RANKS
    i = rank_idx(xp, ranks)
    lo, hi = ranks[i][0], (ranks[i + 1][0] if i + 1 < len(ranks) else None)
    prog = 1.0 if hi is None else (xp - lo) / (hi - lo)
    nxt = "MAX LEVEL" if hi is None else f"{xp:,} / {hi:,} XP to {ranks[i + 1][2]}"
    return (f'<div class="kf-lvl"><div class="bar"><i style="width:{prog * 100:.0f}%"></i></div>'
            f'<div class="lab">{PAGE_LADDER.upper()} LV {i + 1} · {ranks[i][1]} {ranks[i][2].upper()} · {nxt}</div></div>')


# ───────────────────────── global filters ─────────────────────────
seasons = sorted(GAMES["season"].unique(), reverse=True)
with st.sidebar:
    st.markdown(f"<div style=\"font-family:'Bungee';font-size:1.3rem;color:{VOLT}\">🎮 KILLFEED</div>"
                f"<div style=\"font-family:'JetBrains Mono';font-size:.72rem;color:{PINK};letter-spacing:2px\">BY MCCADEP8</div>",
                unsafe_allow_html=True)
    season = st.selectbox("Season", seasons + [ALL], help="Every tab follows this filter, except the all-time Record Book and the Glossary.")
    stype = st.radio("Games", ["All games", "Regular Season", "Postseason"], help="Postseason = Play-In + Playoffs.")
    st.caption(f"{INFO['games']:,} games · {INFO['possessions']:,} possessions · {seasons[-1]} to {seasons[0]}. "
               f"Data through {INFO['last_game_date']}. Source: ESPN play-by-play.")
    st.markdown("**XP per medal**  \n🥉 10 · 🥈 25 · 🥇 50 · 💎 100")

G = GAMES if season == ALL else GAMES[GAMES["season"] == season]
if stype == "Regular Season":
    G = G[G["season_type"] == "Regular Season"]
elif stype == "Postseason":
    G = G[G["season_type"] != "Regular Season"]
FKEY = (STAMP, season, stype)
PAGE_RANKS, PAGE_LADDER = (CAREER_RANKS, "career") if season == ALL else (SEASON_RANKS, "season")


@st.cache_data(show_spinner="Loading seasons…", max_entries=6)
def filtered(key: tuple) -> dict[str, pd.DataFrame]:
    _stamp, season_, stype_ = key
    parts = [load_season(STAMP, s) for s in (seasons if season_ == ALL else [season_])]
    out = {k: pd.concat([p[k] for p in parts], ignore_index=True) if len(parts) > 1 else parts[0][k]
           for k in ("events", "team_games", "player_games")}
    if stype_ != "All games":
        keep = GAMES[(GAMES["season_type"] == "Regular Season") == (stype_ == "Regular Season")]["game_id"]
        out = {k: v[v["game_id"].isin(keep)] for k, v in out.items()}
    pg = out["player_games"]
    out["player_games"] = pg.assign(played=pg[["fga", "fta", "reb", "ast", "stl", "blk", "tov"]].sum(axis=1) > 0)
    return out


F = filtered(FKEY)
EV, TG, PG = F["events"], F["team_games"], F["player_games"]
MED = EV[EV["tier"] > 0]


@st.cache_data(show_spinner=False, max_entries=12)
def counts_table(key: tuple) -> pd.DataFrame:
    """Medals and XP per entity x achievement x tier for the current filter."""
    _stamp, season_, stype_ = key
    if stype_ == "All games":
        c = C["alltime_counts"]
        c = c if season_ == ALL else c[c["season"] == season_]
        return c.groupby(["scope", "ach", "entity_id", "tier"], as_index=False)[["n", "xp"]].sum()
    m = filtered(key)["events"]
    m = m[m["tier"] > 0]
    ent = np.where(m["scope"].astype(object) == "player", m["player_id"].astype(object), m["team_id"].astype(object))
    m = pd.DataFrame({"scope": m["scope"].astype(object), "ach": m["ach"].astype(object), "entity_id": ent,
                      "tier": m["tier"].to_numpy(), "xp": m["xp"].to_numpy()})
    return m.groupby(["scope", "ach", "entity_id", "tier"], as_index=False).agg(n=("xp", "size"), xp=("xp", "sum"))


CT = counts_table(FKEY)
XP_BY = CT.groupby(["scope", "entity_id"])["xp"].sum()
PXP = XP_BY["player"] if "player" in XP_BY.index.get_level_values(0) else pd.Series(dtype=float)
TXP = XP_BY["team"] if "team" in XP_BY.index.get_level_values(0) else pd.Series(dtype=float)

st.markdown(
    '<div class="kf-hero"><div class="kf-by">A MCCADEP8 PROJECT</div><h1>NBA <span>KILLFEED</span></h1>'
    f"<p>Every NBA game since {seasons[-1]}, replayed possession by possession and scored like a video game. "
    "Kill Streaks. Headshots. Beat Downs. Wombo Combos. 33 achievements, four tiers, and the win rates behind them.</p>"
    f'<div class="kf-chips"><span class="kf-chip"><b>{INFO["games"]:,}</b> GAMES</span>'
    f'<span class="kf-chip"><b>{INFO["possessions"]:,}</b> POSSESSIONS</span>'
    f'<span class="kf-chip"><b>{INFO["medals"]:,}</b> MEDALS</span>'
    f'<span class="kf-chip"><b>{len(seasons)}</b> SEASONS</span></div></div>',
    unsafe_allow_html=True,
)
if G.empty:
    st.warning("No games match that filter.")
    st.stop()

tabs = st.tabs(["🏠 Home", "🧑 Players", "🏀 Teams", "📋 Box Score", "🏆 Leaders", "🔺 Pyramid", "📈 Win Rates", "📖 Glossary"])

# ───────────────────────── HOME ─────────────────────────
with tabs[0]:
    n_med = int(CT["n"].sum())
    c = st.columns(5)
    c[0].metric("Games", f"{len(G):,}")
    c[1].metric("Possessions", f"{int(TG['poss'].sum()):,}", help="A possession ends on a defensive rebound, a made shot or last free throw, a turnover, or the end of a period.")
    c[2].metric("Medals unlocked", f"{n_med:,}")
    c[3].metric("💎 Platinum", f"{int(CT[CT['tier'] == 4]['n'].sum()):,}")
    c[4].metric("Medals per game", f"{n_med / len(G):.1f}")

    last_date = G["game_date"].max()
    last_ids = G[G["game_date"] == last_date]["game_id"]
    left, right = st.columns([3, 2])
    with left:
        st.subheader(f"Latest night · {last_date}")
        night = MED[MED["game_id"].isin(last_ids) & (MED["tier"] >= 2)].sort_values(["tier", "xp"], ascending=False)
        st.markdown(feed_html(enrich(night.head(40)), show_game=True, limit=40), unsafe_allow_html=True)
    with right:
        st.subheader("XP leaders")
        px = PXP.nlargest(8).rename("xp").reset_index()
        px["Player"] = px["entity_id"].map(PNAME)
        px["img"] = px["entity_id"].map(PLAYERS["headshot"])
        px["#"] = px.index + 1
        show_table(px, [col("#", "#", "rank"), col("img", "", "img"), col("Player", "Player", "strong"),
                        col("xp", "XP", "bar", vmax=px["xp"].max() if len(px) else 1)], tight=True)
        tx = TXP.nlargest(8).rename("xp").reset_index()
        tx["Team"] = tx["entity_id"].map(TEAMS["name"])
        tx["img"] = tx["entity_id"].map(TEAMS["logo"])
        tx["#"] = tx.index + 1
        show_table(tx, [col("#", "#", "rank"), col("img", "", "logo"), col("Team", "Team", "strong"),
                        col("xp", "XP", "bar", vmax=tx["xp"].max() if len(tx) else 1)], tight=True)

    st.subheader("Recent Platinum medals")
    plat = MED[MED["tier"] == 4].sort_values(["game_id", "elapsed"], ascending=False).head(30)
    st.markdown(feed_html(enrich(plat), show_game=True, limit=30), unsafe_allow_html=True)

    st.subheader("How often each medal is earned")
    freq = CT.groupby(["scope", "ach", "tier"], as_index=False)["n"].sum()
    freq["Achievement"] = freq["ach"].map(lambda k: f"{BY_KEY[k]['emoji']} {BY_KEY[k]['name']}")
    freq["Tier"] = freq["tier"].map(TIER_NAMES)
    freq["per_game"] = freq["n"] / len(G)
    scope_pick = st.radio("Show", ["Team achievements", "Player achievements"], horizontal=True, key="home_scope")
    keys = [a["key"] for a in CATALOG if a["scope"] == ("team" if scope_pick.startswith("Team") else "player")]
    order = [f"{BY_KEY[k]['emoji']} {BY_KEY[k]['name']}" for k in keys]
    ch = alt.Chart(freq[freq["ach"].isin(keys)]).mark_bar(cornerRadiusEnd=3, height=15, stroke=BG, strokeWidth=1.5).encode(
        y=alt.Y("Achievement:N", sort=order, title=None, axis=alt.Axis(labelLimit=240)),
        x=alt.X("per_game:Q", title="Medals per game (both teams)", stack="zero"),
        color=alt.Color("Tier:N", sort=list(TIER_NAMES.values())[1:], title=None,
                        scale=alt.Scale(domain=list(TIER_NAMES.values())[1:], range=list(TIER_COLOR.values()))),
        order=alt.Order("tier:Q"),
        tooltip=["Achievement", "Tier", alt.Tooltip("n:Q", title="Medals", format=","), alt.Tooltip("per_game:Q", title="Per game", format=".2f")],
    ).properties(height=max(280, 31 * len(keys)))
    st.altair_chart(chart_theme(ch), width="stretch")


def id_card(img: str, name: str, sub: str, xp: int, stats: list[tuple[str, str]], img_style: str = "", show_level: bool = True) -> str:
    return (f'<div class="kf-id"><img src="{img}" style="{img_style}"><div><div class="n">{html.escape(name)}</div>'
            f'<div class="s">{sub}</div>{lvl_bar(xp) if show_level else ""}</div><div class="stats">'
            + "".join(f"<div><b>{v}</b><span>{k}</span></div>" for k, v in stats) + "</div></div>")


def tier_stats(m: pd.DataFrame) -> list[tuple[str, str]]:
    tc = m["tier"].value_counts()
    return [(f"{TIER_EMOJI[t]} {TIER_NAMES[t]}", f"{int(tc.get(t, 0)):,}") for t in (4, 3, 2, 1)]


# ───────────────────────── PLAYER LOOKUP ─────────────────────────
with tabs[1]:
    played = PG[PG["played"]].groupby("player_id").size()
    opts = [p for p in PXP.sort_values(ascending=False).index if p in PLAYERS.index and p in played.index]
    seen = set(opts)
    opts += [p for p in played.index if p in PLAYERS.index and p not in seen]
    pid = st.selectbox("Player", opts, format_func=lambda p: PNAME[p], help="Sorted by total XP. Type to search.")
    pe = enrich(EV[EV["player_id"] == pid])
    pm = pe[pe["tier"] > 0]
    pgs = PG[(PG["player_id"] == pid) & PG["played"]].merge(GAMES[["game_id", "game_date", "home_id", "away_id"]], on="game_id").sort_values("game_date", ascending=False)
    info = PLAYERS.loc[pid]
    xp = int(pm["xp"].sum())
    team_name = TEAMS.at[info["team_id"], "name"] if info["team_id"] in TEAMS.index else ""
    head = info["headshot"] or f"https://a.espncdn.com/i/headshots/nba/players/full/{pid}.png"
    st.markdown(id_card(head, info["player"], f"{team_name} · #{int((PXP > xp).sum()) + 1} in XP", xp,
                        [("Games", f"{len(pgs):,}"), ("XP / game", f"{xp / max(len(pgs), 1):.1f}"), ("Medals", f"{len(pm):,}")] + tier_stats(pm)),
                unsafe_allow_html=True)

    st.subheader("Trophy case")
    st.caption("Hover an emoji for the rule and a pill for the tier requirement. Both show the last time he did it.")
    best = pe[pe["ach"].map(lambda k: BY_KEY[k]["tiers"] is not None)].groupby("ach")["value"].max()
    st.markdown(trophy_grid(medal_counts(pe), "player", best, last_times(pe)), unsafe_allow_html=True)

    a, b = st.columns([1, 1])
    with a:
        st.subheader("Everything they've done")
        f1, f2 = st.columns(2)
        pick = f1.multiselect("Achievement", sorted(pm["name"].unique()), key="pl_ach")
        mint = f2.select_slider("Minimum tier", options=[1, 2, 3, 4], format_func=lambda t: f"{TIER_EMOJI[t]} {TIER_NAMES[t]}", key="pl_tier")
        show = pm[pm["tier"] >= mint]
        if pick:
            show = show[show["name"].isin(pick)]
        st.markdown(feed_html(show.sort_values(["game_date", "elapsed"], ascending=False), show_game=True, limit=400), unsafe_allow_html=True)
        st.caption(f"{len(show):,} medals match (showing up to 400). Each row shows when it started → ended; hover the time for the full stamp.")
    with b:
        st.subheader("Game log")
        log = pgs.head(250).copy()
        log["XP"] = log["game_id"].map(pm.groupby("game_id")["xp"].sum()).fillna(0).astype(int)
        log["Medals"] = log["game_id"].map(badge_map(pm[pm["game_id"].isin(log["game_id"])], "game_id")).fillna("")
        log["Date"] = log["game_date"].str[2:]
        log["Opp"] = np.where(log["team_id"] == log["home_id"], "vs " + log["away_id"].map(ABBR), "@ " + log["home_id"].map(ABBR))
        log["FG"] = log["fgm"].astype(str) + "-" + log["fga"].astype(str)
        log["3P"] = log["fg3m"].astype(str) + "-" + log["fg3a"].astype(str)
        log["W/L"] = np.where(log["win"], "W", "L")
        show_table(log, [col("Date", "Date", "dim"), col("Opp"), col("W/L", "", "wl"), col("pts", "PTS", "num"), col("reb", "REB", "num"),
                         col("ast", "AST", "num"), col("FG", "FG", "dim"), col("3P", "3P", "dim"), col("XP", "XP", "hl"),
                         col("Medals", "Medals", "html", tip="Hover a badge for what happened and when it started and ended.")], max_height=660, tight=True)
        if len(pgs) > 250:
            st.caption(f"Latest 250 of {len(pgs):,} games.")


# ───────────────────────── TEAM LOOKUP ─────────────────────────
with tabs[2]:
    have = set(TG["team_id"])
    tids = [t for t in TEAMS.index if t in have]
    tid = st.selectbox("Team", tids, format_func=lambda t: TEAMS.at[t, "name"])
    te_all = enrich(EV[EV["team_id"] == tid])
    te = te_all[te_all["scope"] == "team"]
    tm = te[te["tier"] > 0]
    tgs = TG[TG["team_id"] == tid]
    xp = int(tm["xp"].sum())
    w, l = int(tgs["win"].sum()), int((~tgs["win"]).sum())
    st.markdown(id_card(TEAMS.at[tid, "logo"], TEAMS.at[tid, "name"],
                        f"{w}-{l} · #{int((TXP > xp).sum()) + 1} in team XP · {tgs['pts'].sum() / max(tgs['poss'].sum(), 1) * 100:.1f} pts per 100 possessions",
                        xp, [("XP / game", f"{xp / max(len(tgs), 1):.0f}"), ("Medals", f"{len(tm):,}")] + tier_stats(tm),
                        img_style=f"background:none;border-color:{TEAMS.at[tid, 'color']}", show_level=False), unsafe_allow_html=True)

    st.subheader("Team trophy case")
    best = te[te["ach"].map(lambda k: BY_KEY[k]["tiers"] is not None)].groupby("ach")["value"].max()
    st.markdown(trophy_grid(medal_counts(te), "team", best, last_times(te)), unsafe_allow_html=True)

    a, b = st.columns([3, 2])
    with a:
        st.subheader("Everything they've done")
        f1, f2, f3 = st.columns(3)
        who = f1.radio("Show", ["Team", "Players", "Both"], horizontal=True, key="tm_who")
        mint = f2.select_slider("Minimum tier", options=[1, 2, 3, 4], value=3, format_func=lambda t: f"{TIER_EMOJI[t]} {TIER_NAMES[t]}", key="tm_tier")
        src = te_all[te_all["tier"] >= mint]
        if who != "Both":
            src = src[src["scope"] == who.lower().rstrip("s")]
        pick = f3.multiselect("Achievement", sorted(src["name"].unique()), key="tm_ach")
        if pick:
            src = src[src["name"].isin(pick)]
        st.markdown(feed_html(src.sort_values(["game_date", "elapsed"], ascending=False), show_game=True, limit=400), unsafe_allow_html=True)
        st.caption(f"{len(src):,} medals match (showing up to 400). Each row shows when it started → ended; hover the time for the full stamp.")
    with b:
        st.subheader("Record when they earn it")
        st.caption("Win-loss record in games where the team earned at least one medal of that type.")
        rec = []
        for a_ in CATALOG:
            if a_["scope"] != "team":
                continue
            sub = tgs[tgs["game_id"].isin(set(tm[tm["ach"] == a_["key"]]["game_id"]))]
            if len(sub):
                rec.append({"Achievement": f"{a_['emoji']} {a_['name']}", "Games": len(sub), "W": int(sub["win"].sum()),
                            "L": int((~sub["win"]).sum()), "Win %": sub["win"].mean() * 100})
        show_table(pd.DataFrame(rec), [col("Achievement", "Achievement", "strong"), col("Games", "Games", "num"), col("W", "W", "num"),
                                       col("L", "L", "num"), col("Win %", "Win %", "bar", fmt="{:.0f}%", vmax=100)], tight=True)
        st.subheader("Roster medal count")
        rm = te_all[(te_all["scope"] == "player") & (te_all["tier"] > 0)]
        if len(rm):
            ros = rm.pivot_table(index="player_id", columns="tier", values="game_id", aggfunc="size", fill_value=0).reindex(columns=[4, 3, 2, 1], fill_value=0)
            ros.columns = [TIER_EMOJI[t] for t in (4, 3, 2, 1)]
            ros["XP"] = rm.groupby("player_id")["xp"].sum()
            ros = ros.sort_values("XP", ascending=False).reset_index()
            ros["Player"] = ros["player_id"].map(PNAME).fillna("Unknown")
            ros["img"] = ros["player_id"].map(PLAYERS["headshot"])
            show_table(ros, [col("img", "", "img"), col("Player", "Player", "strong")] + [col(TIER_EMOJI[t], TIER_EMOJI[t], "num") for t in (4, 3, 2, 1)]
                       + [col("XP", "XP", "bar", vmax=ros["XP"].max())], max_height=560, tight=True)


# ───────────────────────── GAME BOX SCORE ─────────────────────────
with tabs[3]:
    f1, f2, f3 = st.columns([1, 1, 2])
    team_f = f1.selectbox("Team filter", ["All teams"] + sorted(TEAMS["abbr"].tolist()), key="bx_team")
    gg = G if team_f == "All teams" else G[(G["home_abbr"] == team_f) | (G["away_abbr"] == team_f)]
    dates = sorted(gg["game_date"].unique(), reverse=True)
    date = f2.selectbox("Date", dates, key="bx_date")
    day = gg[gg["game_date"] == date].set_index("game_id")
    gid = f3.selectbox("Game", day.index.tolist(), key="bx_game", format_func=lambda g: (
        f"{day.at[g, 'away_abbr']} {day.at[g, 'away_score']} @ {day.at[g, 'home_abbr']} {day.at[g, 'home_score']}  ({day.at[g, 'season_type']})"))
    gm = GI.loc[gid]
    ge = enrich(EV[EV["game_id"] == gid])
    gmed = ge[ge["tier"] > 0]
    home, away = gm["home_id"], gm["away_id"]
    hw = gm["home_score"] > gm["away_score"]
    ot = "" if gm["periods"] <= 4 else (" · OT" if gm["periods"] == 5 else f" · {gm['periods'] - 4}OT")
    xp_by = gmed.groupby("team_id")["xp"].sum()
    st.markdown(
        f'<div class="kf-score"><div style="text-align:center"><img src="{TEAMS.at[away, "logo"]}"><div class="tn">{TEAMS.at[away, "name"]}</div>'
        f'<div class="mid">{int(xp_by.get(away, 0)):,} XP</div></div>'
        f'<div class="pts {"lose" if hw else ""}">{gm["away_score"]}</div>'
        f'<div class="mid">FINAL{ot}<br>{gm["game_date"]}<br>{gm["season_type"]}</div>'
        f'<div class="pts {"" if hw else "lose"}">{gm["home_score"]}</div>'
        f'<div style="text-align:center"><img src="{TEAMS.at[home, "logo"]}"><div class="tn">{TEAMS.at[home, "name"]}</div>'
        f'<div class="mid">{int(xp_by.get(home, 0)):,} XP</div></div></div>', unsafe_allow_html=True)

    ps = game_flow(STAMP, gm["season"], int(gid))
    AW, HM = gm["away_abbr"], gm["home_abbr"]
    gp = PG[(PG["game_id"] == gid) & PG["played"]]
    pm_g = gmed[gmed["scope"] == "player"]

    # line score, with each side's medal haul
    bounds = [720.0 * i for i in range(1, 5)] + [2880.0 + 300.0 * j for j in range(1, int(gm["periods"]) - 3)]
    plabels = [period_label(i) for i in range(1, len(bounds) + 1)]
    el = ps["end_elapsed"].to_numpy(dtype="float64")
    line_rows = []
    for side, t_ in (("away", away), ("home", home)):
        sc_ = ps[f"{side}_score"].to_numpy()
        cum = [0] + [int(sc_[k - 1]) if (k := int(np.searchsorted(el, b_ + 0.05, side="right"))) else 0 for b_ in bounds]
        cum[-1] = int(gm[f"{side}_score"])
        mine = gmed[gmed["team_id"] == t_]
        tc_ = mine["tier"].value_counts()
        line_rows.append({"img": TEAMS.at[t_, "logo"], "Team": TEAMS.at[t_, "name"], **{l_: cum[i + 1] - cum[i] for i, l_ in enumerate(plabels)},
                          "T": cum[-1], "XP": int(mine["xp"].sum()), **{TIER_EMOJI[t]: int(tc_.get(t, 0)) for t in (4, 3, 2, 1)}})
    show_table(pd.DataFrame(line_rows), [col("img", "", "logo"), col("Team", "Team", "strong")] + [col(l_, l_, "num") for l_ in plabels]
               + [col("T", "Final", "hl"), col("XP", "XP", "hl", tip="XP from every medal the team and its players earned in this game.")]
               + [col(TIER_EMOJI[t], TIER_EMOJI[t], "num") for t in (4, 3, 2, 1)])

    # stars of the game
    star_xp = pm_g.groupby("player_id")["xp"].sum().nlargest(4)
    if len(star_xp):
        st.subheader("Stars of the game")
        pbadges = badge_map(pm_g, "player_id")
        cards = []
        for p_, x_ in star_xp.items():
            ln = gp[gp["player_id"] == p_]
            stat = "" if ln.empty else f" · {int(ln['pts'].iloc[0])} PTS · {int(ln['reb'].iloc[0])} REB · {int(ln['ast'].iloc[0])} AST"
            tm_ = pm_g[pm_g["player_id"] == p_]["team"].iloc[0]
            pic = (PLAYERS.at[p_, "headshot"] if p_ in PLAYERS.index else None) or f"https://a.espncdn.com/i/headshots/nba/players/full/{p_}.png"
            cards.append(f'<div class="kf-card"><div class="kf-star"><img src="{pic}"><div><div class="nm">{html.escape(PNAME.get(p_, "Unknown"))}</div>'
                         f'<div class="ln">{tm_}{stat}</div></div><div class="xp">{int(x_)}<small>XP</small></div></div>'
                         f'<div style="margin-top:10px">{pbadges.get(p_, "")}</div></div>')
        st.markdown(f'<div class="kf-grid" style="grid-template-columns:repeat(auto-fit,minmax(250px,1fr))">{"".join(cards)}</div>', unsafe_allow_html=True)

    # game flow + medal timeline
    st.subheader("Game flow and medal timeline")
    c1, c2 = st.columns([1, 3])
    mint = c1.select_slider("Minimum tier", options=[1, 2, 3, 4], format_func=lambda t: f"{TIER_EMOJI[t]} {TIER_NAMES[t]}", key="bx_tier",
                            help="Applies to the timeline and the killfeed below.")
    c2.markdown(f'<div class="kf-def" style="margin-top:6px">Top: the score margin after every possession. Below it, every medal drawn from the moment it '
                f'<b>started</b> to the moment it <b>ended</b>. <b style="color:{AWAY_C}">{AW}</b> is pink, <b style="color:{HOME_C}">{HM}</b> is cyan, '
                "and a thicker bar is a higher tier. Hover any bar for who, what and when.</div>", unsafe_allow_html=True)
    flow = pd.DataFrame({"min": ps["end_elapsed"].astype("float64") / 60, "margin": (ps["home_score"] - ps["away_score"]).astype(int),
                         "score": AW + " " + ps["away_score"].astype(str) + ", " + HM + " " + ps["home_score"].astype(str)})
    flow = pd.concat([pd.DataFrame({"min": [0.0], "margin": [0], "score": ["0-0"]}), flow], ignore_index=True)
    gmin = float(max(flow["min"].max(), bounds[-1] / 60))
    qt = [0.0] + [b_ / 60 for b_ in bounds]
    xscale = alt.Scale(domain=[0, gmin], nice=False)

    def xaxis(last: bool) -> alt.Axis:
        return alt.Axis(values=qt, gridColor="#4A4390", gridDash=[3, 3], labels=last, ticks=last, format="d",
                        title="Game minute (dashed lines are period breaks)" if last else None)

    tl = gmed[gmed["period"].notna() & (gmed["tier"] >= mint) & ~gmed["ach"].map(lambda k: BY_KEY[k]["kind"] == "tally")].copy()
    tl["start"] = tl["elapsed"].astype("float64") / 60
    tl["end"] = np.maximum(elapsed_secs(tl["end_period"], tl["end_clock"]) / 60, tl["start"] + 0.25)
    tl["Team"] = tl["team"]
    tl["Tier"] = tl["tier"].map(TIER_NAMES)
    tl["Medal"] = tl["emoji"] + " " + tl["name"]
    tl["Who"] = tl["player"].fillna(tl["team"])
    tl["When"] = tl.apply(span_str, axis=1) if len(tl) else ""
    tt, pt = tl[tl["scope"] == "team"], tl[tl["scope"] == "player"].copy()
    last_panel = "player" if len(pt) else ("team" if len(tt) else "flow")
    tips = [alt.Tooltip("Who:N"), alt.Tooltip("Medal:N"), alt.Tooltip("Tier:N"), alt.Tooltip("detail:N", title="What"), alt.Tooltip("When:N")]
    team_color = alt.Color("Team:N", scale=alt.Scale(domain=[AW, HM], range=[AWAY_C, HOME_C]), legend=None)
    tier_size = alt.Size("tier:Q", scale=alt.Scale(domain=[1, 4], range=[5, 15]), legend=None)

    def ptitle(text: str) -> alt.TitleParams:
        return alt.TitleParams(text, anchor="start", color=MUTED, fontSize=12, font="Bungee", fontWeight="normal", dy=-2)

    base = alt.Chart(flow).encode(x=alt.X("min:Q", scale=xscale, axis=xaxis(last_panel == "flow")))
    area = base.mark_area(interpolate="step-after", color=VOLT, opacity=.13).encode(y="margin:Q")
    line = base.mark_line(interpolate="step-after", strokeWidth=2, color=VOLT).encode(
        y=alt.Y("margin:Q", title=f"{HM} lead"), tooltip=[alt.Tooltip("min:Q", format=".1f", title="Minute"), alt.Tooltip("score:N", title="Score")])
    zero = alt.Chart(pd.DataFrame({"y": [0]})).mark_rule(color="#8A84C0", strokeDash=[4, 4]).encode(y="y:Q")
    panels = [(zero + area + line).properties(height=240, title=ptitle("SCORE MARGIN"))]
    if len(tt):
        order = [f"{a['emoji']} {a['name']}" for a in CATALOG if a["scope"] == "team"]
        present = [o for o in order if o in set(tt["Medal"])]
        layers = [alt.Chart(tt[tt["Team"] == ab]).mark_bar(yOffset=off, cornerRadius=3).encode(
            x=alt.X("start:Q", scale=xscale, axis=xaxis(last_panel == "team")), x2="end:Q",
            y=alt.Y("Medal:N", sort=present, scale=alt.Scale(domain=present), title=None, axis=alt.Axis(labelLimit=230)),
            size=tier_size, color=team_color, tooltip=tips) for ab, off in ((AW, -8), (HM, 8)) if (tt["Team"] == ab).any()]
        panels.append(alt.layer(*layers).properties(height=38 * len(present), title=ptitle(f"TEAM MEDALS ({AW} on top, {HM} below)")))
    if len(pt):
        pt["Row"] = pt["player"].fillna("Unknown") + " · " + pt["team"]
        xpo = pt.groupby(["team", "Row"], as_index=False)["xp"].sum()
        prow = [r_ for ab in (AW, HM) for r_ in xpo[xpo["team"] == ab].sort_values("xp", ascending=False)["Row"]]
        py = alt.Y("Row:N", sort=prow, scale=alt.Scale(domain=prow), title=None, axis=alt.Axis(labelLimit=230))
        bars_ = alt.Chart(pt).mark_bar(cornerRadius=3).encode(x=alt.X("start:Q", scale=xscale, axis=xaxis(True)), x2="end:Q", y=py,
                                                                size=tier_size, color=team_color, tooltip=tips)
        emo = alt.Chart(pt).mark_text(align="right", dx=-3, fontSize=12).encode(x="start:Q", y=py, text="emoji:N", tooltip=tips)
        panels.append((bars_ + emo).properties(height=27 * len(prow), title=ptitle("PLAYER MEDALS")))
    st.altair_chart(chart_theme(alt.vconcat(*panels, spacing=14).resolve_scale(x="shared")), width="stretch")
    if tl.empty:
        st.caption("No timed medals at this tier. Lower the minimum tier to see more.")

    # head to head
    st.subheader("Team medals, head to head")
    rows = []
    for a_ in CATALOG:
        if a_["scope"] != "team":
            continue
        r = {"Achievement": f'<span title="{html.escape(a_["rule"])}" style="cursor:help"><span style="font-size:1.25rem">{a_["emoji"]}</span> '
                            f'<span class="kf-ach">{a_["name"]}</span></span>'}
        for t_, ab in ((away, AW), (home, HM)):
            sub = ge[(ge["ach"] == a_["key"]) & (ge["team_id"] == t_)]
            med = sub[sub["tier"] > 0].sort_values(["tier", "value"], ascending=False)
            cell = badges(med)
            if a_["kind"] == "tally":
                val = int(sub["value"].max()) if len(sub) else 0
                cell = f'<div style="display:flex;align-items:center;gap:8px"><span style="font-family:JetBrains Mono,monospace;font-weight:700">{val}</span>{cell}</div>'
            r[ab] = cell or '<span style="color:#5A5490">none</span>'
            top = med.iloc[0] if len(med) else None
            r[f"{ab} best"] = "" if top is None else f"{top['detail']}" + ("" if pd.isna(top["period"]) or a_["key"] == "first_to" else f"  [{span_str(top)}]")
        rows.append(r)
    show_table(pd.DataFrame(rows), [col(f"{AW} best", f"{AW} best", "wrap", tip="The team's top medal of that type, with when it started → ended in brackets."),
                                    col(AW, AW, "html"), col("Achievement", "Achievement", "html", tip="Hover a name for the rule."),
                                    col(HM, HM, "html"), col(f"{HM} best", f"{HM} best", "wrap")])

    st.subheader("Player box score")
    for t_ in (away, home):
        sub = gp[gp["team_id"] == t_].copy()
        mine = pm_g[pm_g["team_id"] == t_]
        sub["Player"] = sub["player_id"].map(PNAME).fillna("Unknown")
        sub["img"] = sub["player_id"].map(PLAYERS["headshot"])
        sub["Medals"] = sub["player_id"].map(badge_map(mine, "player_id")).fillna("")
        sub["XP"] = sub["player_id"].map(mine.groupby("player_id")["xp"].sum()).fillna(0).astype(int)
        sub["FG"] = sub["fgm"].astype(str) + "-" + sub["fga"].astype(str)
        sub["3P"] = sub["fg3m"].astype(str) + "-" + sub["fg3a"].astype(str)
        sub["FT"] = sub["ftm"].astype(str) + "-" + sub["fta"].astype(str)
        sub = sub.sort_values(["pts", "XP"], ascending=False)
        st.markdown(f'<div class="kf-ach" style="font-size:.95rem;margin:6px 0 2px"><img src="{TEAMS.at[t_, "logo"]}" style="height:26px;vertical-align:-7px"> '
                    f'{TEAMS.at[t_, "name"]}</div>', unsafe_allow_html=True)
        show_table(sub, [col("img", "", "img"), col("Player", "Player", "strong"), col("pts", "PTS", "hl"), col("reb", "REB", "num"), col("ast", "AST", "num"),
                         col("FG", "FG", "dim"), col("3P", "3P", "dim"), col("FT", "FT", "dim"), col("stl", "STL", "num"), col("blk", "BLK", "num"),
                         col("tov", "TO", "num"), col("XP", "XP", "hl"),
                         col("Medals", "Medals", "html", tip="Hover a badge for what happened and when it started and ended.")])
    st.caption("This box score is rebuilt purely from possessions, so there are no minutes.")

    st.subheader("Killfeed")
    feed = gmed[gmed["tier"] >= mint]
    a, b = st.columns([3, 2])
    a.markdown("**As it happened** (start → end on every row)")
    a.markdown(feed_html(feed[feed["period"].notna()].sort_values("elapsed"), limit=600), unsafe_allow_html=True)
    b.markdown("**Post-game awards** (full-game tallies)")
    b.markdown(feed_html(feed[feed["period"].isna()].sort_values("tier", ascending=False), limit=200), unsafe_allow_html=True)


# ───────────────────────── LEAGUE LEADERS ─────────────────────────
def entity_cols(df: pd.DataFrame, sc: str, col: str = "entity_id") -> pd.DataFrame:
    if sc == "player":
        df["Name"] = df[col].map(PNAME).fillna("Unknown")
        df["img"] = df[col].map(PLAYERS["headshot"])
        df["Team"] = df[col].map(PLAYERS["team_id"]).map(ABBR)
    else:
        df["Name"] = df[col].map(TEAMS["name"])
        df["img"] = df[col].map(TEAMS["logo"])
        df["Team"] = df[col].map(ABBR)
    return df


def record_rows(rec: pd.DataFrame, sc: str) -> pd.DataFrame:
    """Readable rows from records.parquet: who, when it started, when it ended."""
    rec = enrich(rec.drop(columns=["game_date", "home_id", "away_id", "season"], errors="ignore"))
    rec["Name"] = rec["player"] if sc == "player" else rec["team_id"].map(TEAMS["name"])
    rec["Started"] = rec.apply(start_str, axis=1)
    rec["Ended"] = rec.apply(end_str, axis=1)
    rec["Tier"] = rec["tier"].map(lambda t: f"{TIER_EMOJI.get(t, '')} {TIER_NAMES[t]}")
    return rec


@st.cache_data(show_spinner=False, max_entries=12)
def hauls(key: tuple, sc_: str) -> pd.DataFrame:
    m = filtered(key)["events"]
    m = m[(m["tier"] > 0) & (m["scope"] == sc_)]
    ent = "player_id" if sc_ == "player" else "team_id"
    m = pd.DataFrame({"entity_id": m[ent].astype(object), "game_id": m["game_id"].to_numpy(), "ach": m["ach"].astype(object),
                      "tier": m["tier"].to_numpy(), "xp": m["xp"].to_numpy()})
    top = m.groupby(["entity_id", "game_id"])["xp"].agg(XP="sum", Medals="size").nlargest(25, "XP").reset_index()
    if top.empty:
        return top.assign(Haul="")
    keep = m.merge(top[["entity_id", "game_id"]], on=["entity_id", "game_id"])
    haul = pd.Series(badge_map(keep, ["entity_id", "game_id"]), name="Haul")
    haul.index.names = ["entity_id", "game_id"]
    return top.join(haul, on=["entity_id", "game_id"])


with tabs[4]:
    f1, f2, f3 = st.columns([1, 2, 1])
    scope = f1.radio("Leaderboard", ["Players", "Teams"], horizontal=True, key="ld_scope")
    sc = "player" if scope == "Players" else "team"
    keys = [a["key"] for a in CATALOG if a["scope"] == sc]
    ach = f2.selectbox("Achievement", ["__all__"] + keys, key="ld_ach",
                       format_func=lambda k: "⭐ All achievements (XP)" if k == "__all__" else f"{BY_KEY[k]['emoji']} {BY_KEY[k]['name']}: {BY_KEY[k]['tagline']}")
    sort_by = f3.selectbox("Sort by", ["XP", "XP / game", "Total medals", "Medals / game", "💎 Platinum", "🥇 Gold"], key="ld_sort")
    if ach != "__all__":
        a_ = BY_KEY[ach]
        st.markdown(f'<div class="kf-def">{a_["emoji"]} <b>{a_["name"]}</b>: {html.escape(a_["rule"])}<br>'
                    + " · ".join(f"{TIER_EMOJI[t]} {html.escape(l)}" for t, l in tier_ladder(a_)) + "</div>", unsafe_allow_html=True)
    src = CT[CT["scope"] == sc]
    if ach != "__all__":
        src = src[src["ach"] == ach]
    board = src.pivot_table(index="entity_id", columns="tier", values="n", aggfunc="sum", fill_value=0).reindex(columns=[4, 3, 2, 1], fill_value=0)
    board.columns = ["💎 Platinum", "🥇 Gold", "🥈 Silver", "🥉 Bronze"]
    board["Total medals"] = board.sum(axis=1)
    board["XP"] = src.groupby("entity_id")["xp"].sum()
    gp_s = PG[PG["played"]].groupby("player_id").size() if sc == "player" else TG.groupby("team_id").size()
    board = entity_cols(board.reset_index(), sc)
    board["GP"] = board["entity_id"].map(gp_s).fillna(0).astype(int)
    board["XP / game"] = board["XP"] / board["GP"].clip(lower=1)
    board["Medals / game"] = board["Total medals"] / board["GP"].clip(lower=1)
    min_gp = max(5, int(gp_s.max() * 0.25)) if sc == "player" else 1
    if "game" in sort_by and sc == "player":
        board = board[board["GP"] >= min_gp]
    board = board.sort_values([sort_by, "XP"], ascending=False).head(100).reset_index(drop=True)
    board.insert(0, "#", board.index + 1)
    show_cols = ["#", "img", "Name", "Team", "GP", "XP", "XP / game", "Total medals", "Medals / game", "💎 Platinum", "🥇 Gold", "🥈 Silver", "🥉 Bronze"]
    if sc == "team":
        show_cols.remove("Team")
    per_help = f"Per game played. Sorting by a per-game column needs at least {min_gp} games." if sc == "player" else "Per game played."
    spec = {"#": col("#", "#", "rank"), "img": col("img", "", "img" if sc == "player" else "logo"), "Name": col("Name", "Name", "strong"),
            "Team": col("Team", "Team", "dim"), "GP": col("GP", "GP", "num"),
            "XP": col("XP", "XP", "bar", vmax=board["XP"].max() if len(board) else 1),
            "XP / game": col("XP / game", "XP / G", "num", fmt="{:.1f}", tip=per_help),
            "Total medals": col("Total medals", "Medals", "num"),
            "Medals / game": col("Medals / game", "Medals / G", "num", fmt="{:.2f}", tip=per_help),
            "💎 Platinum": col("💎 Platinum", "💎", "num"), "🥇 Gold": col("🥇 Gold", "🥇", "num"),
            "🥈 Silver": col("🥈 Silver", "🥈", "num"), "🥉 Bronze": col("🥉 Bronze", "🥉", "num")}
    show_table(board, [spec[c_] for c_ in show_cols], max_height=640, tight=True)

    st.subheader(f"All-time record book · {scope}")
    st.caption(f"Every achievement: the biggest single instance ever and who owns the most medals. All {len(seasons)} seasons, regardless of the sidebar filter.")
    AC, REC = C["alltime_counts"], C["records"]

    def ent_name(e: str) -> str:
        return PNAME.get(e, "Unknown") if sc == "player" else TEAMS.at[e, "name"]

    book = []
    for k in keys:
        a_ = BY_KEY[k]
        row = {"Achievement": f"{a_['emoji']} {a_['name']}"}
        r_ = REC[REC["ach"] == k]
        if len(r_) and a_["tiers"] is not None:
            best_v = r_["value"].max()
            top = record_rows(r_[r_["value"] == best_v].sort_values("game_id").head(1), sc).iloc[0]
            tied = int((r_["value"] == best_v).sum()) - 1
            row["All-time high"] = f"{best_v:g} {a_['unit']}"
            row["Set by"] = f"{top['Name']}" + (f" (+{tied}{'+' if tied >= 24 else ''} tied)" if tied else "")
            row["Game"] = f"{top['game_date']} {top['team']} {top['opp']}"
            row["When"] = "Full game" if not top["Started"] else f"{top['Started']} → {top['Ended'] or top['Started']}"
        ac = AC[AC["ach"] == k].groupby("entity_id")["n"].sum()
        if len(ac):
            row["Most medals all-time"] = f"{ent_name(ac.idxmax())} ({int(ac.max()):,})"
        pl_ = AC[(AC["ach"] == k) & (AC["tier"] == 4)].groupby("entity_id")["n"].sum()
        row["Most 💎 all-time"] = f"{ent_name(pl_.idxmax())} ({int(pl_.max()):,})" if len(pl_) else "Unclaimed"
        book.append(row)
    show_table(pd.DataFrame(book), [
        col("Achievement", "Achievement", "strong"), col("All-time high", "All-time high", "wrap"), col("Set by", "Set by", "wrap"),
        col("Game", "Game", "dim"), col("When", "Started → ended", "dim", tip="Quarter and clock when it began and ended, so you can pull up the game and watch it."),
        col("Most medals all-time", "Most medals all-time", "wrap"), col("Most 💎 all-time", "Most 💎 all-time", "wrap")], tight=True)

    if ach == "__all__":
        st.subheader("Biggest single-game hauls")
        st.caption("Most XP in one game, within the sidebar filter. Pick an achievement above to see its all-time top 25.")
        hb = entity_cols(hauls(FKEY, sc).copy(), sc)
        hg = GI.reindex(hb["game_id"].to_numpy())
        hb["Date"] = hg["game_date"].to_numpy()
        hb["Game"] = (hg["away_abbr"] + " @ " + hg["home_abbr"]).to_numpy()
        hb["#"] = range(1, len(hb) + 1)
        show_table(hb, [col("#", "#", "rank"), col("img", "", "img" if sc == "player" else "logo"), col("Name", "Name", "strong"), col("Date", "Date", "dim"),
                        col("Game", "Game", "dim"), col("XP", "XP", "hl"), col("Medals", "Medals", "num"),
                        col("Haul", "Haul", "html", tip="Hover a badge for the medal and its tier.")], max_height=640)
    else:
        a_ = BY_KEY[ach]
        lcol, rcol = st.columns([3, 2])
        with lcol:
            st.subheader(f"{a_['emoji']} Top 25 ever")
            rb = record_rows(REC[REC["ach"] == ach].sort_values(["value", "tier"], ascending=False).head(25), sc)
            rb["#"] = range(1, len(rb) + 1)
            rb["When"] = [("Full game" if not s else f"{s} → {e or s}") for s, e in zip(rb["Started"], rb["Ended"])] if len(rb) else []
            rb["Game"] = rb["game_date"].str[2:] + " " + rb["opp"] if len(rb) else ""
            show_table(rb, [col("#", "#", "rank"), col("Name", "Name", "strong"), col("Game", "Game", "dim"), col("Tier", "Tier"),
                            col("detail", "What happened", "wrap"), col("When", "Started → ended", "dim")], max_height=600)
        with rcol:
            st.subheader("Most all-time")
            ac = AC[AC["ach"] == ach].pivot_table(index="entity_id", columns="tier", values="n", aggfunc="sum", fill_value=0).reindex(columns=[4, 3, 2, 1], fill_value=0)
            ac.columns = ["💎", "🥇", "🥈", "🥉"]
            ac["Medals"] = ac.sum(axis=1)
            ac = entity_cols(ac.reset_index(), sc).sort_values(["Medals", "💎", "🥇"], ascending=False).head(25)
            ac["#"] = range(1, len(ac) + 1)
            show_table(ac, [col("#", "#", "rank"), col("img", "", "img" if sc == "player" else "logo"), col("Name", "Name", "strong"),
                            col("Medals", "Medals", "hl")] + [col(e_, e_, "num") for e_ in ("💎", "🥇", "🥈", "🥉")], max_height=600, tight=True)


# ───────────────────────── PYRAMID ─────────────────────────
with tabs[5]:
    src_pick = st.radio("XP counted from", ["Career (all seasons)", f"Sidebar filter ({season} · {stype})"], horizontal=True, key="py_src",
                        help="Career uses the career ladder. A single season uses the season ladder, which has the same twelve levels at lower XP.")
    career = src_pick.startswith("Career") or season == ALL
    RK = CAREER_RANKS if career else SEASON_RANKS
    if src_pick.startswith("Career"):
        ac_ = C["alltime_counts"]
        pxp = ac_[ac_["scope"] == "player"].groupby("entity_id")["xp"].sum()
        appeared = PLAYERS.index
    else:
        pxp = PXP
        appeared = PLAYERS.index.intersection(PG[PG["played"]]["player_id"].unique())
    pxp = pxp.reindex(appeared, fill_value=0).sort_values(ascending=False).astype(int)  # players with no medals yet are Newbies
    ids, vals = pxp.index.tolist(), pxp.tolist()
    lvls = [rank_idx(v, RK) for v in vals]
    n_at = pd.Series(lvls).value_counts() if lvls else pd.Series(dtype=int)

    st.subheader("The levels")
    st.markdown('<div class="kf-def">Every medal is worth XP (🥉 10 · 🥈 25 · 🥇 50 · 💎 100). Each level takes <b>twice the XP</b> of the one before it, '
                "so the climb from Newbie to GOAT gets steeper at every step. There are two ladders with the same twelve levels: "
                f"<b>career</b> (GOAT at {CAREER_CUTS[-1]:,} XP) and <b>season</b> (GOAT at {SEASON_CUTS[-1]:,} XP). "
                f"Showing the <b>{'career' if career else 'season'}</b> ladder.</div>", unsafe_allow_html=True)
    steps = "".join(
        f'<div class="kf-step" title="{n_} · {rank_range(i, RK)}"><div class="e">{e_}</div><div class="nm">{n_}</div><div class="x">{cut:,}+</div>'
        f'<div class="c">{int(n_at.get(i, 0)):,} player{"" if n_at.get(i, 0) == 1 else "s"}</div><i style="height:{6 + int(1.42 ** i * 2.2)}px"></i></div>'
        for i, (cut, e_, n_) in enumerate(RK))
    st.markdown(f'<div class="kf-ladder">{steps}</div>', unsafe_allow_html=True)

    st.subheader("The pyramid")
    if not ids:
        st.info("Nobody has earned XP in this filter yet.")
    else:
        def face(k: int, top: bool = False) -> str:
            p_, i = ids[k], lvls[k]
            pic = PLAYERS.at[p_, "headshot"] or f"https://a.espncdn.com/i/headshots/nba/players/full/{p_}.png"
            return (f'<div class="kf-pc {"top" if top else ""}"><div class="rk">#{k + 1}</div><img src="{pic}"><div class="nm">{html.escape(PNAME[p_])}</div>'
                    f'<div class="xp">{vals[k]:,} XP</div><div class="lv">{RK[i][1]} {RK[i][2]}</div></div>')

        out, k = [], 0
        for row in range(1, 6):  # 1, 2, 3, 4, 5: photo and name
            members = range(k, min(k + row, len(ids)))
            if len(members):
                out.append(f'<div class="kf-prow">{"".join(face(m, row == 1) for m in members)}</div>')
            k += row
        for row in range(6, 10):  # 6, 7, 8, 9: names only
            members = range(k, min(k + row, len(ids)))
            if len(members):
                out.append('<div class="kf-prow">' + "".join(
                    f'<span class="kf-pn" title="{RK[lvls[m]][2]} · {vals[m]:,} XP"><small>#{m + 1}</small>{html.escape(PNAME[ids[m]])}</span>' for m in members) + "</div>")
            k += row
        # everyone else: one band per level, lists of names first, then head counts
        rest = pd.DataFrame({"id": ids[k:], "lv": lvls[k:]})
        present = sorted(rest["lv"].unique(), reverse=True)
        counting = False
        for j, i in enumerate(present):
            grp = rest[rest["lv"] == i]["id"].tolist()
            counting = counting or len(grp) > 70
            width = 62 + 38 * (j + 1) / len(present)
            head = f'<div class="h">{RK[i][1]} {RK[i][2]}<span>{rank_range(i, RK)}</span></div>'
            if counting:
                inner = f'<div class="cnt">{len(grp):,} player{"" if len(grp) == 1 else "s"}</div>'
            else:
                inner = f'<div class="names">{" · ".join(html.escape(PNAME[p_]) for p_ in grp)}</div>'
            out.append(f'<div class="kf-band" style="width:{width:.0f}%">{head}{inner}</div>')
        st.markdown(f'<div class="kf-pyr">{"".join(out)}</div>', unsafe_allow_html=True)
        st.caption(f"{len(ids):,} players who have appeared in a game. Ranks 1 to 15 get a photo, 16 to 45 a name, and everyone below is grouped by level.")


# ───────────────────────── WIN RATES ─────────────────────────
@st.cache_data(show_spinner="Crunching win rates…", max_entries=64)
def tier_counts(key: tuple, ach: str) -> pd.DataFrame:
    """One row per team-game (team achievements) or player-game (player achievements): medals of each tier earned, and whether the team won."""
    f = filtered(key)
    is_player = BY_KEY[ach]["scope"] == "player"
    ent = "player_id" if is_player else "team_id"
    ev = f["events"]
    ev = ev[(ev["ach"] == ach) & (ev["tier"] > 0)]
    ev = pd.DataFrame({"game_id": ev["game_id"].to_numpy(), "ent": ev[ent].astype(object), "tier": ev["tier"].to_numpy()})
    n = ev.groupby(["game_id", "ent", "tier"]).size().unstack("tier", fill_value=0).reindex(columns=[1, 2, 3, 4], fill_value=0)
    if is_player:
        base = f["player_games"]
        base = base[base["played"]][["game_id", "player_id", "win"]]
    else:
        base = f["team_games"][["game_id", "team_id", "win"]]
    base = pd.DataFrame({"game_id": base["game_id"].to_numpy(), "ent": base[ent].astype(object), "win": base["win"].to_numpy(dtype=bool)})
    out = base.join(n, on=["game_id", "ent"])
    out[[1, 2, 3, 4]] = out[[1, 2, 3, 4]].fillna(0).astype(int)
    return out


@st.cache_data(show_spinner=False, max_entries=12)
def race_table(key: tuple) -> pd.DataFrame:
    f = filtered(key)
    ev = f["events"]
    ev = ev[ev["ach"] == "race_to"]
    race = pd.DataFrame({"game_id": ev["game_id"].to_numpy(), "team_id": ev["team_id"].astype(object), "value": ev["value"].to_numpy()})
    race = race.merge(f["team_games"][["game_id", "team_id", "win"]], on=["game_id", "team_id"])
    rc = race.groupby("value").agg(Games=("win", "size"), Wins=("win", "sum")).reset_index()
    rc["Win %"] = rc["Wins"] / rc["Games"] * 100
    return rc


with tabs[6]:
    f1, f2 = st.columns([1, 3])
    who = f1.radio("Player or team", ["Player", "Team"], horizontal=True, key="wr_scope")
    wsc = who.lower()
    ach = f2.selectbox("Achievement", [a["key"] for a in CATALOG if a["scope"] == wsc], key=f"wr_ach_{wsc}",
                       format_func=lambda k: f"{BY_KEY[k]['emoji']} {BY_KEY[k]['name']}: {BY_KEY[k]['tagline']}")
    a_ = BY_KEY[ach]
    ladder = dict(tier_ladder(a_))
    tc = tier_counts(FKEY, ach)
    unit = "player-games" if wsc == "player" else "team-games"
    subj = "a player" if wsc == "player" else "a team"
    base_wr = tc["win"].mean() * 100
    st.markdown(f'<div class="kf-def">{a_["emoji"]} <b>{a_["name"]}</b>: {html.escape(a_["rule"])}</div>', unsafe_allow_html=True)

    if a_["kind"] in ("tally", "game"):
        st.subheader("How often his team wins at each tier" if wsc == "player" else "How often the team wins at each tier")
        st.caption(f"This one can only be earned once a game, so each game lands in exactly one box. Overall win rate in these {len(tc):,} {unit}: {base_wr:.1f}%.")
        none = tc[tc[[1, 2, 3, 4]].sum(axis=1) == 0]["win"]
        cards = [f'<div class="kf-wr"><div class="t" style="color:{MUTED}">NO MEDAL</div><div class="p" style="color:{MUTED}">'
                 f'{"n/a" if none.empty else f"{none.mean() * 100:.1f}%"}</div><div class="l">Did not earn it</div>'
                 f'<div class="n">{int(none.sum()):,}-{int((~none).sum()):,} in {len(none):,} {unit}</div></div>']
        for t in (1, 2, 3, 4):
            w = tc[tc[t] > 0]["win"]
            pct = "never" if w.empty else f"{w.mean() * 100:.1f}%"
            cards.append(f'<div class="kf-wr" style="border-color:{TIER_COLOR[t]}"><div class="t" style="color:{TIER_COLOR[t]}">{TIER_EMOJI[t]} {TIER_NAMES[t].upper()}</div>'
                         f'<div class="p" style="color:{TIER_COLOR[t]}">{pct}</div><div class="l">{html.escape(ladder.get(t, ""))}</div>'
                         f'<div class="n">{int(w.sum()):,}-{int((~w).sum()):,} in {len(w):,} {unit}</div></div>')
        st.markdown(f'<div class="kf-grid" style="grid-template-columns:repeat(auto-fit,minmax(200px,1fr))">{"".join(cards)}</div>', unsafe_allow_html=True)
        if a_["tiers"] is not None:
            st.caption("Each tier is the exact tier reached: a Gold game is counted under Gold only, not under Bronze and Silver as well.")
    else:
        st.subheader(f"Win % by how many {subj} earns in one game")
        st.caption(f"One chart per tier. The x-axis is how many medals of exactly that tier {subj} earned in the game, from zero to the most ever. "
                   f"Faded bars are fewer than 20 {unit}. Overall win rate: {base_wr:.1f}% (pink line).")
        grid = [st.columns(2), st.columns(2)]
        for t in (1, 2, 3, 4):
            where = grid[(t - 1) // 2][(t - 1) % 2]
            where.markdown(f'<div class="kf-ach" style="color:{TIER_COLOR[t]};font-size:.95rem">{TIER_EMOJI[t]} {TIER_NAMES[t].upper()} '
                           f'<span style="font-family:Rajdhani,sans-serif;color:{MUTED};font-weight:600">· {html.escape(ladder.get(t, ""))}</span></div>',
                           unsafe_allow_html=True)
            top_n = int(tc[t].max())
            if top_n == 0:
                where.markdown(f'<div class="kf-tw"><div class="kf-empty">No {TIER_NAMES[t]} {a_["name"]} in this filter.</div></div>', unsafe_allow_html=True)
                continue
            g = tc.groupby(t)["win"].agg(Games="size", Wins="sum").reindex(range(top_n + 1), fill_value=0).rename_axis("count").reset_index()
            g["Win %"] = np.where(g["Games"] > 0, g["Wins"] / g["Games"].clip(lower=1) * 100, np.nan)
            g["label"] = g["Win %"].map(lambda v: "" if pd.isna(v) else f"{v:.0f}%")
            g["nlab"] = g["Games"].map(lambda v: f"n={v:,}")
            g["solid"] = g["Games"] >= 20
            xs = alt.X("count:O", title=f"{TIER_NAMES[t]} {a_['name']} medals in the game", axis=alt.Axis(labelAngle=0))
            bars = alt.Chart(g).mark_bar(cornerRadiusEnd=4, color=TIER_COLOR[t]).encode(
                x=xs, y=alt.Y("Win %:Q", scale=alt.Scale(domain=[0, 115]), title="Win %", axis=alt.Axis(values=[0, 25, 50, 75, 100])),
                opacity=alt.condition("datum.solid", alt.value(1), alt.value(.35)),
                tooltip=[alt.Tooltip("count:O", title="Medals in the game"), alt.Tooltip("Win %:Q", format=".1f"),
                         alt.Tooltip("Wins:Q", format=","), alt.Tooltip("Games:Q", title=unit.capitalize(), format=",")])
            txt = alt.Chart(g).mark_text(dy=-19, color=INK, fontWeight="bold", fontSize=14).encode(x=xs, y="Win %:Q", text="label:N")
            ntx = alt.Chart(g).mark_text(dy=-6, color=MUTED, fontSize=10).encode(x=xs, y=alt.Y("Win %:Q"), text="nlab:N")
            rule = alt.Chart(pd.DataFrame({"y": [base_wr]})).mark_rule(color=PINK, strokeDash=[4, 4]).encode(y="y:Q")
            where.altair_chart(chart_theme((rule + bars + txt + ntx).properties(height=270)), width="stretch")

    if ach == "first_to":
        st.subheader("The race to N")
        st.caption("How often the first team to reach a score goes on to win.")
        rc = race_table(FKEY)
        for c_, r in zip(st.columns(max(len(rc), 1)), rc.to_dict("records")):
            c_.metric("First points" if r["value"] == 1 else f"First to {int(r['value'])}", f"{r['Win %']:.1f}%",
                      help=f"{int(r['Wins']):,}-{int(r['Games'] - r['Wins']):,} in {int(r['Games']):,} games")


# ───────────────────────── GLOSSARY ─────────────────────────
with tabs[7]:
    st.markdown(
        '<div class="kf-def"><b>Play</b>: ends with a shot attempt, the last free throw of a trip, or a turnover.<br>'
        "<b>Possession</b>: ends with a defensive rebound, a made shot (or made last free throw), a turnover, or the end of a period.<br>"
        "An offensive rebound keeps the <b>possession</b> alive but starts a new <b>play</b>. An and-one is one play. "
        "Technical free throws never start or end a possession.</div>"
        '<div class="kf-def"><b>Tiers</b>: 🥉 Bronze (10 XP) · 🥈 Silver (25 XP) · 🥇 Gold (50 XP) · 💎 Platinum (100 XP). '
        "A streak earns one medal at its full length: a 7-possession Kill Streak is one Gold, not a Bronze plus a Silver plus a Gold. "
        "Streaks carry across quarters but never across games.</div>"
        '<div class="kf-def"><b>Fine print</b>: possessions with no shot, free throw or turnover (dribble-outs) are ignored, and a scoreless '
        "end-of-quarter possession that started with 4 seconds or less on the clock neither extends nor breaks a streak. "
        f"{len(INFO['skipped_games'])} of {INFO['games'] + len(INFO['skipped_games']):,} games have an ESPN feed that does not add up to the final score and are left out.</div>",
        unsafe_allow_html=True)
    n_games = len(GAMES)
    tier_n = C["alltime_counts"].groupby(["ach", "tier"])["n"].sum()
    for scope_, title in (("team", "Team achievements"), ("player", "Player achievements")):
        st.subheader(title)
        cards = []
        for a_ in CATALOG:
            if a_["scope"] != scope_:
                continue
            pills = ""
            for t, lbl in tier_ladder(a_):
                n = int(tier_n.get((a_["key"], t), 0))
                rarity = "Unclaimed: nobody has done it yet" if n == 0 else (f"Once every {n_games / n:.1f} games" if n < n_games else f"{n / n_games:.1f} per game")
                pills += tip(f'<span class="kf-pill t{t}">{TIER_EMOJI[t]} {html.escape(lbl)}</span>',
                             f"<b>{TIER_NAMES[t]} {a_['name']}</b><br>{html.escape(lbl)}<br>Earned {n:,} times in {n_games:,} games<br>{rarity} · {TIER_XP[t]} XP", "left")
            kind = {"streak": "Streak", "moment": "Single moment", "tally": "Game tally", "game": "Whole game"}[a_["kind"]]
            cards.append(
                f'<div class="kf-card"><div class="top"><span class="emo">{a_["emoji"]}</span><div><div class="nm">{a_["name"]}</div>'
                f'<div class="tag">{kind} · {a_["tagline"]}</div></div></div><div class="rule">{html.escape(a_["rule"])}</div>'
                f'<div class="kf-pills" style="flex-direction:column;align-items:flex-start">{pills}</div></div>')
        st.markdown(f'<div class="kf-grid" style="grid-template-columns:repeat(auto-fill,minmax(340px,1fr))">{"".join(cards)}</div>', unsafe_allow_html=True)
    st.caption("Hover any tier pill to see how rare it is across every game in the database.")

st.markdown('<div class="kf-foot">NBA KILLFEED · built by <b>McCadeP8</b> · data: ESPN play-by-play</div>', unsafe_allow_html=True)
