# NBA Killfeed 🎮

A McCadeP8 project. A Streamlit dashboard that replays every NBA game
possession by possession and scores it like a video game: 33 achievements (18
team, 15 player), each tiered Bronze / Silver / Gold / Platinum, plus the win
rates behind them.

Covers 2017-18 through 2026-27 to date (regular season, play-in, playoffs),
from ESPN play-by-play.

## Definitions

- **Play**: ends with a shot attempt, the last free throw of a trip, or a turnover.
- **Possession**: ends with a defensive rebound, a made shot (or made last free
  throw), a turnover, or the end of a period.
- An offensive rebound keeps the possession alive but starts a new play.

Edge cases: an and-one is one play; technical free throws never start or end a
possession; flagrant and clear-path free throws end the play but the team keeps
the ball; possessions with no shot, free throw or turnover are dropped; a
scoreless end-of-period possession that began with 4 seconds or fewer left
neither extends nor breaks a streak. A shooting foul is credited to whoever
shoots the free throws that follow it.

The parser is checked against the final score of every game. Games whose ESPN
feed does not add up are skipped and listed in `data/processed/build_info.json`.

## Achievements

| Team | Player |
|---|---|
| 🔪 Kill Streak: score on straight possessions | 🎯 Headshot: threes on back-to-back team possessions |
| 🧱 Blockade: straight stops | 😈 Killing Spree: score on straight team possessions |
| 👊 Beat Down: unanswered run | 🎮 Takeover: straight team points |
| 👑 Domination: score-and-stop trips | 🔥 On Fire: straight made field goals |
| ☄️ Airstrike: threes on straight possessions | 🩺 Medic: assists on straight team baskets |
| 🏴‍☠️ Heist: forced turnovers on straight possessions | 🗡️ Assassin: go-ahead scores, weighted by quarter |
| 🧼 Clean Sheet: possessions without a turnover | 👾 Boss Level: huge scoring quarter |
| 🧩 Combo Possession: 4+ points in one trip | 💀 Fatality: dunks |
| 🐉 Boss Quarter: win a quarter big | 🥷 Pickpocket: steals cashed in within 8 live seconds |
| 🍄 Extra Life: second-chance scores | 😤 Nemesis: blocks on the same player |
| ⚡ Speedrun: 7-second scores | 🛡️ Force Field: blocks his team rebounds |
| 🩸 First Blood: how big a lead out of the gate (5-0 up to 30 before they have 10) | ♻️ Respawn: own offensive rebound, then own score |
| 🧟 Back From the Dead: erase a 10+ deficit and take the lead | 💥 Critical Hit: shooting fouls drawn |
| 🏆 Flawless Victory: never trailed, tiered by how early it was put away | 🏹 Quickscope: transition threes within 8 live seconds |
| 🤝 Wombo Combo: straight made baskets, all assisted | 🪖 One-Man Army: score or assist on every trip of a scoring streak |
| ☠️ Serial Killer: Kill Streaks in one game | |
| 🏰 Fortress: Blockades in one game | |
| 🦾 Dominator: Dominations in one game | |

Thresholds live in `killfeed/achievements.py` (`CATALOG`). They were set from
the real distribution so Bronze is common and Platinum is rare. Change a number
there, rebuild, and every tab follows.

## Tabs

Home · Players · Teams · Box Score (score flow with a medal timeline) · Leaders
(with the all-time record book) · Pyramid (XP levels from Newbie to GOAT) ·
Win Rates · Glossary. Every medal shows when it started and ended so the moment
can be looked up.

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
python -m killfeed.build --fetch
```

Pulls newly final games from ESPN and rebuilds what changed. `--all` forces
every season. `update_nightly.bat` runs the same command and logs to `logs/`.
To add a season, extend `SEASONS` in `killfeed/config.py`.

## How ten seasons are stored

About 11,700 games and 2.3 million possessions, so nothing is kept as one big
table:

- `data/raw/` (git-ignored): each finished season is packed into one parquet of
  plays (`plays_YYYY-YY.parquet`). Only the live season keeps per-game files,
  so a nightly update touches a handful of small files.
- `data/processed/season=YYYY-YY/`: that season's medals, possession-by-possession
  scores, and team and player game lines, typed and zstd-compressed (about
  2.5 MB per season).
- `data/processed/alltime_counts.parquet` and `records.parquet`: medals per
  player/team/achievement/tier/season and the top single instances ever. The
  record book and glossary read these instead of scanning ten seasons.

The app loads one season at a time. A finished season is only re-parsed when
the parser or the achievement catalog changes (tracked by a code hash in
`build_info.json`).

## Layout

- `killfeed/fetch.py`: ESPN download, cache, season packing
- `killfeed/possessions.py`: play and possession parser
- `killfeed/achievements.py`: catalog, tiers, detectors
- `killfeed/build.py`: pipeline to parquet
- `app.py`: dashboard
- `tests/`: parser rules on hand-built games
