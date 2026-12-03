"""Jay Hill defenses vs every FBS team, 2023-2026 (first 12 regular-season games).

Reads games.csv from fetch_games.py. Run from this folder: python jay_hill_scatter.py
"""
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
import matplotlib.patheffects as pe

# ---- data -------------------------------------------------------------
g = pd.read_csv("games.csv", parse_dates=["date"])
g = g[g.fbs & ~g.conf_champ].sort_values("date")
g = g.groupby(["season", "team"]).head(12)          # first 12 regular-season games
g["win"] = g.pf > g.pa
t = (g.groupby(["season", "team"])
       .agg(gp=("pa", "size"), ppg=("pa", "mean"), w=("win", "sum"))
       .reset_index())
t["wp"] = t.w / t.gp
t["rank"] = t.groupby("season").ppg.rank(method="min").astype(int)
t["n"] = t.groupby("season").team.transform("size")
fit = np.polyfit(t.wp, t.ppg, 1)

HL = [  # season, team, label, fill, edge
    (2023, "BYU", "BYU '23", "#002E5D", "#FFFFFF"),
    (2024, "BYU", "BYU '24", "#0062B8", "#FFFFFF"),
    (2025, "BYU", "BYU '25", "#002E5D", "#FFFFFF"),
    (2026, "Michigan", "MICHIGAN '26", "#FFCB05", "#00274C"),
]
hl = {s: t[(t.season == s) & (t.team == n)].iloc[0] for s, n, *_ in HL}
for s, n, *_ in HL:
    r = hl[s]
    print(f"{s} {n}: {r.w:.0f}-{r.gp - r.w:.0f}, {r.ppg:.1f} PPG allowed, #{r['rank']} of {r.n}")

# ---- style ------------------------------------------------------------
BG, PANEL, TXT, SUB, GRID, BORDER = "#0D1117", "#1C1F26", "#F0F3F5", "#8B98A9", "#2D3748", "#3E92CC"
MAIZE, MBLUE = "#FFCB05", "#00274C"
plt.rcParams.update({"font.family": ["Barlow Semi Condensed", "Segoe UI", "DejaVu Sans"],
                     "text.color": TXT})

fig = plt.figure(figsize=(16, 9), dpi=120, facecolor=BG)
ax = fig.add_axes([0.065, 0.11, 0.905, 0.63], facecolor=PANEL)

rng = np.random.default_rng(7)
others = t.drop([hl[s].name for s in hl])
jx = others.wp + rng.uniform(-0.032, 0.032, len(others))
ax.scatter(jx, others.ppg, s=46, c="#7A8494", alpha=0.42, lw=0, zorder=2)

# typical defense for a given record
xs = np.linspace(-0.04, 1.04, 50)
ax.plot(xs, np.polyval(fit, xs), color=SUB, lw=1.3, ls=(0, (5, 4)), alpha=0.7, zorder=1)


# Jay Hill trail
pts = [(hl[s].wp, hl[s].ppg) for s, *_ in HL]
for (x0, y0), (x1, y1) in zip(pts[:-1], pts[1:]):
    ax.annotate("", xy=(x1, y1), xytext=(x0, y0), zorder=3,
                arrowprops=dict(arrowstyle="-|>", color=BORDER, lw=2, alpha=0.75,
                                shrinkA=13, shrinkB=13, connectionstyle="arc3,rad=0.22",
                                mutation_scale=16))

for s, n, lab, fill, edge in HL:
    r = hl[s]
    ax.scatter(r.wp, r.ppg, s=340, c=fill, edgecolors=edge, lw=2.6, zorder=5)
    if n == "Michigan":
        ax.scatter(r.wp, r.ppg, s=560, facecolors="none", edgecolors=MAIZE, lw=1.4, zorder=4, alpha=0.6)

# labels
def callout(s, text, detail, xy_text, color, ha="left"):
    r = hl[s]
    box = dict(boxstyle="round,pad=0.25", fc=PANEL, ec="none", alpha=0.88)
    ax.annotate("", xy=(r.wp, r.ppg), xytext=(xy_text[0], xy_text[1] - 0.2), zorder=4,
                arrowprops=dict(arrowstyle="-", color=color, lw=1.2, alpha=0.85, shrinkA=0, shrinkB=12))
    ax.text(*xy_text, text, ha=ha, va="bottom", fontsize=18, fontweight="bold", color=color, zorder=6, bbox=box)
    ax.text(xy_text[0], xy_text[1] + 0.55, detail, ha=ha, va="top", fontsize=13, color=TXT, zorder=6,
            linespacing=1.35, bbox=box)

def line(s):
    r = hl[s]
    return f"{r.w:.0f}-{r.gp - r.w:.0f}  ·  {r.ppg:.1f} PPG allowed  ·  #{r['rank']} of {r.n}"

BYU_LBL = "#6FB1FC"
callout(2023, "BYU 2023  ·  Hill's first year", line(2023), (0.40, 37.6), BYU_LBL, ha="center")
callout(2024, "BYU 2024", line(2024), (0.80, 31.8), BYU_LBL, ha="center")
callout(2025, "BYU 2025", line(2025), (0.80, 8.6), BYU_LBL, ha="center")
callout(2026, "MICHIGAN 2026", line(2026) + f"\n{np.polyval(fit, hl[2026].wp) - hl[2026].ppg:.1f} pts/game better than a typical 6-6 team",
        (0.27, 10.6), MAIZE, ha="center")

# axes
ax.set_xlim(-0.05, 1.05)
ax.set_ylim(np.ceil(t.ppg.max()) + 1.5, 5)        # inverted: better defense is higher
ax.set_xticks(np.arange(0, 1.01, 2 / 12))
ax.set_xticklabels([f"{w}-{12 - w}" for w in range(0, 13, 2)])
ax.set_yticks(range(10, 51, 5))
ax.tick_params(colors=TXT, labelsize=13, length=0, pad=7)
ax.grid(color=GRID, lw=0.7)
ax.set_axisbelow(True)
fig.canvas.draw()
(x0, y0), (x1, y1) = ax.transData.transform([(0, np.polyval(fit, 0)), (1, np.polyval(fit, 1))])
ax.text(0.02, np.polyval(fit, 0.02) + 0.7, "Typical defense for that record", color=SUB, fontsize=12.5,
        rotation=np.degrees(np.arctan2(y1 - y0, x1 - x0)), rotation_mode="anchor", va="top")
for sp in ax.spines.values():
    sp.set_color(BORDER); sp.set_linewidth(1.2)
ax.set_xlabel("Record over first 12 regular-season games  (horizontal jitter added)", fontsize=15, color=SUB, labelpad=9)
ax.set_ylabel("Points allowed per game  (better ↑)", fontsize=15, color=SUB, labelpad=9)

# header / footer
fig.text(0.065, 0.91, "THE JAY HILL EFFECT", fontsize=40, fontweight="bold", color=TXT)
fig.text(0.97, 0.915, "@McCadeP8", fontsize=22, fontweight="bold", color=BORDER, ha="right")
fig.text(0.065, 0.872, f"Points allowed per game vs. record, every FBS team, 2023–2026 ({len(t)} team-seasons)."
         "\nBYU's scoring defense went from 99th to 14th in two years. In year one at Michigan: top 30 on a .500 team.",
         fontsize=15, color=SUB, va="top", linespacing=1.5)
fig.text(0.065, 0.785, "●", fontsize=17, color="#0062B8", va="center")
fig.text(0.078, 0.785, "BYU  (Hill as DC)", fontsize=14, color=TXT, va="center", fontweight="bold")
fig.text(0.19, 0.785, "●", fontsize=17, color=MAIZE, va="center")
fig.text(0.203, 0.785, "Michigan  (Hill as DC)", fontsize=14, color=TXT, va="center", fontweight="bold")
fig.text(0.34, 0.785, "●", fontsize=17, color="#7A8494", va="center")
fig.text(0.353, 0.785, "Every other FBS team-season", fontsize=14, color=TXT, va="center")
fig.text(0.065, 0.018, "Data: ESPN.  First 12 regular-season games for each FBS team (conference title games excluded); FCS opponents count.  "
         "Rank = points allowed per game among FBS teams that season.", fontsize=11, color=SUB)

fig.savefig("jay_hill_scatter.png", facecolor=BG, dpi=120)
print("saved jay_hill_scatter.png")
