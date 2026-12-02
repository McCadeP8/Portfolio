"""Jazz rolling 3P% (last 100 3PA) vs other 29 teams (each team's last 100, combined) — animated GIF."""
import re
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.animation import FuncAnimation, PillowWriter
from matplotlib import patheffects as pe

ROOT = r"C:\Users\mppac\OneDrive\Documents\GitHub\Portfolio\SBC_Streamlit\data_snapshots"
JAZZ = "26"
WIN = 100
ABBR = {1:"ATL",2:"BOS",3:"NOP",4:"CHI",5:"CLE",6:"DAL",7:"DEN",8:"DET",9:"GSW",10:"HOU",
        11:"IND",12:"LAC",13:"LAL",14:"MIA",15:"MIL",16:"MIN",17:"BKN",18:"NYK",19:"ORL",
        20:"PHI",21:"PHX",22:"POR",23:"SAC",24:"SAS",25:"OKC",26:"UTA",27:"WAS",28:"TOR",
        29:"MEM",30:"CHA"}

# ---------- data ----------
shots = pd.read_parquet(f"{ROOT}/shots/nba_shots_202627.parquet")
p2t = shots.groupby("player_id").nba_team_id.agg(lambda x: x.mode()[0])
game_teams = shots.groupby(["game_id", "home_away"]).nba_team_id.first().unstack()

t = shots[shots.points_attempted == 3].copy()
t["team"] = t.nba_team_id
t["made"] = t.made.astype(int)
def clk(c):
    c = str(c)
    return (int(c.split(":")[0]), float(c.split(":")[1])) if ":" in c else (0, float(c))
t[["mm", "ss"]] = pd.DataFrame(t.clock.map(clk).tolist(), index=t.index)
# elapsed game seconds -> shots across the league ordered by night, then game clock
t["el"] = np.where(t.period <= 4, (t.period - 1) * 720 + 720 - (t.mm * 60 + t.ss),
                   2880 + (t.period - 5) * 300 + 300 - (t.mm * 60 + t.ss))
t["key"] = t.game_date.astype(int) * 1e5 + t.el
t = t.sort_values(["key", "game_id", "sequence_number"]).reset_index(drop=True)

jz = t[t.team == JAZZ].copy().reset_index(drop=True)
pbp = pd.read_parquet(f"{ROOT}/pbp/pbp_stat_events_202627.parquet")
names = pbp.dropna(subset=["player"]).groupby("player_id").player.first()
jz["name"] = jz.player_id.map(names).fillna("Unknown")

jz["j_pct"] = jz.made.rolling(WIN, min_periods=1).mean() * 100
jz["j_n"] = np.minimum(np.arange(1, len(jz) + 1), WIN)
# each other team's own last 100 3PA as of the Jazz shot, summed across all 29
mk = np.zeros(len(jz)); at = np.zeros(len(jz))
for tm, g in t[t.team != JAZZ].groupby("team"):
    cum = np.concatenate([[0], g.made.cumsum().values])
    i = np.searchsorted(g.key.values, jz.key.values, side="right")
    lo = np.maximum(i - WIN, 0)
    mk += cum[i] - cum[lo]; at += i - lo
jz["l_pct"] = mk / np.maximum(at, 1) * 100
op = t[t.game_id.isin(set(jz.game_id)) & (t.team != JAZZ)]
ocum = np.concatenate([[0], op.made.cumsum().values])
i = np.searchsorted(op.key.values, jz.key.values, side="right"); lo = np.maximum(i - WIN, 0)
jz["o_pct"] = (ocum[i] - ocum[lo]) / np.maximum(i - lo, 1) * 100

games = list(dict.fromkeys(jz.game_id))
info = []
for g in games:
    row = game_teams.loc[g]
    home = row["home"] == JAZZ
    opp = int(row["away"] if home else row["home"])
    d = pd.to_datetime(jz.loc[jz.game_id == g, "game_date"].iloc[0])
    info.append(dict(gid=g, opp=ABBR[opp], home=home, date=d))
# overtime gets real width: 5 min on the same 48-min scale
OTW = 5 / 48
x0 = 0
for g in info:
    g["nOT"] = int(max(0, t.loc[t.game_id == g["gid"], "period"].max() - 4))
    g["x0"], g["w"] = x0, 1 + g["nOT"] * OTW
    x0 += g["w"] + 0.12

# x position: each game = 1 unit per 48 regulation min (OT squeezed into small tail)
def xpos(gi, per, mm, ss):
    rem = mm + ss / 60
    if per <= 4:
        el = (per - 1) * 12 + (12 - rem)
    else:
        el = 48 + (per - 5) * 5 + (5 - rem)
    return info[gi]["x0"] + el / 48
jz["gi"] = jz.game_id.map({g: i for i, g in enumerate(games)})
# running score after each Jazz 3PA (ESPN points events, by game clock)
pts = pbp[(pbp.stat == "points") & pbp.game_id.isin(set(jz.game_id))].copy()
def pclock(desc):
    m_ = re.search(r"\((?:(\d)(?:st|nd|rd|th) Quarter|(\d)?(?:st|nd|rd|th)? ?OT), ([\d:.]+)\)\s*$", str(desc))
    if not m_: return np.nan
    per = int(m_.group(1)) if m_.group(1) else 4 + int(m_.group(2) or 1)
    c = m_.group(3); mm_, ss_ = (int(c.split(":")[0]), float(c.split(":")[1])) if ":" in c else (0, float(c))
    rem = mm_ * 60 + ss_
    return (per - 1) * 720 + 720 - rem if per <= 4 else 2880 + (per - 5) * 300 + 300 - rem
pts["el"] = pts.description.map(pclock)
gp2t = shots.groupby(["game_id", "player_id"]).nba_team_id.first()
pts["team"] = [gp2t.get((g, pl), p2t.get(pl)) for g, pl in zip(pts.game_id, pts.player_id)]
pts = pts.dropna(subset=["el"])
def score(row):
    q = pts[(pts.game_id == row.game_id) & (pts.el <= row.el)]
    return int(q.loc[q.team == JAZZ, "value"].sum()), int(q.loc[q.team != JAZZ, "value"].sum())
jz[["uta", "opp"]] = pd.DataFrame([score(r) for r in jz.itertuples()], index=jz.index)
jz["x"] = [xpos(*r) for r in jz[["gi", "period", "mm", "ss"]].itertuples(index=False)]

# ---------- style ----------
PURPLE, BLACK, BLUE, SILVER = "#4E008E", "#000000", "#79A3DC", "#E5E8E6"
BG, PANEL, GRID, TXT, SUB = SILVER, "#F3F5F4", "#C9CECC", BLACK, "#55585f"
JZC, OPC, LGC = PURPLE, BLUE, BLACK
GRN, RED = "#1E9E5A", "#D83A3A"
plt.rcParams.update({"font.family": "DejaVu Sans", "text.color": TXT})

fig = plt.figure(figsize=(16, 9), dpi=100, facecolor=BG)
ax = fig.add_axes([0.055, 0.19, 0.60, 0.57], facecolor=BG)
for s in ax.spines.values(): s.set_visible(False)
ax.tick_params(colors=SUB, length=0, labelsize=13)
ax.yaxis.set_major_formatter(plt.FuncFormatter(lambda v, _: f"{v:.0f}%"))
ymin = min(jz.j_pct[jz.j_n >= 30].min(), jz.l_pct.min(), jz.o_pct[jz.j_n >= 30].min()) - 3
ymax = max(jz.j_pct[jz.j_n >= 30].max(), jz.l_pct.max(), jz.o_pct[jz.j_n >= 30].max()) + 3
ax.set_ylim(ymin, ymax); ax.yaxis.set_major_locator(plt.MultipleLocator(2))
ax.grid(axis="y", color=GRID, lw=1)
ax.set_xticks([])

# game bands + quarter ticks
glabels = []
for i, g in enumerate(info):
    x0 = g["x0"]
    ax.axvspan(x0, x0 + g["w"], color=PANEL, zorder=0)
    for k in range(g["nOT"]):
        xo = x0 + 1 + k * OTW
        ax.axvline(xo, color=PURPLE, lw=1, alpha=0.5, ls=(0, (2, 3)), zorder=0)
        ax.axvspan(xo, xo + OTW, color=BLUE, alpha=0.12, zorder=0)
        ax.text(xo + OTW / 2, ymin + 0.6, "OT" if k == 0 else f"{k+1}OT", ha="center", va="bottom",
                color=PURPLE, fontsize=10, fontweight="bold", clip_on=True)
    for q in range(1, 4):
        ax.axvline(x0 + q / 4, color=GRID, lw=0.8, ls=(0, (2, 3)), zorder=0)
    for q in range(4):
        ax.text(x0 + q / 4 + 0.125, ymin + 0.6,  f"Q{q+1}", ha="center", va="bottom",
                color="#9aa0a0", fontsize=10, fontweight="bold", clip_on=True)
    tag = ("vs " if g["home"] else "@ ") + g["opp"]
    glabels.append((x0 + 0.5, ax.text(x0 + g["w"] / 2, -0.05, f"G{i+1}", transform=ax.get_xaxis_transform(),
            ha="center", va="top", color=TXT, fontsize=17, fontweight="bold")))
    glabels.append((x0 + 0.5, ax.text(x0 + g["w"] / 2, -0.115, f"{tag}  ·  {g['date']:%b %-d}" if False else f"{tag} · {g['date'].strftime('%b')} {g['date'].day}",
            transform=ax.get_xaxis_transform(), ha="center", va="top", color=SUB, fontsize=12)))

warm = jz.j_n < WIN
(lj_w,) = ax.plot([], [], color=JZC, lw=3, alpha=0.35, solid_capstyle="round", zorder=4)
(lj,) = ax.plot([], [], color=JZC, lw=3.6, solid_capstyle="round", zorder=5,
                path_effects=[pe.Stroke(linewidth=8, foreground=JZC, alpha=0.15), pe.Normal()])
(ll,) = ax.plot([], [], color=LGC, lw=2.2, alpha=0.8, solid_capstyle="round", zorder=4)
(lo_,) = ax.plot([], [], color=OPC, lw=3.2, solid_capstyle="round", zorder=4)
do = ax.scatter([], [], s=80, color=OPC, edgecolor=BG, lw=2, zorder=6)
to = ax.text(0, 0, "", color="#3E6FB0", fontsize=15, fontweight="bold", va="center", zorder=8)
dj = ax.scatter([], [], s=110, color=JZC, edgecolor=BG, lw=2, zorder=7)
dl = ax.scatter([], [], s=80, color=LGC, edgecolor=BG, lw=2, zorder=6)
dots = ax.scatter([], [], s=34, zorder=9, edgecolors=BG, linewidths=0.8)
tj = ax.text(0, 0, "", color=JZC, fontsize=17, fontweight="bold", va="center", zorder=8)
tl = ax.text(0, 0, "", color=LGC, fontsize=15, fontweight="bold", va="center", zorder=8)

fig.add_artist(plt.Rectangle((0, 0.985), 1, 0.015, transform=fig.transFigure, color=PURPLE))
fig.add_artist(plt.Rectangle((0, 0.978), 1, 0.007, transform=fig.transFigure, color=BLUE))
logo = plt.imread("logo/utah.png")
fig.add_axes([0.885, 0.845, 0.09, 0.125]).imshow(logo); fig.axes[-1].axis("off")
fig.text(0.055, 0.915, "UTAH JAZZ  3-POINT SHOOTING, LIVE", fontsize=30, fontweight="bold", color=PURPLE)
fig.text(0.875, 0.915, "@McCadeP8", fontsize=26, fontweight="bold", color=BLACK, ha="right", va="center")
fig.text(0.055, 0.875, "Rolling 3P% over each team's most recent attempts, tracked shot by shot",
         fontsize=15, color=SUB)
fig.text(0.055, 0.835, "━  Jazz · last 100 3PA", fontsize=14, color=JZC, fontweight="bold")
fig.text(0.215, 0.835, "━  Jazz opponents · last 100 3PA", fontsize=14, color="#3E6FB0", fontweight="bold")
fig.text(0.455, 0.835, "━  Other 29 teams · last 100 each", fontsize=14, color=LGC, fontweight="bold")
clock = ax.text(0.99, 0.97, "", transform=ax.transAxes, fontsize=16, color="white", ha="right", va="top", fontweight="bold", zorder=10, bbox=dict(boxstyle="round,pad=0.4", fc=PURPLE, ec="none"))
rec = fig.text(0.055, 0.797, "", fontsize=13, color=SUB, va="center")
rec2 = fig.text(0.055, 0.768, "", fontsize=13, color=SUB, va="center")
gap = fig.text(0.975, 0.105, "", fontsize=15.5, ha="right", fontweight="bold")
gap2 = fig.text(0.975, 0.062, "", fontsize=15.5, ha="right", fontweight="bold")
fig.text(0.055, 0.06, "Green / red dots = Jazz makes / misses.  Lines are faded until 100 attempts are banked."
         "\nOpponent shots also count in the league line.  Points = 3P% gap × 3 over the last 100 3PA.", fontsize=11, color=SUB)
fig.text(0.055, 0.025, f"2026-27 regular season · through {info[-1]['date'].strftime('%b')} {info[-1]['date'].day}  ·  Data: ESPN",
         fontsize=11, color=SUB)

VIEW = 2.6
# ---- player table (right) ----
TX0, TX1 = 0.70, 0.975
fig.text(TX0, 0.815, "WHO TOOK THE LAST 100", fontsize=17, fontweight="bold", color=TXT)
fig.text(TX0, 0.783, "Jazz 3PA in the rolling window", fontsize=12, color=SUB)
fig.text(TX0, 0.755, "PLAYER", fontsize=10.5, color=SUB, fontweight="bold")
fig.text(TX1 - 0.075, 0.755, "3PM/A", fontsize=10.5, color=SUB, fontweight="bold", ha="right")
fig.text(TX1, 0.755, "3P%", fontsize=10.5, color=SUB, fontweight="bold", ha="right")
NR = 11; RH = 0.047
rows = []
for i in range(NR):
    y = 0.715 - i * RH
    bg = fig.add_artist(plt.Rectangle((TX0, y - 0.02), TX1 - TX0, 0.04, transform=fig.transFigure,
                                      color=PANEL if i % 2 == 0 else BG, zorder=0))
    ba = fig.add_artist(plt.Rectangle((TX0, y - 0.019), 0, 0.006, transform=fig.transFigure, color="#C9CECC"))
    bm = fig.add_artist(plt.Rectangle((TX0, y - 0.019), 0, 0.006, transform=fig.transFigure, color=JZC))
    nm = fig.text(TX0 + 0.005, y + 0.002, "", fontsize=13, color=TXT, va="center")
    ma = fig.text(TX1 - 0.075, y + 0.002, "", fontsize=13, color=TXT, va="center", ha="right", fontweight="bold")
    pc = fig.text(TX1, y + 0.002, "", fontsize=13, va="center", ha="right", fontweight="bold")
    rows.append((nm, ma, pc, ba, bm))
WY = 0.715 - NR * RH
fig.add_artist(plt.Rectangle((TX0, WY - 0.024), TX1 - TX0, 0.048, transform=fig.transFigure, color=PURPLE))
fig.text(TX0 + 0.008, WY, "WINDOW", fontsize=12, color=SILVER, va="center", fontweight="bold")
tot = fig.text(TX1 - 0.075, WY, "", fontsize=15, color="white", va="center", ha="right", fontweight="bold")
totp = fig.text(TX1 - 0.006, WY, "", fontsize=15, color="white", va="center", ha="right", fontweight="bold")
nsh = fig.text(TX0 + 0.075, WY, "", fontsize=11, color=BLUE, va="center")
def pct_color(p):
    return GRN if p >= 38 else (RED if p < 30 else TXT)
xmax_all = jz.x.iloc[-1]
# fixed 100-second video regardless of season length: 96s of play + 4s hold
# ~8 shots/sec early in the season, capped at 100s once the season is long
HOLD = 4
TOTAL = min(100, max(20, len(jz) / 8 + HOLD))
fps = len(jz) / (TOTAL - HOLD)
frames = list(range(len(jz))) + [len(jz) - 1] * round(HOLD * fps)

def per_lbl(p):
    return f"Q{int(p)}" if p <= 4 else ("OT" if p == 5 else f"{int(p)-4}OT")

def update(k):
    d = jz.iloc[: k + 1]
    w = d[d.j_n < WIN]; f = d[d.j_n >= WIN - 1]
    lj_w.set_data(w.x, w.j_pct); lj.set_data(f.x, f.j_pct); ll.set_data(d.x, d.l_pct)
    r = d.iloc[-1]
    dots.set_offsets(np.c_[d.x, d.j_pct]); dots.set_color(np.where(d.made == 1, GRN, RED))
    win = d.iloc[-WIN:]
    tb = win.groupby("name").made.agg(["sum", "count"]).sort_values(["count", "sum"], ascending=False)
    mx = tb["count"].max()
    for i, (nm, ma, pc, ba, bm) in enumerate(rows):
        if i < len(tb):
            n, (m_, a_) = tb.index[i], tb.iloc[i]
            p_ = m_ / a_ * 100
            nm.set_text(n); ma.set_text(f"{m_}/{a_}"); pc.set_text(f"{p_:.1f}%"); pc.set_color(pct_color(p_) if a_ >= 5 else SUB)
            w_ = (TX1 - TX0 - 0.13) * a_ / mx
            ba.set_width(w_); bm.set_width(w_ * m_ / a_); ba.set_visible(True); bm.set_visible(True)
        else:
            nm.set_text(""); ma.set_text(""); pc.set_text(""); ba.set_visible(False); bm.set_visible(False)
    tot.set_text(f"{win.made.sum()}/{len(win)}"); totp.set_text(f"{win.made.mean() * 100:.0f}%")
    nsh.set_text(f"{len(tb)} shooters")
    lo_.set_data(d.x, d.o_pct); lo_.set_alpha(1.0 if r.j_n >= WIN else 0.45)
    dj.set_offsets([[r.x, r.j_pct]]); dl.set_offsets([[r.x, r.l_pct]]); do.set_offsets([[r.x, r.o_pct]])
    labs = sorted([(r.j_pct, tj), (r.o_pct, to), (r.l_pct, tl)], key=lambda z: z[0])
    gapmin = (ymax - ymin) * 0.06; ys = [labs[0][0]]
    for v, _ in labs[1:]: ys.append(max(v, ys[-1] + gapmin))
    shift = (ys[-1] - labs[-1][0]) / 2 if ys[-1] > labs[-1][0] else 0
    for (v, tx), yy in zip(labs, ys):
        tx.set_position((r.x + 0.04, yy - shift)); tx.set_text(f"{v:.1f}%")
    right = max(VIEW, r.x + 0.55); right = min(right, xmax_all + 0.42)
    ax.set_xlim(right - VIEW, right)
    for gx, gt in glabels: gt.set_visible(right - VIEW + 0.25 < gx < right - 0.1)
    g = info[int(r.gi)]
    clock.set_text(f"G{int(r.gi)+1} {'vs' if g['home'] else '@'} {g['opp']}  ·  {per_lbl(r.period)}  {int(r.mm)}:{int(r.ss):02d}  ·  UTA {r.uta}–{r.opp} {g['opp']}")
    gm = d[d.gi == r.gi]
    def line(tag, gm_, ss_):
        pct = lambda m, a: f"{m}/{a} ({m / a * 100 if a else 0:.1f}%)"
        return f"{tag}   This game: {pct(gm_.made.sum(), len(gm_))} from three   ·   Season: {pct(ss_.made.sum(), len(ss_))} from three"
    os_ = op[op.key <= r.key]
    rec.set_text(line("UTA", gm, d)); rec2.set_text(line("OPP", os_[os_.game_id == g["gid"]], os_))
    diff = r.j_pct - r.l_pct
    for txt, dv, who in [(gap, diff, "league average"), (gap2, r.j_pct - r.o_pct, "opponents")]:
        txt.set_text(f"Jazz {abs(dv) * 3:.1f} points {'above' if dv >= 0 else 'below'} {who}")
        txt.set_color(GRN if dv >= 0 else RED)
    return []

anim = FuncAnimation(fig, update, frames=frames, blit=False)
import imageio_ffmpeg
from matplotlib.animation import FFMpegWriter
plt.rcParams["animation.ffmpeg_path"] = imageio_ffmpeg.get_ffmpeg_exe()
anim.save("jazz_rolling_3p.mp4", dpi=100, savefig_kwargs={"facecolor": BG},
          writer=FFMpegWriter(fps=fps, codec="libx264", bitrate=4000,
                              extra_args=["-pix_fmt", "yuv420p", "-r", "30"]))
update(len(jz) - 1); fig.savefig("jazz_rolling_3p_final.png", dpi=100, facecolor=BG)
print(len(jz), "Jazz 3PA;", len(frames), "frames")
