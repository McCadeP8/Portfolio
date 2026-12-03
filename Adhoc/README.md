# Ad-hoc analysis

One-off social media pieces. Each is a frozen snapshot; the published copies live in `docs/adhoc/` and show up in the "Ad-hoc analysis" section of the portfolio site.

| Folder | What | Notes |
|---|---|---|
| `Jay_Hill_Defense/` | Points allowed per game vs record, every FBS team 2023–2026; Jay Hill's BYU and Michigan defenses highlighted | `python fetch_games.py` (ESPN scoreboard API → `games.csv`), then `python jay_hill_scatter.py`. Rendered Dec 3, 2026 (Army–Navy not yet played). |
| `Jazz_Last100_3PA/` | Jazz rolling 3P% (last 100 3PA) vs opponents and the other 29 teams | `python jazz_3p_gif.py` from this folder; reads `SBC_Streamlit/data_snapshots`. Last rendered Dec 1, 2026 (through Nov 29). |
| `RSL_Path_to_Playoffs/` | 2026 MLS West race and Decision Day, minute by minute | Video and final frame only; the script wasn't saved. |
