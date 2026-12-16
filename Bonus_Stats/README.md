# Bonus Stats 🚦

A McCadeP8 project. A Streamlit dashboard on the NBA bonus: every team foul since
2017-18 tracked play by play, so you can see who lives at the line once the
opponent is in the penalty, who keeps their own team out of it, what late-game
intentional fouling does to the numbers, and how many wins it all adds up to.

Covers 2017-18 through 2026-27 to date (regular season, play-in, playoffs):
about 11,900 games and 48,000 bonus trips, from the same ESPN play-by-play cache
as [NBA Kill Feed](../NBA_Killfeed).

## The rules (NBA Rule 12-B)

- **Penalty:** 4 team fouls in a quarter, 3 in an overtime period.
- **2:00 rule:** a team under the limit entering the last two minutes of a period
  gets one foul free; its second foul inside 2:00 is penalized.
- **The bonus:** a common or loose-ball foul by a team in the penalty means two
  free throws. The NBA has no one-and-one.
- **Team fouls:** personal, shooting, loose-ball, take and transition-take,
  away-from-play, inbound, clear-path, flagrant, punching. **Not** team fouls:
  offensive fouls and charges, technicals, double personal fouls.
- Shooting, flagrant, clear-path, away-from-play and transition-take fouls carry
  their own free throws, so they add to the count but are never bonus trips.

## The light

| Color | Meaning (for the team on offense) |
|---|---|
| 🟢 Green | Has been to the line on a bonus trip this period |
| 🟡 Yellow | Opponent is in the penalty, no bonus free throws yet |
| 🔴 Red | Opponent is under the limit (3 or fewer fouls, 2 or fewer in OT) |

The **defense view** shows a team's opponent's light, so red there means discipline.

## Tabs

- **Bonus Board:** 30-row stacked bars of green / yellow / red time, offense or
  defense, as a season by quarter (full game, Q1 to Q4, optional OT) or game by
  game (one skinny bar per game). A minute-by-minute heat map shows when the
  bonus arrives. "Zoom to bonus time" hides red to compare the rest up close.
- **Foul Magnets:** bonus trips drawn, FTA, FTM, FT%, points added over a side-out,
  trips per 36 bonus minutes, and a volume vs. finishing scatter.
- **Bonus Minutes:** each player's share of minutes with his team in the bonus vs.
  his team's share in the same games, and team scoring with him on in and out of it.
- **Keep 'Em Out:** team fouls per 36, fouls that put the team in the penalty,
  bonus trips given, and opponent-bonus on/off.
- **Endgame:** the intentional-foul adjustment, who fouls to extend, who gets
  hacked, and how the adjustment reshuffles the leaderboard.
- **Team Lab:** one team in detail: ranks, quarter by quarter vs. league, when the
  penalty hits, every game as a minute-by-minute strip, offense by bonus state,
  the roster, and the bottom line. Opens on the Jazz.
- **Wins Added:** bonus value in wins, for teams (offense + defense) and players
  (drawn minus given), plus ten-season league trends.
- **Rulebook:** definitions, method and data quality by season.

Links can be shared with `?season=2025-26&games=playoffs&team=OKC&adjust=off`.

## Method

- **Lineups:** rebuilt from substitutions. Each period's starters are whoever acts
  or subs out before subbing in. When ESPN drops a substitution, a player who
  records an action while "on the bench" is put back in, replacing whoever has
  gone longest without one. Player minutes reconcile to five on the floor to
  within 0.05% of all game time.
- **Foul count:** rebuilt from the feed. If a common foul brings two free throws
  while the count says the team is under the limit (ESPN left a foul out), the
  team is moved into the penalty right there. That happens on under 1% of trips,
  except 2017-18 (4%), whose feed is missing more foul rows.
- **Bonus trip value:** the trip's free throws plus any putback after a missed
  second, minus the **side-out baseline**: what the fouled team scored on the rest
  of the possession after a common foul before the penalty (about 1.05 to 1.13
  points depending on the season).
- **Wins:** bonus points over that baseline, converted at the slope of wins on
  point differential over every 82-game team-season in the data (about 35 points
  per win, r = 0.96). League-wide it sums to zero.
- **Intentional fouls:** a bonus trip in Q4 or OT inside the final 2:00 with the
  fouling team trailing by 1 to 10, or leading by 3 inside 12 seconds. On by
  default; switch it off or change the window in the sidebar. The defaults live
  in `bonus/rules.py`.
- Games whose play-by-play doesn't add up to the final score are skipped (49 of
  ~11,900) and listed in `data/processed/build_info.json`.

## Run it

```bash
pip install -r requirements.txt
```

```bash
streamlit run app.py
```

Or double-click `launch_app.bat`.

## Update data

```bash
python -m bonus.build --fetch
```

Pulls newly final games with Kill Feed's fetcher (into `../NBA_Killfeed/data/raw`)
and rebuilds what changed. `--all` rebuilds every season; `--season 2025-26`
rebuilds one. `update_nightly.bat` runs the same thing and logs to `logs/`. The
GitHub Actions job `bonus-stats-nightly.yml` does it every morning after the Kill
Feed job.

## Tests

```bash
python tests/test_rules.py
```

Hand-built games check the penalty, the 2:00 rule, OT, which fouls count, the
missing-foul correction, lineup minutes and the intentional window.

## Layout

- `bonus/rules.py`: team-foul rules and the intentional window
- `bonus/parse.py`: one game to bonus states, lineups, fouls and trips
- `bonus/build.py`: seasons to parquet, side-out baseline, points-per-win fit
- `bonus/metrics.py`: everything the dashboard computes
- `app.py`: dashboard
- `data/processed/season=YYYY-YY/`: `segments` (bonus light by stretch of game
  clock), `team_state`, `player_games`, `fouls`, `games` (about 1 MB a season)
