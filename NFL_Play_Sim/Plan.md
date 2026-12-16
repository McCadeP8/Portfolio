# NFL Play Sim: Plan

> **McCade's Fantasy Football.** A fantasy football league you play inside a simulated NFL season: draft,
> set lineups, work the waiver wire, then watch every game play out snap by snap on a drive chart.
> The same engine runs headless as the Monte Carlo lab behind a formal Chopped-league strategy paper.
>
> Written 2026-12-16. Tick boxes as you go. Each phase ends in something showable.

---

## The one rule

**Accurate fantasy numbers beat accurate football.** A game result can be a little off. A player's
weekly fantasy distribution can't: its average, its spread, its boom/bust rate, and how it moves with
his QB and his game script. When a choice comes up, spend the effort where it moves fantasy points.
Don't let perfection be the enemy of good.

---

## Where it stands (Phase 0, done)

| Piece | State |
|---|---|
| Data | nflverse play-by-play 2021–2025, 2026 schedule with kickoff times, team names/colors/logos |
| Models | Play call (pass vs run) and 4th-down decision: logistic fits, trained 2021–24, tested on 2025 |
| Outcomes | Empirical run, air-yards, YAC, sack, scramble, special teams and clock distributions (2023–25) |
| Players | 2025 rosters: QB, top 4 rushers, top 7 targets per team, with shrunk tendencies |
| Engine | `web/engine.js`: play-level sim with full coaching layer (timeouts, 4th downs, 2-pt, onside, kneels, spikes, two-minute drill, OT) |
| Viewer | 1–10 game slates or a real 2026 week played window by window, drive-chart fields, scorebugs, fantasy leaders |
| Checks | `web/headless_check.mjs` (league averages), `web/headless_week.mjs` (full schedule), `web/endzones.html` (all 32 end zones) |

League-level numbers match the NFL (124 scrimmage plays, 60% pass rate, 22.5 points per team).
**Fantasy numbers are not validated yet**, and a first look says the top of the weekly distribution
runs hot (Week 16 test: top score 42.0, 20th best 26.3). That is Phase 1.

---

## Build order

Your list, reordered by what depends on what:

| Phase | Workstream | Why here |
|---|---|---|
| **1** | Validation & engine accuracy (your #6) | Everything downstream (draft values, waivers, the paper) trusts these numbers |
| **2** | 2026 player universe & depth charts | Injuries, the draft and waivers all need real, full rosters |
| **3** | League settings & season state (your #1) | Every later feature reads the league config and writes the save file |
| **4** | Injuries (your #2) | Needs depth charts (Phase 2); changes projections the draft uses |
| **5** | Draft (your #3) | Needs settings, the player universe and sim-based projections |
| **6** | Lineups & fantasy tracking (your #5) | The weekly loop: set lineup, watch games, score matchups |
| **7** | Waivers & FAAB (your #4) | Needs a running season; Chopped elimination lives here |
| **8** | Chopped strategy paper | Headless Monte Carlo on the finished league engine |
| **9** | Polish & publish | Portfolio card, logo swap, docs |

---

## Phase 1: Validation & engine accuracy

**Goal:** simulated fantasy points match real ones: season totals, weekly spread, and correlations.
**Showable:** `calibration/report.html`, simulated vs actual 2025 charts for every check below, each
with a pass/fail band.

### 1a. Calibration harness
- [ ] `sim/run_season.mjs`: simulate a full season N times headless (Node worker threads), seeded, export
      per-player weekly fantasy lines to parquet/CSV
- [ ] Backtest setup: player ratings from 2021–2024 → simulate the 2025 schedule → compare to actual 2025
- [ ] `calibration/compare.py`: actual weekly fantasy points from nflverse player stats vs simulated, writes the HTML report
- [ ] Tolerance table in `calibration/targets.yaml`, so the report shows green/red and can gate changes

### 1b. What to check
| Level | Check | Target |
|---|---|---|
| League | Plays, pass rate, points, TDs, sacks, INTs, punts, FGs per game | within ~3% of 2025 |
| Team | Spread of team points per game (good vs bad offenses) | SD of team scoring averages within 10% |
| Season | Points by positional rank: QB1–32, RB1–60, WR1–72, TE1–32, K, DST | each rank within ~8% |
| Weekly | Mean, SD, 10th/50th/90th percentile, top weekly score, 20th-best weekly score | within ~5–10% |
| Boom/bust | Share of weeks over 20 / under 5 points by position tier | within ~3 pts |
| Correlation | QB–WR1 stack, QB–TE, RB–own DST, QB–opposing QB, RB vs game script | within ~0.05 |
| Player | Rank correlation of sim vs actual season totals (2025 backtest) | Spearman ≥ 0.75 for top-150 |
| TDs | TDs per team-game; red-zone TD share by position | within ~5% |

### 1c. Engine gaps that move fantasy points
- [ ] **Team offense & defense strength.** Not modeled today, which squeezes the gap between good and
      bad offenses. Add per-team offensive efficiency and pass/run defense modifiers (EPA per play,
      shrunk), applied to yards, completion rate and sack rate.
- [ ] **Red zone & goal-line usage.** Separate red-zone target and carry shares (goal-line backs,
      big-body TEs). TDs are the biggest fantasy swing.
- [ ] **Player-level yardage distributions.** Today a league histogram gets scaled per player; move to
      per-player (shrunk) distributions so a big-play back gets fat tails, not just a higher mean.
- [ ] **Home-field edge, penalties, dome/weather.** Small, but cheap. Penalties matter for drive length.
- [ ] **Hot top end** (see "Where it stands"): diagnose after the harness exists. Likely causes are
      flat target/carry shares (no game-to-game variance in usage) and no defensive strength.
- [ ] **Usage variance:** sample each game's shares around the season shares (Dirichlet) so a WR2 has
      a 12-target game now and then.
- [ ] Engine unit tests (`node --test`): clock rules, kneel math, OT end conditions, safety, turnover spots.

---

## Phase 2: 2026 player universe & depth charts

**Showable:** any 2026 team's full depth chart, with each player's sim ratings.

- [ ] Pull nflverse 2026 rosters + weekly depth charts (QB2, RB3, WR4–6, TE2, K, and DST as a unit)
- [ ] Ratings for players with little or no NFL data: rookies from draft capital and position priors,
      veterans who changed teams keep their skill ratings and get new-team usage
- [ ] Usage model: shares come from the depth chart role plus the player's history, re-normalized
      when the depth chart changes (needed by injuries)
- [ ] `params/players_2026.json` keyed by gsis_id, so fantasy rosters, injuries and stats all link up
- [ ] One command to rebuild every params file: `python fit/build_all.py`

---

## Phase 3: League settings & season state (your #1)

**Showable:** a "Create league" screen that saves a league and reopens it after a page reload.

### Settings (`league.json`, all editable before the draft)
| Group | Options |
|---|---|
| Format | **Head-to-head**, **Chopped** (lowest score eliminated weekly), Best ball, Points-only |
| Teams | 4–14 (Chopped: commonly 18; allow up to 18), one human, the rest AI with personalities |
| Roster | QB, RB, WR, TE, FLEX (W/R/T), SUPERFLEX, K, DST, bench, IR: counts per slot |
| Scoring | PPR / half / standard presets, plus every value editable: pass yd/TD, INT, rush/rec yd & TD, reception, TE premium, bonuses (100/300 yd), fumbles, 2-pt, K by distance, DST tiers by points allowed |
| Schedule | Season weeks, playoff teams & weeks (H2H), Chopped elimination start/end weeks, tiebreakers |
| Waivers | FAAB budget, $0 bids allowed, processing day/time, rolling priority vs FAAB, game-time lock |
| Draft | Snake / auction / linear, rounds, pick timer, third-round reversal, keepers (later) |

### Season state
- [ ] `league/state.js`: one object for the league (teams, rosters, standings, transactions, week, results)
- [ ] Save in IndexedDB; export/import a `.mff.json` save file; multiple leagues side by side
- [ ] Season loop: **set lineups → play week (viewer) → score → eliminate (Chopped) → waivers → next week**
- [ ] Engine stays pure: no DOM, no storage. The UI and the headless runner both call the same functions.

---

## Phase 4: Injuries (your #2)

**Showable:** an injury happens mid-game, the next man up takes the snaps, and the injury report shows
his status the following week.

- [ ] **In-game hazard:** injury chance per touch / per snap by position, fit from nflverse injury
      reports + snap counts (2021–25). Hits on runs, sacks and catches carry the risk.
- [ ] **Severity:** out for the game only, then 1 week, 2–4 weeks, 5–8 weeks, season (IR), sampled from
      the real distribution of games missed by position
- [ ] **Weekly report:** Questionable / Doubtful / Out, with play probabilities (Q ≈ 80%) and a small
      efficiency penalty when a Q player plays
- [ ] **Next man up:** the depth chart promotes the backup; shares re-normalize mid-game and for later weeks
- [ ] **Fantasy side:** IR slots, the injury tag on rosters, inactive players score 0, news ticker line
- [ ] **Validation:** games missed per player-season and in-game exits match 2021–25 within ~10%
- [ ] Setting: injuries on / off / "light" (half rate) for people who hate them

---

## Phase 5: Draft (your #3)

**Showable:** a full mock draft against AI managers, then the drafted rosters going into Week 1.

- [ ] **Projections from the sim itself:** run the season ~1,000× headless → each player's mean, median,
      floor/ceiling and weekly SD under *your* scoring settings. Value over replacement from roster settings.
- [ ] **ADP:** pull a public ADP feed (Sleeper's API already powers NCFL) as the "market"; fall back to sim rank
- [ ] **AI drafters:** pick by value blended with ADP + noise, positional need, and personality
      (Zero-RB, Hero-RB, early-QB, TE-premium, chaos). Positional runs emerge naturally from need.
- [ ] **Draft room UI:** board grid, pick timer, queue, player search & filters, roster panel, auto-pick
- [ ] Snake first; auction second (nomination + bidding AI with budget pacing)
- [ ] **Grades:** post-draft team grades from projected season points, with the uncertainty shown

---

## Phase 6: Lineups & fantasy tracking (your #5)

**Showable:** play a full regular-season week of your league: set a lineup, watch the windows, and see
the matchup scoreboard update live at the bottom (the original vision).

- [ ] **Lineup screen:** start/sit with projections, swap anyone until his own game kicks off (game-time
      lock from the real schedule windows), bye weeks and injury tags shown
- [ ] **Live matchup bar** under the game fields: your score vs your opponent, players yet to play,
      "live" pulses when your guy touches the ball. In Chopped: the live cut line, everyone's projected finish.
- [ ] **League scoreboard:** all matchups (H2H) or the full survival table (Chopped)
- [ ] **Standings & playoffs:** W-L, points for/against, tiebreakers, playoff bracket weeks 15–17
- [ ] **Player pages:** weekly game log, season totals, usage trend, injury history
- [ ] **Transactions log** and **weekly recap** (top performers, the bench points you left, close calls)
- [ ] **AI managers** set lineups by projection with personality noise

---

## Phase 7: Waivers & FAAB (your #4)

**Showable:** a Chopped league where the eliminated team's whole roster hits waivers and the AI bids for it.

- [ ] Free-agent pool view: rank by sim projection, rest-of-season value, trend
- [ ] **FAAB blind bids** processed in the settings' window, with tiebreaks; rolling priority as an option
- [ ] Drops go on waivers for a set period; game-time lock on players whose game has started
- [ ] **AI bidding:** value of the player to *that* team (need, current starter quality), budget pacing,
      personality. Chopped: the number of teams left and their budgets change what a player is worth.
- [ ] **Chopped specifics:** lowest weekly score eliminated (tiebreak by bench points, then a coin flip),
      their roster released to waivers that week, FAAB carries over, survival odds shown each week
- [ ] Trades (later, optional): AI trade evaluation by rest-of-season value

---

## Phase 8: The Chopped strategy paper

**Showable:** a written paper on the portfolio, with the simulator as its appendix.

- [ ] Headless league runner: full Chopped seasons with strategy agents, 10,000+ seasons
- [ ] Questions:
  1. **Variance flips with rank:** when should a team that's safe pick floor, and a team near the cut pick ceiling?
  2. **FAAB timing:** when do you spend into a sequential auction with a shrinking field?
  3. **Surviving this week vs winning the title:** what does each choice cost the other?
  4. **Draft strategy:** does a Chopped league reward a different draft than H2H?
- [ ] Sensitivity checks: projection error, opponent behavior, league size
- [ ] Writing: formal model, results, limits (the sim is the world: say so), reproducible code

---

## Phase 9: Polish & publish

- [ ] **Logos:** NFL logos are trademarks and stay local (git-ignored). Before anything goes public,
      swap in generic team marks (city wordmark + team colors) behind a `useOfficialLogos` switch
- [ ] Portfolio card + static deploy under `docs/` (no backend needed)
- [ ] README: how to run, how the engine works, what's validated
- [ ] Performance: Web Worker for headless sims in the browser (draft projections, Sim rest of week)
- [ ] Mobile layout pass

---

## Anything else I'd add

- **Team defense/special teams (DST) & defensive stats.** The engine doesn't track sacks, takeaways,
  points allowed or return TDs per defense. Needed for DST scoring (Phase 1c/3).
- **Kicker realism.** Per-kicker accuracy and range, not one league curve.
- **Season mode without a league.** Play the 2026 schedule as a spectator: standings, playoff race,
  season stat leaders. Free once Phases 2–3 exist.
- **"What actually happened" overlay.** The schedule already carries real 2026 scores; show sim vs
  actual per game, and per player once real stats are pulled.
- **Determinism.** Every season gets a seed, so a run can be replayed and bugs reproduced.
- **TypeScript decision.** The engine is plain ES modules today (no build step, which is convenient).
  Stay in JS with JSDoc types until the league code gets big, then revisit.
- **Tech debt to clear:** OOB clock rule is approximate; no penalties; punt and kickoff returns are
  distributions only; fourth-down go rate runs ~2 points low in 2025 (a small trend term covers it).

---

## Decisions log

| Date | Decision |
|---|---|
| 2026-12-15 | Fantasy accuracy over game realism |
| 2026-12-15 | Play-level sim shown as a drive chart, no 22-player animation |
| 2026-12-15 | Coaching layer in scope: timeouts, 4th downs, late-game strategy |
| 2026-12-15 | Win probability model dropped (no coaching decision used it) |
| 2026-12-15 | Scorebugs show abbreviations; both end zones painted for the home team |
| 2026-12-16 | Injuries are in scope (reverses the 2026-12-15 "no injuries" call) |

## Open questions

1. Chopped league size: 18 teams like the common format, or let the settings decide with a default?
2. One human manager per league, or local "couch" leagues with several humans?
3. Real 2026 season only, or also fictional seasons (random schedules, rookies generated)?
4. Should real 2026 results ever be used (e.g. start a league mid-season from the real standings)?

---

## Run it

```powershell
.\NFL_Play_Sim\launch_app.bat
```

Or start the server yourself and open http://127.0.0.1:8790/web/ :

```powershell
python -m http.server 8790 --bind 127.0.0.1 --directory NFL_Play_Sim
```
