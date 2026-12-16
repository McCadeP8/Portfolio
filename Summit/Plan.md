# Summit — Plan

> **Working name:** Summit. Rankings are a mountain: what matters is *elevation*, not the rung number.
> Written 2026-12-01. Tick boxes as you go. Each phase ends in something showable.

---

## The pitch

Every ranking pretends #1→#2 is the same step as #24→#25. It isn't. Summit rates every team on a
continuous scale ("elevation"), then draws the field as a mountain range: a lonely peak, a crowded
ridge, a long plateau of bubble teams, and the foothills. Rank is only the order. **Elevation is the
story.**

| Term | Deliverable |
|---|---|
| **Short** | Live elevation rankings for all **138 FBS** teams (CFP) and all **365 D-I men's** teams (March Madness), with projected fields and playoff odds |
| **Medium** | "Build your own committee": ~20 sliders feed the ranking, which updates instantly. Compare yours to AP / CFP / NET |
| **Long** | Fill out your own bracket and simulate it thousands of times |
| **Next** | A game: generate fictional seasons, play bracketologist against AI bracketologists, and get graded on your field and seeds |

---

## Core concept: elevation

- **Elevation = rating**: expected point margin vs an average FBS (or D-I) team on a neutral field.
  It's interpretable ("Team A is 6.5 points better than Team B") and turns straight into win odds.
- **Altitude display**: map the ratings to feet so the summit is the #1 team and sea level is the
  average team. (Fun, readable, and it makes the gaps visible.)
- **Gaps carry the meaning**: show the gap between neighbors in points *and* in win probability.
  "#1 beats #2 61% of the time" says far more than "1 spot."
- **Tiers come out of the data**: find natural breaks (big gaps / Jenks breaks) and label the bands:
  Summit, Ridge, Plateau, Bubble, Foothills, Valley.

---

## Stack & layout

**Recommendation:** Python + Streamlit + Plotly, in `Portfolio/Summit/`, following the
`NBA_State_Lab` pattern. It matches the rest of the portfolio and deploys to Streamlit Community Cloud.

Rule from day one: **the engine is pure Python with no Streamlit imports**. The UI only calls it.
That keeps Phase 4 open: if the game outgrows Streamlit, the engine gets ported or wrapped (e.g. a
TypeScript/Vite front end like the poker game) without a rewrite.

```
Summit/
  Plan.md
  README.md
  app.py                  # Streamlit entry (multipage: CFB, CBB, Lab, Bracket, Game)
  requirements.txt
  update_nightly.bat      # pull new scores, re-rate, write snapshots
  summit/
    ingest/               # cfbd.py, espn_cbb.py → normalized parquet
    model/                # ratings.py, resume.py, winprob.py, composite.py
    field/                # cfp.py, ncaa.py (selection + seeding + bracketing rules)
    sim/                  # montecarlo.py (seasons, conf title games, brackets)
    viz/                  # mountain.py, climb.py, bracket.py, cards.py
    config/               # formats.yaml (CFP + NCAA field rules per season), presets.yaml
  data/
    raw/                  # API responses (gitignored)
    games_{sport}_{season}.parquet
    teams_{sport}.parquet
    snapshots/            # ratings per day, which powers "climb over the season"
  tests/
```

---

## Data

| Sport | Source | Notes |
|---|---|---|
| CFB | **ESPN public JSON** (no key), built 2026-12-01 | Scoreboard (scores, neutral, conf game, AP rank, colors), standings (conferences), core odds (DraftKings open + close spread / O/U / ML), game summary (team box stats). CFBD stays the fallback if ESPN gaps appear |
| CBB | **ESPN public scoreboard JSON** (no key) | Loop by date: `mens-college-basketball/scoreboard?dates=YYYYMMDD&groups=50&limit=500`. Scores, neutral site, conference. Odds only sometimes |
| CBB backup | sportsdataverse / hoopR data releases | Bulk historical seasons if ESPN looping is slow or patchy |

**Normalized `games` schema** (same for both sports):
`season, date, week, game_id, home_id, away_id, home_pts, away_pts, neutral, conf_game,
postseason, spread_home, total, status`

**Edge cases to handle in ingest:**
- Opponents outside the division (FCS / non-D-I): one shared "outside" pseudo-team per sport with a fixed prior rating
- Neutral-site games (bowls, MTEs, conference tournaments)
- Overtime, cancelled, and postponed games
- Team ID stability across seasons (conference realignment!)
- API key in `.env` as `CFBD_API_KEY`, which is gitignored. On Streamlit Cloud it goes in `st.secrets`

---

## Rating engine (the components)

Every component outputs a number per team. The composite blends them, and the Phase 2 sliders set
the weights and parameters.

1. **Power (margin model):** least-squares Massey-style fit, `margin = r_home − r_away + HFA + ε`,
   with a margin cap (default CFB 28, CBB 25) and a ridge prior toward 0 so early-season ratings stay stable.
2. **Win-only strength:** Bradley-Terry / logistic fit on W/L only. Margin doesn't count.
3. **Elo:** MOV multiplier, preseason rating = last year's rating regressed toward the mean.
   Gives the "climb over the season" curve for free.
4. **Résumé metrics:**
   - Strength of Record: chance an average top-25 team goes this well against this schedule
   - Wins vs current top 10 / 25 / 50, and bad losses
   - CBB **Quad records** (NET-style Q1–Q4 using site-adjusted opponent rank)
   - Strength of schedule (average opponent elevation, plus "SOS for a top-25 team")
5. **Win probability:** `P(A beats B) = Φ((r_A − r_B ± HFA) / σ)`, with σ **fitted** per sport from
   residuals (not assumed).

**Validation (the portfolio-credibility piece):**
- [ ] Walk-forward backtest on 2025: predict each week using only prior games
- [ ] Report margin MAE, Brier score, log loss, and accuracy
- [ ] Compare against the closing Vegas spread (CFB). Being close to Vegas is the bar
- [ ] Put a "Model report card" page in the app

---

## Phase 0 — Setup (day 1)

- [x] Create `Portfolio/Summit/` skeleton, `requirements.txt`, `.gitignore` for `data/raw` and `.env`
- [x] `summit/ingest/espn_cfb.py`: 2026 FBS games, teams/conferences, open+close lines, team box stats → parquet (FCS collapsed to one `FCS` team)
- [x] Nightly run: `update_nightly.bat`, Task Scheduler "Summit Nightly Update" daily 5:00 AM
- [x] Team universe: 138 FBS (incl. North Dakota State, MWC; Sacramento State, MAC) + one FCS bucket
- [x] Manual line fixes go in `summit/config/line_overrides_cfb.csv`; ESPN "Live Odds" feed is ignored
- [ ] Backfill 2025 CFB (`python -m summit.pipeline --season 2025`)
- [ ] `summit/ingest/espn_cbb.py`: pull 2025-26 + 2026-27 D-I games → parquet (cache by date, resumable)
- [ ] Sanity checks: 138 FBS teams, 365 D-I teams, no duplicate games, every game has two known teams
- [ ] `tests/` for ingest normalization

## Phase 1 — Short term: live rankings + projections

**Timing hook:** conference championship weekend is this week and CFP selection follows. Aim to get
CFB live first, with CBB right behind it (the March Madness payoff comes in March).

**Engine**
- [ ] Power, win-only, Elo, résumé, and win-prob components (above)
- [ ] Default composite blend; tier detection
- [ ] Daily snapshots written to `data/snapshots/`

**Fields & odds**
- [ ] `config/formats.yaml`: **check the current rules** for the 2026-27 CFP (field size, auto-bid
      count, seeding and bye rules) and the 2027 NCAA tournament (field size, First Four), then encode them.
      Don't hard-code a format
- [ ] CFP projection: conference champs (actual or simulated) + at-large, seeded per the rules
- [ ] NCAA projection: auto-bids (projected conference champs until the tournaments are played) +
      at-larges → S-curve → seeds 1–16 → simplified bracketing (no same-conference meetings early, regions balanced)
- [ ] Monte Carlo (10k): remaining regular season + conference title games + full playoff →
      odds to make the field, earn a bye or top-4 seed, reach each round, and win it all

**Visualizations (Plotly, branded per `Portfolio/branding.txt`)**
- [ ] **Mountain profile**, the signature chart: x = rank, y = elevation, filled ridge line, logos
      on the peaks, tier bands shaded, hover shows gap to neighbors in points and %
- [ ] **The Climb**: one team's (or several teams') elevation over the season, with game markers
- [ ] **Rank vs elevation**: the same 25 teams on an evenly spaced ladder next to the true-scale
      mountain. This chart *is* the thesis
- [ ] **Range map by conference**: each conference as its own mountain range, side by side
- [ ] **Playoff odds bracket**: projected bracket with advancement % on each line
- [ ] **Bubble watch**: last 4 in / first 4 out, with what each needs
- [ ] **Team card**: elevation, rank, tier, résumé, best win, worst loss, remaining schedule odds

**Ship**
- [ ] `app.py` with CFB and CBB pages, deployed to Streamlit Cloud
- [ ] `update_nightly.bat` + scheduled task
- [ ] Add to the Portfolio landing page

## Phase 2 — Medium term: "Build your own committee"

~20 sliders, grouped. Each one is a component weight or a model parameter. Ratings re-solve live
(138 teams is instant; 365 teams with ~5,500 games is still sub-second with numpy).

| Group | Sliders |
|---|---|
| **Results** | Weight on win %; wins vs top 10 / 25 / 50; bad-loss penalty; quad-record weight (CBB) |
| **Margin** | Margin weight; **max margin cap**; diminishing-returns curve (linear → log → binary) |
| **Venue** | Home-field advantage size; road-win bonus; neutral-site treatment |
| **Schedule** | SOS weight; non-conference SOS weight; penalty for opponents outside the division |
| **Time** | Recency decay (all games equal → last N weeks count most); preseason-prior weight |
| **Context** | Against-the-spread record weight; conference-strength adjustment; conference-champ bonus (CFB) |
| **Style** | "Eye test" (power) vs "Résumé" (record), as one master slider |

- [ ] Presets: *The Committee*, *Vegas*, *Résumé Purist*, *Margin Maximalist*, *Chaos Mode*
- [ ] Encode settings in the URL query string so a custom ranking can be shared
- [ ] Diff view: your ranking vs AP / CFP / NET, showing who rose, who fell, and why (show which sliders moved each team)
- [ ] "Which slider settings put Team X in the field?" (a small optimizer: reverse-engineer a bubble argument)

## Phase 3 — Long term: Bracket builder + simulator

- [ ] Pick a field and seeds yourself (or start from the projection) and fill out the bracket
- [ ] Simulate it 10k times with your chosen ranking model: champion odds, round odds, upset odds
- [ ] Score your picks vs the sim: expected bracket points, chance your bracket is perfect through round N
- [ ] Head-to-head: your bracket vs the model's bracket vs a chalk bracket
- [ ] **Decision point:** clicking through a bracket in Streamlit is clunky. Options are a custom
      HTML/JS component inside Streamlit, or starting the separate web front end here. Decide when we get here

## Phase 4 — Next term: The bracketology game

- [ ] **Season generator:** fictional conferences and teams with hidden "true" strength, realistic
      schedules (non-conference + conference + conference tournaments), and games simulated with fitted noise
- [ ] **Information drip:** the player sees only results and box scores as the season unfolds, never the true strengths
- [ ] **AI bracketologists**, each with its own slider preset and persona: *The Old-School Committee
      Member*, *The Analytics Nerd*, *The Résumé Lawyer*, *The Homer*
- [ ] **Selection Sunday:** the player submits a field of 68 (or whatever the format is) plus seeds before the reveal
- [ ] **Grading:** a hidden "true committee" field built from the true strengths (or a fixed committee preset),
      scored Bracket-Matrix style (+1 per correct team, +2 exact seed, +1 within one seed), plus a leaderboard against the AIs
- [ ] Then play the tournament out and score again on how the player's bracket does
- [ ] Career mode / streaks / unlocks: game-design pass later
- [ ] Platform decision (likely a TypeScript/Vite web game like the poker repo, reusing a ported engine)

---

## Open questions (with my default if you don't decide)

1. **Name.** Summit / Elevation / Peak / Topo? *Default: Summit.*
2. **Home.** A folder in `Portfolio` (Streamlit, same deploy flow) or its own repo? *Default: `Portfolio/Summit` now, split out at Phase 4 if it becomes a game.*
3. **Which sport goes first?** *Default: CFB first (selection is this week), CBB right after.*
4. **Preseason prior.** Seed 2026 ratings from 2025 end-of-season (regressed), or start from zero? *Default: regressed prior, fading to zero weight by mid-season.*
5. **Stats beyond scores** (yards per play, efficiency): *Default: scores-only through Phase 2, then revisit.*

## Out of scope (for now)

Women's basketball, FCS, player-level data, live in-game updates, betting advice.

---

## Phase B — Bracketology (built 2026-12-15, now the focus)

Men's basketball is the lead sport. The site opens on **#cbb/bracketology**; football lives at **#cfb/...**.

**Format: 2027 is the first 76-team field.** 32 auto bids + 44 at-larges. The 12 lowest-seeded champions and 12
lowest-seeded at-larges play 12 Opening Round games (Dayton + Wichita, Mar 16-17), paired with their neighbor
on the seed list. Selection Sunday Mar 14. Pods: Pittsburgh, Omaha, Fort Worth, Spokane (Thu/Sat);
Charlotte, Minneapolis, Louisville, Sacramento (Fri/Sun). Regionals: South San Antonio, West Los Angeles
(Mar 25/27); Midwest Kansas City, East New York (Mar 26/28). Final Four: Detroit, Apr 3 & 5. All in
`web/src/cbb/format.ts`.

**Pipeline** (`python -m summit.cbb.build`, also run nightly by `summit.pipeline`):
- `summit/ingest/espn_cbb.py`: ESPN scoreboard by date (Nov 1 to Mar 15) + box scores. Non-D-I opponents become `NONDI`
- `summit/cbb/ratings.py`: opponent-adjusted efficiency (ridge, prior = last season regressed 50%, worth ~4 games),
  Bradley-Terry win rating, **Summit NET** (70/30), quadrants, WAB (bubble = 50th), SOR, SOS, four factors
- `summit/cbb/history.py`: Kaggle data for 2022-2026 rebuilt to Selection Sunday (DayNum 132) + the real field,
  seeds, regions and results (2026 results from ESPN, which the Kaggle file predates)
- `summit/cbb/model.py`: the **Summit Committee**. Two pairwise logistic models (selection, seeding) on 13
  team-sheet features, with sign constraints. Leave-one-season-out: ~293/340 Bracket Matrix pts and 34-36 of
  36-37 at-larges per year, vs ~263 for a pure-NET robot
- `summit/cbb/project.py`: 1,000 Monte Carlo seasons (rating drift, remaining games, conference tournaments),
  with the model picking a field in each → bid %, auto-bid %, seed-line odds

**Site tabs:** Bracketology (projected + as-of-today bracket, bubble, S-curve, auto-bid races) · Team Sheets
(résumé / efficiency / four factors / projection, past seasons too) · Compare Résumés (up to 4, blind mode,
model verdict + what separates them, head to head, common opponents) · Bracket Lab (pick the field → seed →
bracket with rules → picks → grade; live season or a Time Machine for 2022-2026) · The Model (weights, backtest, format).

**Grading:** Bracket Matrix points (3/team, +2 exact, +1 within one) → percentile vs 400 simulated bracketologists
→ letter grade + "Committee IQ"; sub-grades for Selection, Seeding, Protected seeds, Bracketing, Picks (ESPN
10-20-40-80-160-320, when results exist); badges. Live season grades against the model until the real bracket exists.

**Next:** load the real 2027 bracket on Selection Sunday (add `actual` to `cbb_2027.json` so the live Lab regrades
against it), official NCAA NET if a stable source turns up, ineligible (reclassifying) teams list, share links.

## Phase C — Football rebuilt to match (2026-12-16)

The old football résumé-rankings UI (`web/src/tabs`, `engine`, `components`) is gone. `#cfb` is now a CFP
committee app with the same five-tab shape as basketball:

- **Data** (`summit/cfb/`): `history.py` pulls every FBS game for 2021-2026 plus the committee's weekly CFP
  rankings (ESPN core ranking 21), the official seeds (ranking 22) and playoff results. `ratings.py` covers power
  (capped-margin ridge), Summit Index (60% power / 40% wins-only), quadrants scaled to 136 teams, WAB vs the
  12th team, SOR, SOS and box-score yards/play. `model.py` is a pairwise committee model on the final top 25
  with a head-to-head term, plus the CFP field rules (2024 and 2025+). `build.py` writes `cfb_2026.json`,
  `cfb_model.json` and `cfb_hist_{2021..2025}.json`. The nightly `summit.pipeline` calls it.
- **Backtest:** the model averages 81.4 of 110 Committee Points against 74.6 for an Index-only sort. On the live
  2026 field it got 11 of 12 without seeing the committee's ranking.
- **Site** (`web/src/cfb/`): Playoff Projection (real bracket / model bracket / in-season projection; title odds
  from 8k bracket sims), Team Résumés, Compare Résumés, Committee Lab (rank a top 25 → rules build the field →
  picks → graded vs the real committee across 2021-2026) and The Model.
- **Next:** once the 2026 playoff finishes, the nightly run fills in results, so Lab picks get scored and
  `hasResults` flips on. Next season the in-season Monte Carlo (`simulate`) lights up the Projection mode.

### Phase B follow-ups (2026-12-16)
- **Conferences tab** (`#cbb/conferences`): standings, projected standings (conference record, title share,
  tournament seed odds, round-by-round odds) and a bracket outlook for all 32 conferences. Tournament formats
  live in `summit/cbb/conferences.py`, taken from the 2026 tournaments and moved onto 2027 membership. Formats
  marked `est` (ASUN, Big Sky, Horizon, Mountain West, Pac-12, SoCon, SWAC, UAC, WCC) need checking once conferences announce their 2027 brackets.
- **Sim**: ratings now update after every simulated game (Kalman step) plus a small daily random walk, so a team that
  keeps losing in a sim gets worse in that sim.
- **Bracket**: one-piece mirrored layout (South/West on the right, drawn right to left; Final Four halves fixed by name),
  16-row seed sheet on the Lab's seed step, clickable seed-line histograms, and BYU kept out of Sunday pods/regionals.
