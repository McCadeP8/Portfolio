# 🔗 Markov Chain Lab

An animated, hands-on intro to Markov chains, built to teach a co-worker. Drop a crowd of walkers on a chain, press
play, and watch the one rule ("where you go next depends only on where you are now") play out.

![Football drive animation](../docs/shots/markov.jpg)

## What's inside

| Tab | What it shows |
| --- | --- |
| 📘 **Start here** | The Markov property, the transition matrix, `π_{t+1} = π_t P`, and the big convergence theorem in plain words. |
| 🎲 **Simulate** | A custom canvas animation: one gold walker plus a crowd of up to 600 hopping between states. Live bars compare the crowd with the exact `π₀Pᵗ` and the long-run share. The transition matrix can be edited. |
| 📈 **The long run** | `π₀Pᵗ` over time, mixing time, long-run shares, and a `Pᵗ` heatmap whose rows converge to the stationary distribution. |
| 🔬 **Properties** | Communicating classes, recurrent/transient, period, irreducible/aperiodic/ergodic/reversible checks, stationary distribution with mean return times, hitting times, and the fundamental matrix `N = (I−Q)⁻¹` for absorbing chains. |
| 🏈 **Deep dive: a football possession** | A 72-state absorbing chain, one play per step. The 60 in-play states are down (1–4) × distance (Short/Medium/Long) × field position (five 20-yard buckets). Three more states follow a touchdown (Touchdown → PAT kick / 2-pt try), and there are 9 endings: Turnover, Turnover on Downs, Punt, FG Missed, FG Good, TD + XP Miss, TD + XP, TD + 2PT Fail, TD + 2PT. The tab shows the exact t → ∞ share of each ending (B = (I−Q)⁻¹R), how the 'still in progress' share drains play by play, expected points for every down × field cell, and sliders for offense, 4th-down aggression, kicker, and 2-point strategy. |

The presets are picked so that each one breaks a different property:

- **Weather**: ergodic, with one stationary distribution.
- **Ping-pong**: periodic, so `π₀Pᵗ` oscillates forever.
- **Two islands**: reducible, so the long run depends on the start.
- **Gambler's ruin**: absorbing, checked against the closed-form ruin probability in the tests.
- **Build your own**: any chain you type in.

## Run it

```powershell
pip install -r requirements.txt
streamlit run app.py
```

Tests (plain functions, pytest-compatible): `python -m pytest tests`

## Files

- `app.py`: Streamlit UI and presets
- `football.py`: the possession model. A small gut-feel play model (yards-gained table, turnover rate, 4th-down go table, FG accuracy curve) builds the 72 × 72 matrix
- `markov.py`: the math (classes, periods, stationary distribution, long run, absorption, hitting times)
- `chain_viz.html`: the animated canvas component (vanilla JS, no dependencies)

The football numbers are gut feel and ignore clock, score, penalties and safeties. Fit the play model to play-by-play data for a real expected-points model.
