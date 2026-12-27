# The Joy Tree 2026

Every 2026 win by the Jazz, Mammoth, Red Sox, Packers, BYU, Utah and Ohio State, ranked by joy. Frozen snapshot, built Dec 24, 2026. Open `joy_tree.html`.

To rebuild, work in an empty scratch folder (the raw pull is large) holding copies of the `build/` files:

1. `python pull.py`: ESPN schedules and game summaries
2. `python nhlcal.py <scratch folder>`, run from the repo root: hockey goal rates from `NHL_State_Lab` (writes `nhlmult.json`)
3. `python final.py`: win probability, joy and the headline facts (runs `metrics.py` first)
4. `python make_page.py template.html joy_tree.html`

The prose and the upcoming-game odds in `template.html` are typed in by hand; check them after a rebuild.
