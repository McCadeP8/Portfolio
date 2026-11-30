# NBA State Lab

A Streamlit dashboard that measures how consistent or chaotic each NBA coach's
rotation is, using ESPN play-by-play for 2025-26 and 2026-27.

## How it works

Each regulation minute becomes a grid of who was on the floor. Every game is
compared with the team's previous 10 games, weighted by win-probability leverage
so garbage time barely counts. Unavailable players, foul trouble, early exits,
new players and returning players are excused, and a league-wide regression
removes the remaining forced context. 100 is league average; higher means more
chaotic.

ESPN omits between-period substitutions, so each period's opening lineup is
inferred from the play-by-play. `manifest.json` records how closely rebuilt
minutes match the box score.

## Setup

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

## Update data

```powershell
python -m nba_state_lab.pipeline            # all seasons
python -m nba_state_lab.pipeline --nightly  # newly final games this season
```

The pipeline is resumable. Trimmed ESPN responses are cached in `data/raw/`.
`update_nightly.bat` is run nightly by the Windows Task Scheduler task
"NBA State Lab Nightly Update"; output goes to `logs/nightly_update.log`.

## Run the app

Double-click `launch_app.bat`, or:

```powershell
streamlit run app.py --server.port 8518
```

## Tests

```powershell
python -m unittest discover -s tests -t .
```

## Data notes

- ESPN has no historical injury reports and its did-not-play reason is always
  "COACH'S DECISION". A regular listed as did-not-play is left out of the score
  and counted as an unclear DNP.
- Some 2025-26 playoff games return a 404 from ESPN and are absent. The rankings
  use the regular season only.
- The nightly job uses team schedules because ESPN's daily scoreboard returns
  empty bodies for some dates that had games.
