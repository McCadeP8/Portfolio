# NFL Play Sim

**McCade's Fantasy Football · Play Sim.** A play-by-play NFL simulator you watch on a drive chart.
Pick a slate of 1–10 games, or play a real week of the 2026 schedule window by window. Every snap is
drawn on its own field, and fantasy points pile up as the games run.

It is the engine for a bigger project, a fantasy football league played inside a simulated season
(draft, waivers, lineups, Chopped elimination), and for a Monte Carlo study of Chopped-league strategy.
The roadmap is in [Plan.md](Plan.md).

> **The one rule:** accurate fantasy numbers beat accurate football. A game result can be a little off;
> a player's weekly fantasy distribution can't.

---

## Run it

No build step and no install for the viewer: it's plain HTML and JavaScript, served as static files.

**Windows:** double-click `launch_app.bat`. It starts a local server if one isn't running and opens
http://127.0.0.1:8790/web/.

**Any OS:** run this from the `NFL_Play_Sim` folder, then open http://127.0.0.1:8790/web/

```bash
python -m http.server 8790 --bind 127.0.0.1
```

The model files in `params/` are committed, so the viewer works on a fresh clone. Team logos are not
(see [Logos](#logos)). Run `python fit/pull_teams.py` once to download them.

### Using the viewer

| Control | What it does |
|---|---|
| Mode dropdown | **Custom slate**, or a 2026 week (the upcoming week is marked "(next)") |
| Games 1–10 | Number of fields on screen (custom slate); the grid resizes to fit the window |
| Team pickers | Choose each matchup; **New slate** shuffles them |
| Start / Pause | Run or stop all games |
| Speed | 5s, 2s or 0.7s per play, or Fast |
| Skip | Finish the games on screen instantly |
| Sim rest of week | Week mode: finish every game left in the week, including windows you skipped |

In week mode, games that kick off within 30 minutes of each other share a window (Thursday night,
Sunday early, Sunday late, SNF, MNF…). When one window ends the next one loads. Below the fields are
the scoreboard (simulated score next to the real one, once the game has been played) and the fantasy
leaders for the window and the week.

---

## How the engine works

`web/engine.js` simulates one game; `web/season.js` plays a schedule with it, week by week, carrying
injuries and depth-chart changes forward. `createGame(P, G, home, away, seed, opts)` returns a game whose `next()`
plays one event (a snap, a kick, a timeout, the end of a quarter) and returns it with the game state
before and after, a text description and the fantasy points scored. It has no DOM code, so the browser
and Node both run it. A seed (mulberry32) makes every game repeatable.

Each snap goes through four steps:

1. **Play call:** pass or run, from a logistic regression on down, distance, field position, score,
   clock and timeouts, plus a per-team pass-rate offset (fit on 2021–2024).
2. **Player:** the QB runs it his share of the time; otherwise a position group (RB/WR/TE) is picked by
   the team's split, then a player by his usage weight among the players active today. Weights are a
   player's share *when he plays*, fit across all of 2025 at once (so a backup's spot starts don't
   inflate him), with red-zone multipliers for goal-line backs and end-zone targets.
3. **Outcome:** yards come from real distributions (2023–2025), split by play type: runs, scrambles,
   sacks, throwaways, air yards, completion and interception rates by depth, and yards after catch.
   They're scaled by the player's ratings, his QB, his team's offense, the opposing defense and the
   offense's form that day. Inside the 20, passes use real TD and completion rates by distance and
   position; inside the 10, runs use real goal-line TD rates (QB sneaks included).
   Each game also draws a pace (more or fewer snaps for both teams), a scoring environment both
   offenses share, separate passing and rushing form, and a pass-heavy or run-heavy game plan, sized so
   game-to-game spread and same-game correlations match 2021–25.
4. **Clock & coaching:** clock runoff depends on the play and the situation, then the coaching layer
   decides what happens next.

The **coaching layer** covers:
- 4th downs (go / field goal / punt), from a model fit on real decisions, with late-game overrides
- timeouts to stop the clock, including saving them around the two-minute warning
- kneel-downs and spikes, the two-minute drill and hail marys
- 2-point tries from a score chart, onside kicks, end-of-half field goals
- current overtime rules (both teams get a possession)

**Fantasy scoring** is PPR, kickers included, and is tallied as each play happens.

**Injuries.** Each player in a lineup gets hurt with his position's per-game rate (about 5% for a
regular). Most finish the game and miss time after; about a quarter go down on a touch and leave, and
the next man up takes the snaps. `season.js` samples how many games the injury costs from real
2021–25 absences (median 2, 14–21% season-ending) and keeps the player out until he's back. QB starters
can also be benched, mostly after a bad game. How many RBs, WRs and TEs get the ball also varies game
to game, as it does in real games.

### What's been checked

The calibration simulates 2025 a hundred times and compares it with real 2025
(`calibration/report_2025.md`):

| Check | Result |
|---|---|
| Weekly k-th best score by position (QB1–18, RB1–36, WR1–48, TE1–18) | all within ±7% |
| League totals per team-game (replay of who really played) | within 2%; TDs −2%, INTs +2% |
| League totals per team-game (season mode, simulated injuries) | within 5%; fantasy points −3% |
| Season totals by positional rank | mostly within ±10% |
| Player points per game, sim vs real (200 regulars) | correlation 0.94 replay, 0.92 season mode |
| Week-to-week spread (CV) | QB 0.50–0.53 vs 0.55; RB/WR/TE within 0.04 |
| Boom/bust (weeks ≥20 / <5 points) | within 4 points for every position |
| Stacks: QB–WR1, QB–RB1, QB–opposing QB | 0.38 vs 0.38, 0.14 vs 0.10, 0.16 vs 0.15 |
| TDs by position per team-game (replay) | RB 0.89 vs 0.88, WR 0.89 vs 0.89, TE 0.41 vs 0.43 |
| Games played by top players | QB 13.3 vs 13.0, RB 14.7 vs 14.7, WR 14.5 vs 14.1 |
| League game numbers | 121 scrimmage plays (SD 8.5 vs 8.6), 57% pass rate, 21 points per team |

Known gaps: RB1 vs the opposing QB correlates 0.00 in the sim vs 0.11 in 2025 (but 0.00–0.07 in
2022–24, so mostly noise); the top TE (McBride's 2025) can't be reached; QBs still bust a little
less (8% of weeks under 5 points vs 12%); team scoring spread is narrower than one real season's;
ratings and the test are both 2025 (a true out-of-sample backtest is still to do). See
[Plan.md](Plan.md), Phase 1.

---

## Rebuild the data

Only needed to refit the models or refresh the data. Needs Python 3.10+.

```bash
pip install -r requirements.txt
python fit/pull_data.py          # nflverse play-by-play 2021–2025 → data/ (~120 MB, git-ignored)
python fit/pull_player_data.py   # weekly player stats, injury reports, snap counts 2021–2025 → data/raw/
python fit/fit_models.py         # play-call + 4th-down models → params/params.json, params/fit_report.json
python fit/build_game_params.py  # outcomes, special teams, clock, rosters, depth, defenses → params/game.json
python fit/fit_injuries.py       # injury rates, games missed, QB benchings → params/game.json (injuries)
python fit/pull_teams.py         # names, colors → params/teams.json; logos → web/logos/
python fit/pull_schedule.py      # 2026 schedule with kickoff times → params/schedule_2026.json
python fit/pull_schedule.py --season 2025   # the season the calibration replays
```

`build_game_params.py` keeps the `offense`, `qb_pass`, `qb_td` and `injuries` sections when it rebuilds `game.json`.

### Calibration

```bash
python calibration/build_avail.py           # who really played each 2025 game → data/sim/avail_2025.json
node sim/run_season.mjs 30 --avail          # replay real availability (engine only)
python calibration/fit_team_offense.py      # fold team offense strength into game.json; repeat these two 2–3×
node sim/run_season.mjs 100 --avail && python calibration/compare.py --tag _avail   # engine check
node sim/run_season.mjs 100 && python calibration/compare.py                         # full seasons with injuries
```

Reports land in `calibration/report_2025.md` (seasons with injuries) and `report_2025_avail.md`
(real availability). Simulated lines go to `data/sim/` (git-ignored).

Data comes from [nflverse](https://github.com/nflverse): play-by-play from nflverse-data releases,
teams and logos from its team table, and the schedule from nflverse/nfldata.

The features in `fit/features.py` are rebuilt by hand in `web/engine.js`. If you change a formula in one,
change it in the other.

### Headless checks (Node 18+)

```bash
node web/headless_check.mjs 1000        # 1,000 random games → league averages (add --log for play-by-play)
node web/headless_week.mjs              # whole 2026 schedule → summary
node web/headless_week.mjs 16           # one week, printed window by window
```

---

## Layout

```
NFL_Play_Sim/
├── Plan.md                 roadmap: validation, rosters, league settings, injuries, draft, waivers…
├── launch_app.bat          start the server and open the viewer
├── requirements.txt
├── fit/                    Python: pull data, fit models, injuries, write params/
├── sim/run_season.mjs      headless season runner (N seasons → per-player weekly lines)
├── calibration/            compare sim vs real, fit team offense, the reports
├── params/                 committed model + data files the engine reads
│   ├── params.json         play-call and 4th-down coefficients, team offsets
│   ├── game.json           outcomes, special teams, clock, rosters, depth, defense, offense, injuries
│   ├── teams.json          names, nicknames, colors
│   ├── schedule_2026.json  272 games with dates and kickoff times (ET)
│   ├── schedule_2025.json  last season, with real scores (used by the calibration)
│   └── fit_report.json     out-of-sample test results
├── data/                   downloaded play-by-play (git-ignored)
└── web/
    ├── index.html, style.css, app.js   the viewer (tiles, week windows, scoreboard, fantasy)
    ├── engine.js           the game simulator (no DOM, runs in Node too)
    ├── season.js           plays a schedule week by week: injuries, benchings, next man up
    ├── field.js            SVG field, end zones, goalposts, logos
    ├── endzones.html       dev page: all 32 end zones with an overlap test
    ├── headless_*.mjs      Node checks
    └── logos/              team logos (git-ignored)
```

## Logos

NFL team logos are trademarks. `fit/pull_teams.py` downloads them for local use only and they are
git-ignored. Before anything here is published, they get swapped for generic team marks (Plan.md, Phase 9).

## Status

Phase 0 (the engine and the viewer) is done. Phase 1 (validation) is mostly done and injuries are in.
Next: 2026 rosters and depth charts, then league settings. See [Plan.md](Plan.md) for the roadmap.
