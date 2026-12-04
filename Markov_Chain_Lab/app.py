"""Markov Chain Lab: an animated, hands-on intro to Markov chains, with a football-drive use case."""
from __future__ import annotations

import json
from pathlib import Path

import altair as alt
import numpy as np
import pandas as pd
import streamlit as st
import streamlit.components.v1 as components

import football as fb
import markov as mk

st.set_page_config(page_title="Markov Chain Lab", page_icon="🔗", layout="wide")

# ---------------------------------------------------------------- branding
BG, PANEL, BORDER, TEXT, LIGHTER, LIGHT, MEDIUM, GRID = ("#0D1117", "#1C1F26", "#3E92CC", "#F0F3F5", "#C3DDFD",
                                                          "#6FB1FC", "#326DA8", "#2D3748")
PALETTE = ["#6FB1FC", "#F94144", "#43AA8B", "#B388EB", "#F3722C", "#C3DDFD", "#577590", "#E76F51"]  # gold is reserved for the lead walker
FONT = "Barlow Semi Condensed"

st.markdown(f"""
<style>
@import url('https://fonts.googleapis.com/css2?family=Barlow+Semi+Condensed:wght@300;400;600;700&display=swap');
html, body, [class*="css"], .stMarkdown, .stTabs, button, input, textarea, select {{ font-family: '{FONT}', sans-serif !important; }}
h1 {{ text-align:center; border-bottom:3px solid {BORDER}; padding-bottom:.3em; }}
h2 {{ color:{LIGHT} !important; }}
h3 {{ color:{LIGHTER} !important; }}
.stTabs [data-baseweb="tab"] {{ font-size:1.05rem; font-weight:600; }}
div[data-testid="stMetric"] {{ background:{PANEL}; border:1px solid {BORDER}; border-radius:8px; padding:10px 14px; }}
div[data-testid="stMetricValue"] {{ color:{LIGHTER}; }}
.pill {{ display:inline-block; padding:2px 10px; border-radius:12px; margin:2px 4px 2px 0; font-weight:600; font-size:.95rem; }}
.yes {{ background:rgba(67,170,139,.18); border:1px solid #43AA8B; color:#9be3c9; }}
.no  {{ background:rgba(249,65,68,.12); border:1px solid #F94144; color:#ffb0b1; }}
.card {{ background:{PANEL}; border:1px solid {BORDER}; border-radius:8px; padding:14px 18px; margin-bottom:10px; }}
blockquote {{ border-left:4px solid {BORDER}; color:{LIGHTER}; }}
</style>""", unsafe_allow_html=True)


def brand_theme():
    axis = {"domainColor": BORDER, "tickColor": BORDER, "gridColor": GRID, "labelColor": TEXT, "titleColor": TEXT,
            "labelFont": FONT, "titleFont": FONT, "labelFontSize": 13, "titleFontSize": 15}
    return {"config": {"background": BG, "view": {"fill": PANEL, "stroke": BORDER},
                       "axis": axis, "legend": {"labelColor": TEXT, "titleColor": TEXT, "labelFont": FONT,
                                                "titleFont": FONT, "labelFontSize": 13, "titleFontSize": 14},
                       "title": {"color": LIGHTER, "font": FONT, "fontSize": 18},
                       "header": {"labelColor": TEXT, "titleColor": TEXT, "labelFont": FONT}}}


if hasattr(alt, "theme"):            # Altair >= 5.5
    alt.theme.register("mccadep8", enable=True)(brand_theme)
else:
    alt.themes.register("mccadep8", brand_theme)
    alt.themes.enable("mccadep8")

VIZ_TEMPLATE = (Path(__file__).parent / "chain_viz.html").read_text(encoding="utf-8")


def circle_layout(n: int) -> list[tuple[float, float]]:
    if n == 1:
        return [(0.5, 0.5)]
    ang = -np.pi / 2 + 2 * np.pi * np.arange(n) / n
    return [(0.5 + 0.42 * np.cos(a), 0.5 + 0.46 * np.sin(a)) for a in ang]


def chain_viz(names, P, start, longrun, pos, *, height=440, walkers=150, colors=None, **opts):
    """Render the animated canvas component."""
    data = {"states": [{"name": nm, "x": float(x), "y": float(y), "color": (colors or PALETTE)[i % len(colors or PALETTE)]}
                       for i, (nm, (x, y)) in enumerate(zip(names, pos))],
            "P": np.round(P, 6).tolist(), "start": [float(v) for v in start], "longrun": [float(v) for v in longrun],
            "height": height, "walkers": walkers, **opts}
    html = VIZ_TEMPLATE.replace("__DATA__", json.dumps(data))   # our own template + numeric data, never user HTML
    if hasattr(st, "iframe"):          # Streamlit >= 1.5x replaces components.html with st.iframe
        st.iframe(html, height=height + 90)
    else:
        components.html(html, height=height + 90, scrolling=False)


# ---------------------------------------------------------------- presets
PRESETS = {
    "☀️ Weather (the classic)": dict(
        names=["Sunny", "Cloudy", "Rainy"],
        P=[[0.70, 0.20, 0.10], [0.30, 0.40, 0.30], [0.20, 0.40, 0.40]],
        blurb="Tomorrow's weather depends only on today's. Every state can reach every other and the chain "
              "doesn't cycle, so it forgets where it started and settles into one long-run mix."),
    "🔁 Ping-pong (periodic)": dict(
        names=["Left", "Middle", "Right"],
        P=[[0, 1, 0], [0.5, 0, 0.5], [0, 1, 0]],
        blurb="The walker must alternate: Middle on even steps, an edge on odd steps. A stationary distribution "
              "exists, but the step-by-step probabilities never settle: they flip back and forth forever."),
    "🏝️ Two islands (reducible)": dict(
        names=["Ferry", "Isle A1", "Isle A2", "Isle B1", "Isle B2"],
        P=[[0.2, 0.3, 0.1, 0.25, 0.15],
           [0, 0.6, 0.4, 0, 0], [0, 0.5, 0.5, 0, 0],
           [0, 0, 0, 0.3, 0.7], [0, 0, 0, 0.8, 0.2]],
        pos=[(0.5, 0.5), (0.1, 0.15), (0.1, 0.85), (0.9, 0.15), (0.9, 0.85)],
        blurb="Once you leave the Ferry you are stuck on whichever island you landed on. The chain has two "
              "closed classes, so the long run depends on where you start and there's no single answer."),
    "💰 Gambler's ruin ($0 → $5)": dict(
        names=["$0", "$1", "$2", "$3", "$4", "$5"],
        P=[[1, 0, 0, 0, 0, 0], [0.55, 0, 0.45, 0, 0, 0], [0, 0.55, 0, 0.45, 0, 0],
           [0, 0, 0.55, 0, 0.45, 0], [0, 0, 0, 0.55, 0, 0.45], [0, 0, 0, 0, 0, 1]],
        pos=[(i / 5, 0.55) for i in range(6)], curve=0.32, loop="up", start="$2",
        blurb="Bet $1 a hand at a 45% win rate until you're broke ($0) or hit $5. Both ends are absorbing: "
              "once there you never leave. Questions become 'where does it end?' and 'how long does it take?'."),
    "✏️ Build your own": None,
}

# ---------------------------------------------------------------- sidebar
with st.sidebar:
    st.header("🔗 Your chain")
    preset_name = st.selectbox("Pick a chain", list(PRESETS))
    preset = PRESETS[preset_name]
    if preset is None:
        raw = st.text_input("State names (comma separated, 2–8)", "Home, Gym, Office, Coffee")
        names = [s.strip() for s in raw.split(",") if s.strip()][:8]
        if len(names) < 2:
            names = ["A", "B"]
        names = list(dict.fromkeys(names))   # de-duplicate, keep order
        k = len(names)
        base = np.full((k, k), 0.5 / (k - 1))
        np.fill_diagonal(base, 0.5)
        preset = dict(names=names, P=base.tolist(),
                      blurb="Your own chain. Edit the matrix below: each row is 'where do I go next from here?'.")
    names = preset["names"]
    n = len(names)
    start_opts = ["Spread evenly"] + names
    start_choice = st.selectbox("Everyone starts in", start_opts,
                                index=start_opts.index(preset.get("start", names[0])))
    pi0 = np.full(n, 1 / n) if start_choice == "Spread evenly" else np.eye(n)[names.index(start_choice)]
    st.caption("The animation drops a crowd of walkers here and lets each one roll the dice independently.")
    st.divider()
    st.markdown("**How to read the animation**\n\n"
                "- Circles are **states**, arrows are **transitions** (thicker = likelier).\n"
                "- The **gold walker** is one random path; the small dots are a crowd doing the same thing.\n"
                "- Double-ringed circles are **absorbing**: once in, never out.")

st.title("🔗 Markov Chain Lab")
st.markdown(f"<p style='text-align:center;color:{LIGHT};font-size:1.15rem;margin-top:-.4rem'>"
            "Where you go next depends only on where you are now. Watch what that one rule does over time.</p>",
            unsafe_allow_html=True)

tab_learn, tab_sim, tab_long, tab_props, tab_fb = st.tabs(
    ["📘 Start here", "🎲 Simulate", "📈 The long run", "🔬 Properties", "🏈 Deep dive: a football possession"])

# ---------------------------------------------------------------- matrix editor (in Simulate tab, used everywhere)
with tab_sim:
    st.markdown(f"<div class='card'><b style='color:{LIGHTER}'>{preset_name}</b> &nbsp; {preset['blurb']}</div>",
                unsafe_allow_html=True)
    with st.expander("✏️ Edit the transition matrix (row = from, column = to)", expanded=preset_name.startswith("✏️")):
        df0 = pd.DataFrame(preset["P"], index=names, columns=names)
        edited = st.data_editor(
            df0, key=f"P::{preset_name}::{'|'.join(names)}", width="stretch",
            column_config={c: st.column_config.NumberColumn(c, min_value=0.0, max_value=1.0, step=0.01, format="%.2f")
                           for c in names})
        row_sums = edited.fillna(0).to_numpy().sum(axis=1)
        if np.any(np.abs(row_sums - 1) > 1e-6):
            st.info("Some rows didn't add up to 1, so they were rescaled (a row of all zeros becomes a self-loop). "
                    "Row sums you entered: " + ", ".join(f"{nm} {s:.2f}" for nm, s in zip(names, row_sums)))

P = mk.normalize(edited.to_numpy())
rep = mk.analyze(P)
lr = mk.long_run(pi0, P)
pos = preset.get("pos") or circle_layout(n)

# ---------------------------------------------------------------- Start here
with tab_learn:
    c1, c2 = st.columns([1.05, 1])
    with c1:
        st.subheader("A Markov chain in one sentence")
        st.markdown("""
> **The future depends on the present, not the past.**

A Markov chain is a system that hops between a set of **states** (sunny/cloudy/rainy, field position,
your bankroll) at each tick of a clock. The chance of where it goes next is fixed by **where it is right now**, and
nothing about how it got there matters. That's the *Markov property* (aka memorylessness):
""")
        st.latex(r"P(X_{t+1}=j \mid X_t=i,\,X_{t-1},\dots,X_0) \;=\; P(X_{t+1}=j \mid X_t=i) \;=\; P_{ij}")
        st.markdown("""
All of those probabilities go in one table, the **transition matrix** $P$. Row $i$ is "if I'm in $i$, where do I
go next?", so **every row adds up to 1**.

**The one trick that makes everything work.** If $\\pi_t$ is a row vector of probabilities for where you are at time
$t$, then one step later
""")
        st.latex(r"\pi_{t+1} = \pi_t P \qquad\Longrightarrow\qquad \pi_t = \pi_0 P^t")
        st.markdown("""
So "where will I be in 50 steps?" is just a matrix raised to the 50th power. In the **The long run** tab you can
watch the rows of $P^t$ become identical, which is the chain forgetting where it started.
""")
    with c2:
        st.subheader("What to look for")
        st.markdown(f"""
<div class='card'><b style='color:{LIGHTER}'>🎯 Stationary distribution</b><br>
A mix π that doesn't change when you take a step: <b>πP = π</b>. If you start there, you stay there
(on average). It's also the share of time a single walker spends in each state over a very long run.</div>

<div class='card'><b style='color:{LIGHTER}'>🔗 Irreducible</b><br>
Every state can eventually reach every other state. Otherwise the chain splits into "islands".</div>

<div class='card'><b style='color:{LIGHTER}'>⏱️ Aperiodic</b><br>
The chain isn't locked into a rhythm (like "even steps here, odd steps there").</div>

<div class='card'><b style='color:{LIGHTER}'>⭐ The big theorem</b><br>
If a finite chain is <b>irreducible and aperiodic</b> (<i>ergodic</i>), then no matter where you start,
<b>π₀Pᵗ → π</b>. One unique ending state, and you always get there.</div>

<div class='card'><b style='color:{LIGHTER}'>🕳️ Absorbing states</b><br>
States you can never leave (Pᵢᵢ = 1). Then the questions change to "which one do I end in?"
and "how long does it take?", answered by the <i>fundamental matrix</i> N = (I − Q)⁻¹.</div>
""", unsafe_allow_html=True)
        st.markdown("**Suggested tour:** go through the presets in the sidebar in order. Each one breaks a different "
                    "property, so you can see what each condition is for. Then see a real use in the 🏈 tab.")

# ---------------------------------------------------------------- Simulate
with tab_sim:
    chain_viz(names, P, pi0, lr, pos, curve=preset.get("curve", 0.17), loop=preset.get("loop"),
              height=440 if n <= 5 else 480)
    st.caption("Press ▶ Play. Early on the crowd moves as one clump; give it time and the bars line up with the "
               "dashed gold long-run marks (unless the chain is periodic or absorbing, where something more interesting "
               "happens). The white tick is the exact probability $\\pi_0 P^t$; the bar is what the random crowd "
               "actually did, so the two match better with more walkers.")

# ---------------------------------------------------------------- Long run
with tab_long:
    T = st.slider("Steps to look ahead", 5, 100, 30)
    traj = mk.evolve(pi0, P, T)
    long_df = (pd.DataFrame(traj, columns=names).assign(step=range(T + 1))
               .melt("step", var_name="state", value_name="probability"))
    color = alt.Color("state:N", scale=alt.Scale(domain=names, range=PALETTE[:n]), sort=names, title="State")
    lines = alt.Chart(long_df).mark_line(point=alt.OverlayMarkDef(size=28), strokeWidth=2.5).encode(
        x=alt.X("step:Q", title="Step t"), y=alt.Y("probability:Q", title="P(Xₜ = state)", scale=alt.Scale(domain=[0, 1])),
        color=color, tooltip=["step", "state", alt.Tooltip("probability:Q", format=".3f")])
    rules = alt.Chart(pd.DataFrame({"state": names, "lr": lr})).mark_rule(strokeDash=[6, 4], strokeWidth=1.5).encode(
        y="lr:Q", color=alt.Color("state:N", scale=alt.Scale(domain=names, range=PALETTE[:n]), legend=None))

    c1, c2 = st.columns([1.5, 1])
    with c1:
        st.subheader("Exact probabilities over time:  π₀ Pᵗ")
        st.altair_chart((lines + rules).properties(height=360), width="stretch")
        st.caption("Dashed lines are the long-run share for each state from this start.")
    with c2:
        st.subheader("Where it ends up")
        mt = mk.mixing_time(pi0, P)
        m1, m2 = st.columns(2)
        m1.metric("Steps to within 1%", "never settles" if mt is None else f"{mt}",
                  help="Mixing time: first step where total-variation distance to the long run is under 0.01.")
        m2.metric("Unique ending?", "Yes" if rep.ergodic or (rep.is_absorbing_chain and len(rep.absorbing_states) == 1)
                  else "Depends on start" if len(rep.class_stationary) > 1 else "Yes, but it oscillates")
        lr_df = pd.DataFrame({"state": names, "share": lr})
        bar = alt.Chart(lr_df).mark_bar(cornerRadiusEnd=4).encode(
            y=alt.Y("state:N", sort=names, title=None), x=alt.X("share:Q", title="Long-run share", axis=alt.Axis(format="%")),
            color=alt.Color("state:N", scale=alt.Scale(domain=names, range=PALETTE[:n]), legend=None),
            tooltip=["state", alt.Tooltip("share:Q", format=".1%")])
        text = bar.mark_text(align="left", dx=4, color=TEXT, font=FONT, fontSize=14).encode(text=alt.Text("share:Q", format=".1%"))
        st.altair_chart((bar + text).properties(height=40 * n + 30), width="stretch")
        if mt is None:
            st.warning("This chain is periodic: π₀Pᵗ keeps oscillating. The bars show the *average* share of time.")

    st.subheader("Matrix powers:  watch Pᵗ forget the starting row")
    step_n = st.select_slider("Power t", options=[1, 2, 3, 4, 5, 6, 8, 10, 15, 20, 30, 50, 100], value=1)
    Pn = np.linalg.matrix_power(P, step_n)
    hm = pd.DataFrame(Pn, index=names, columns=names).reset_index(names="from").melt("from", var_name="to", value_name="p")
    base = alt.Chart(hm).encode(x=alt.X("to:N", sort=names, title=f"to (after {step_n} step{'s' * (step_n > 1)})",
                                        axis=alt.Axis(labelAngle=0, orient="top")),
                                y=alt.Y("from:N", sort=names, title="from"))
    heat = base.mark_rect(stroke=BG, strokeWidth=2).encode(
        color=alt.Color("p:Q", scale=alt.Scale(domain=[0, 1], range=[PANEL, LIGHT]), legend=None),
        tooltip=["from", "to", alt.Tooltip("p:Q", format=".3f")])
    labels = base.mark_text(font=FONT, fontSize=15, fontWeight=600).encode(
        text=alt.Text("p:Q", format=".2f"),
        color=alt.condition(alt.datum.p > 0.55, alt.value(BG), alt.value(TEXT)))
    c1, c2 = st.columns([1.4, 1])
    c1.altair_chart((heat + labels).properties(height=46 * n + 40), width="stretch")
    spread = float((Pn.max(axis=0) - Pn.min(axis=0)).max())
    c2.markdown(f"""
<div class='card'>Entry (i, j) of Pᵗ is the chance of being in <i>j</i> exactly <i>t</i> steps after starting in <i>i</i>.
<br><br>When every <b>row looks the same</b>, the starting state no longer matters: each row <i>is</i> the
stationary distribution.<br><br>
Biggest difference between rows right now: <b style='color:{LIGHTER}'>{spread:.3f}</b></div>""",
                unsafe_allow_html=True)

# ---------------------------------------------------------------- Properties
with tab_props:
    def pill(ok, label):
        return f"<span class='pill {'yes' if ok else 'no'}'>{'✓' if ok else '✗'} {label}</span>"

    st.subheader("Diagnosis")
    st.markdown(
        pill(rep.irreducible, "Irreducible") + pill(rep.aperiodic, "Aperiodic") + pill(rep.ergodic, "Ergodic")
        + pill(bool(rep.absorbing_states), "Has absorbing states")
        + (pill(rep.reversible, "Reversible (detailed balance)") if rep.reversible is not None else ""),
        unsafe_allow_html=True)
    if rep.ergodic:
        verdict = "Irreducible + aperiodic ⇒ one stationary distribution, and every start converges to it."
    elif rep.irreducible:
        verdict = (f"Irreducible but periodic (period {rep.periods[0]}): one stationary distribution exists and it is "
                   "the long-run share of time, but πₜ cycles instead of converging.")
    elif rep.is_absorbing_chain:
        verdict = "Absorbing chain: every walker eventually gets stuck in an absorbing state. See the analysis below."
    else:
        verdict = (f"Reducible: {sum(rep.closed)} closed classes, each with its own stationary distribution. "
                   "Where you end up depends on where you start.")
    st.markdown(f"<div class='card'>{verdict}</div>", unsafe_allow_html=True)

    c1, c2 = st.columns([1.2, 1])
    with c1:
        st.markdown("#### Communicating classes")
        cls_df = pd.DataFrame({
            "States": [", ".join(names[i] for i in c) for c in rep.classes],
            "Type": ["Recurrent (closed)" if cl else "Transient (leaks out)" for cl in rep.closed],
            "Period": rep.periods})
        st.dataframe(cls_df, hide_index=True, width="stretch")
        st.caption("A class is a group of states that can all reach each other. Closed classes trap you forever "
                   "(recurrent); open ones you'll eventually leave for good (transient).")
    with c2:
        st.markdown("#### Stationary distribution  (πP = π)")
        if rep.stationary is not None:
            st.dataframe(pd.DataFrame({"State": names, "π": rep.stationary.round(4),
                                       "Mean return time  (1/π)": np.where(rep.stationary > 1e-12,
                                                                          1 / np.maximum(rep.stationary, 1e-12), np.inf).round(2)}),
                         hide_index=True, width="stretch")
            st.caption("Mean return time: leave a state, and on average you come back after 1/π steps (Kac's lemma).")
        else:
            for c, pi in rep.class_stationary:
                st.markdown(f"**Closed class {{{', '.join(names[i] for i in c)}}}**  →  "
                            + ", ".join(f"{names[i]} {pi[i]:.3f}" for i in c))
            st.caption("Each closed class has its own stationary distribution; any blend of them is stationary too.")

    st.markdown("#### Expected time to reach a state (hitting time)")
    target = st.selectbox("Target", names, index=n - 1)
    h = mk.hitting_times(P, names.index(target))
    hit_df = pd.DataFrame({"From": names, "steps": h}).query("From != @target")
    finite = hit_df[np.isfinite(hit_df.steps)]
    if len(finite):
        hb = alt.Chart(finite).mark_bar(cornerRadiusEnd=4, color=LIGHT).encode(
            y=alt.Y("From:N", sort=names, title=None), x=alt.X("steps:Q", title=f"Expected steps until first visit to {target}"),
            tooltip=["From", alt.Tooltip("steps:Q", format=".2f")])
        st.altair_chart((hb + hb.mark_text(align="left", dx=4, color=TEXT, font=FONT, fontSize=14)
                         .encode(text=alt.Text("steps:Q", format=".1f"))).properties(height=34 * len(finite) + 30),
                        width="stretch")
    never = hit_df[~np.isfinite(hit_df.steps)].From.tolist()
    if never:
        st.caption(f"From {', '.join(never)} you might never reach {target}, so the expected time is infinite.")

    ab = mk.absorption(P)
    if ab is not None:
        st.markdown("#### Absorbing-chain analysis")
        st.latex(r"P=\begin{pmatrix}Q & R\\ 0 & I\end{pmatrix},\qquad N=(I-Q)^{-1},\qquad "
                 r"\text{expected steps}=N\mathbf{1},\qquad B=NR")
        tn, an = [names[i] for i in ab.transient], [names[i] for i in ab.absorbing]
        c1, c2 = st.columns(2)
        with c1:
            st.markdown("**B: chance of ending in each absorbing state**")
            st.dataframe(pd.DataFrame(ab.B, index=tn, columns=an).style.format("{:.1%}"), width="stretch")
        with c2:
            st.markdown("**Expected steps until absorbed**")
            st.dataframe(pd.DataFrame({"From": tn, "Steps": ab.steps.round(2)}), hide_index=True, width="stretch")
        with st.expander("Fundamental matrix N: expected visits to each transient state"):
            st.dataframe(pd.DataFrame(ab.N, index=tn, columns=tn).style.format("{:.2f}"), width="stretch")

# ---------------------------------------------------------------- Football possession
@st.cache_data(show_spinner=False)
def fb_matrix(gains: tuple, turnover: float, go_table: tuple, offense: float, aggression: float, kicker: float,
              go2: float, two_pct: float) -> np.ndarray:
    return fb.build_matrix(dict(gains), turnover, np.array(go_table), offense, aggression, kicker, go2, two_pct)


@st.cache_data(show_spinner=False)
def fb_endings(gains, turnover, go_table, offense, aggression, kicker, go2, two_pct):
    return fb.endings_from(fb_matrix(gains, turnover, go_table, offense, aggression, kicker, go2, two_pct))


with tab_fb:
    st.subheader("🏈 How does a possession end? A 72-state absorbing Markov chain")
    st.markdown("""
Every snap moves the possession from one **situation** to the next. A situation is
**down** (1st–4th) × **distance to go** (Short 1–3, Medium 4–6, Long 7+) × **field position** (five 20-yard buckets),
so there are **4 × 3 × 5 = 60** of them. A touchdown passes through **3 more** quick states (Touchdown → PAT kick or 2-point try).
Then the possession lands in one of **9 endings** and never leaves: Turnover, Turnover on Downs, Punt, FG Missed,
FG Good, TD + XP Miss, TD + XP, TD + 2PT Fail, TD + 2PT. That makes **72 states**, one play per step.

Nobody fills a 72 × 72 matrix by hand. The gut-feel numbers go into a small **play model** (yards gained per play, turnover
rate, 4th-down go-for-it rates, a field-goal accuracy curve), and the app builds every row of the matrix from it.
""")
    s1, s2, s3 = st.columns(3)
    fb_down = s1.selectbox("Start: down", fb.DOWNS, index=0)
    fb_dist = s2.selectbox("Start: distance to go", fb.DISTS, index=2,
                           format_func=lambda c: f"{c} ({fb.DIST_RANGE[c]})")
    fb_bucket = s3.selectbox("Start: field position", fb.BUCKETS, index=1)
    k1, k2, k3, k4, k5 = st.columns(5)
    offense = k1.slider("Offense quality", -1.0, 1.0, 0.0, 0.1, format="%.1f",
                        help="Tilts yards gained toward bigger plays and cuts turnovers (or the reverse).")
    aggression = k2.slider("4th-down aggression", -1.0, 1.0, 0.0, 0.1, format="%.1f",
                           help="Scales every go-for-it rate in the 4th-down table.")
    kicker = k3.slider("Kicker quality", -1.0, 1.0, 0.0, 0.1, format="%.1f", help="Scales the miss chance at every distance.")
    go2 = k4.slider("Go-for-2 rate", 0.0, 1.0, 0.10, 0.05, format="%.2f", help="Share of touchdowns followed by a 2-point try.")
    two_pct = k5.slider("2-pt success", 0.0, 1.0, 0.47, 0.01, format="%.2f")

    with st.expander("✏️ Edit the play model (the gut-feel numbers that build all 72 rows)"):
        e1, e2 = st.columns([1, 1.5])
        with e1:
            gains_df = st.data_editor(pd.DataFrame({"Yards gained": list(fb.GAINS), "Chance": list(fb.GAINS.values())}),
                                      key="fb_gains", hide_index=True, num_rows="dynamic", width="stretch",
                                      column_config={"Chance": st.column_config.NumberColumn(format="%.3f", min_value=0.0)})
            st.caption("Yards gained on a non-turnover play (incompletions and sacks included). Rescaled to 100%.")
            turnover = st.number_input("Turnover chance per play", 0.0, 0.3, fb.TURNOVER_RATE, 0.005, format="%.3f")
        with e2:
            go_df = st.data_editor(pd.DataFrame(fb.GO_TABLE, index=[f"4th & {c}" for c in fb.DISTS], columns=fb.BUCKETS),
                                   key="fb_go", width="stretch",
                                   column_config={b: st.column_config.NumberColumn(b, min_value=0.0, max_value=1.0,
                                                                                   step=0.05, format="%.2f")
                                                  for b in fb.BUCKETS})
            st.caption(f"4th down: how often the offense goes for it. Otherwise it kicks a FG if the kick is "
                       f"{fb.MAX_FG} yards or shorter (always in the red zone), and punts if not.")
            kick = np.arange(18, 66)
            fgc = alt.Chart(pd.DataFrame({"Kick (yds)": kick, "Make %": [fb.fg_make_prob(x, kicker) for x in kick]})) \
                .mark_line(color="#4CC9F0", strokeWidth=2.5).encode(x="Kick (yds):Q", y=alt.Y("Make %:Q", axis=alt.Axis(format="%")))
            st.altair_chart(fgc.properties(height=150, title="Field-goal accuracy curve"), width="stretch")

    gdf = gains_df.dropna()
    gains = tuple((int(y), float(p)) for y, p in zip(gdf["Yards gained"], gdf["Chance"]) if p > 0) or tuple(fb.GAINS.items())
    go_t = tuple(map(tuple, go_df.fillna(0).to_numpy().round(4)))
    args = (gains, float(turnover), go_t, offense, aggression, kicker, go2, two_pct)
    PF = fb_matrix(*args)
    B, ep, plays = fb_endings(*args)
    start_name = fb.state_name(fb.DOWNS.index(fb_down), fb.DISTS.index(fb_dist), fb.BUCKETS.index(fb_bucket))
    s_i = fb.IDX[start_name]
    b = dict(zip(fb.ENDINGS, B[s_i]))
    end_colors = [fb.ENDING_COLORS[e] for e in fb.ENDINGS]

    m = st.columns(5)
    m[0].metric("Expected points", f"{ep[s_i]:.2f}")
    m[1].metric("Touchdown", f"{sum(b[e] for e in fb.TD_ENDINGS):.1%}")
    m[2].metric("Field goal made", f"{b['FG Good']:.1%}")
    m[3].metric("Empty possession", f"{sum(b[e] for e in fb.EMPTY):.1%}", help="Turnover, turnover on downs, punt, or missed FG.")
    m[4].metric("Plays per possession", f"{plays[s_i]:.1f}", help="Expected steps until absorbed: row sum of N = (I − Q)⁻¹.")

    cells, notes, field = fb.grid_layout()
    pi_fb = np.eye(len(fb.STATES))[s_i]
    chain_viz(fb.STATES, PF, pi_fb, B[s_i] @ np.eye(len(fb.ENDINGS), len(fb.STATES), k=fb.N_TRANSIENT),
              [(0, 0)] * len(fb.STATES), height=600, walkers=300, colors=fb.state_colors(),
              cells=[list(cells[s]) for s in fb.STATES], notes=notes, gridField=field, hideEdges=True,
              bars=[fb.IDX[e] for e in fb.ENDINGS], pad=14, showLabels=False)
    st.caption(f"Each dot is one possession, all starting at {start_name}. Press ▶ Play: every step is one snap. "
               "Rows are downs and columns are field buckets, split into Long / Medium / Short to go. Dots move "
               "right as they gain yards, jump back to the 1st-down row when they move the chains, and slide toward "
               "4th down when they don't. Eventually all of them drop into the nine bins at the bottom.")

    st.markdown("### As t → ∞: the exact share of possessions that end each way")
    st.latex(r"P=\begin{pmatrix}Q_{63\times63} & R_{63\times9}\\ 0 & I_{9}\end{pmatrix}\;\Longrightarrow\;"
             r"\lim_{t\to\infty}P^t=\begin{pmatrix}0 & B\\ 0 & I\end{pmatrix},\qquad B=(I-Q)^{-1}R")
    c1, c2 = st.columns([1, 1.25])
    with c1:
        fin = pd.DataFrame({"ending": fb.ENDINGS, "share": B[s_i], "points": fb.POINTS_VEC})
        fb_bar = alt.Chart(fin).mark_bar(cornerRadiusEnd=4).encode(
            y=alt.Y("ending:N", sort=fb.ENDINGS, title=None),
            x=alt.X("share:Q", title=f"From {start_name}", axis=alt.Axis(format="%")),
            color=alt.Color("ending:N", scale=alt.Scale(domain=fb.ENDINGS, range=end_colors), legend=None),
            tooltip=["ending", alt.Tooltip("share:Q", format=".2%"), "points"])
        st.altair_chart((fb_bar + fb_bar.mark_text(align="left", dx=4, color=TEXT, font=FONT, fontSize=14)
                         .encode(text=alt.Text("share:Q", format=".1%"))).properties(height=330), width="stretch")
    with c2:
        T_fb = 25
        ended = fb.ended_by_step(PF, s_i, T_fb)
        area = pd.DataFrame(ended, columns=fb.ENDINGS).assign(**{"Still in progress": 1 - ended.sum(axis=1)},
                                                              step=range(T_fb + 1))
        area = area.melt("step", var_name="status", value_name="share")
        order = ["Still in progress"] + fb.ENDINGS
        stack = alt.Chart(area).mark_area(opacity=0.92, interpolate="monotone").encode(
            x=alt.X("step:Q", title="Play number t", scale=alt.Scale(domain=[0, T_fb])),
            y=alt.Y("share:Q", stack="normalize", title="Share of possessions", axis=alt.Axis(format="%")),
            color=alt.Color("status:N", scale=alt.Scale(domain=order, range=["#2D3748"] + end_colors), sort=order,
                            title=None, legend=alt.Legend(orient="right")),
            order=alt.Order("o:Q"), tooltip=["step", "status", alt.Tooltip("share:Q", format=".1%")]
        ).transform_calculate(o=f"indexof({json.dumps(order)}, datum.status)")
        st.altair_chart(stack.properties(height=330), width="stretch")
        alive = 1 - ended.sum(axis=1)
        done_by = next((t for t, a in enumerate(alive) if a < 0.01), None)
        st.caption("Each column is one row of Pᵗ (where the possession is after t plays). The gray 'still in "
                   "progress' band drains away" + (f", and 99% of possessions are over by play {done_by}" if done_by else "")
                   + ". What's left is the t → ∞ answer on the left. It's computed exactly, with no simulation.")

    st.markdown("### What every situation is worth")
    h1, h2 = st.columns([1, 3])
    heat_metric = h1.radio("Show", ["Expected points", "Touchdown %", "Empty possession %"])
    heat_dist = h1.radio("Distance to go", fb.DISTS, index=2, format_func=lambda c: f"{c} ({fb.DIST_RANGE[c]})")
    td_cols = [fb.ENDINGS.index(e) for e in fb.TD_ENDINGS]
    empty_cols = [fb.ENDINGS.index(e) for e in fb.EMPTY]
    rows = []
    for d in range(4):
        for bk in range(5):
            i = fb.IDX[fb.state_name(d, fb.DISTS.index(heat_dist), bk)]
            val = {"Expected points": ep[i], "Touchdown %": B[i, td_cols].sum(), "Empty possession %": B[i, empty_cols].sum()}
            rows.append({"down": f"{fb.DOWNS[d]} down", "field": fb.BUCKETS[bk], "v": val[heat_metric]})
    hdf = pd.DataFrame(rows)
    fmt = ".2f" if heat_metric == "Expected points" else ".0%"
    hbase = alt.Chart(hdf).encode(x=alt.X("field:N", sort=fb.BUCKETS, title="Field position  →  toward the end zone",
                                          axis=alt.Axis(labelAngle=0, orient="top")),
                                  y=alt.Y("down:N", sort=[f"{d} down" for d in fb.DOWNS], title=None))
    hrect = hbase.mark_rect(stroke=BG, strokeWidth=2).encode(
        color=alt.Color("v:Q", scale=alt.Scale(range=[PANEL, LIGHT] if heat_metric != "Empty possession %"
                                               else [PANEL, "#F94144"]), legend=None),
        tooltip=["down", "field", alt.Tooltip("v:Q", format=fmt)])
    htext = hbase.mark_text(font=FONT, fontSize=16, fontWeight=600, color=TEXT).encode(text=alt.Text("v:Q", format=fmt))
    h2.altair_chart((hrect + htext).properties(height=260), width="stretch")
    st.caption("Read across a row to see field position paying off, and down a column to see what each lost down costs. "
               "4th down falls off a cliff in your own end because the model punts there.")

    st.markdown("#### What is a better offense worth?  (1st & 10 from each field bucket)")
    sens = []
    for g in np.round(np.linspace(-1, 1, 11), 2):
        _, ep_g, _ = fb_endings(gains, float(turnover), go_t, float(g), aggression, kicker, go2, two_pct)
        for bk, bucket in enumerate(fb.BUCKETS):
            sens.append({"Offense quality": g, "start": bucket, "Expected points": ep_g[fb.IDX[fb.state_name(0, 2, bk)]]})
    zone_colors = ["#C3DDFD", "#6FB1FC", "#3E92CC", "#B388EB", "#F3722C"]
    sl = alt.Chart(pd.DataFrame(sens)).mark_line(strokeWidth=2.5, point=True).encode(
        x="Offense quality:Q", y="Expected points:Q",
        color=alt.Color("start:N", scale=alt.Scale(domain=fb.BUCKETS, range=zone_colors), sort=fb.BUCKETS, title="Start"),
        tooltip=["start", "Offense quality", alt.Tooltip("Expected points:Q", format=".2f")])
    rule = alt.Chart(pd.DataFrame({"x": [offense]})).mark_rule(color="#F9C74F", strokeDash=[5, 4]).encode(x="x:Q")
    st.altair_chart((sl + rule).properties(height=300), width="stretch")

    with st.expander("🔍 The full limit matrix B: every one of the 63 in-progress states → the 9 endings"):
        Bdf = pd.DataFrame(B, index=fb.STATES[:fb.N_TRANSIENT], columns=fb.ENDINGS)
        Bdf["Expected points"] = ep
        Bdf["Plays left"] = plays
        Bdf[fb.ENDINGS] = Bdf[fb.ENDINGS] * 100
        st.dataframe(Bdf, width="stretch", height=420, column_config={
            **{e: st.column_config.ProgressColumn(e, min_value=0, max_value=100, format="%.1f%%") for e in fb.ENDINGS},
            "Expected points": st.column_config.NumberColumn(format="%.2f"),
            "Plays left": st.column_config.NumberColumn(format="%.1f")})

    st.markdown(f"""
<div class='card'><b style='color:{LIGHTER}'>Why this is useful.</b> This is the skeleton of real
<b>expected points</b> and <b>win probability</b> models: define the states, estimate transitions from play-by-play data,
and the fundamental matrix gives the value of every situation. Things to try:
<ul>
<li><b>4th-down aggression</b> → +1: does going for it more raise expected points from midfield?</li>
<li><b>Go-for-2 rate</b> → 1.0: at the defaults a 2-point try is worth 0.47 × 2 = 0.94 points and a PAT kick
0.94 × 1 = 0.94, so it's a wash. Push <b>2-pt success</b> past 0.47 and going for two starts paying.</li>
<li>Edit the <b>yards-gained</b> table, for example a run-heavy team with fewer zeros and fewer big plays.</li>
</ul>
The same machinery shows up in customer churn, credit-rating migration, PageRank, board games, and text generation.</div>""",
                unsafe_allow_html=True)

st.markdown(f"<p style='text-align:center;color:{LIGHT};margin-top:2rem'>Built by McCadeP8 · Markov Chain Lab</p>",
            unsafe_allow_html=True)
