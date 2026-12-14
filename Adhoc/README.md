# Ad-hoc analysis

One-off social media pieces. Each is a frozen snapshot; the published copies live in `docs/adhoc/` and show up under "Quick hits" in the Analysis section of the portfolio site (one row, newest first; set each card's `data-date` and the page sorts them).

| Folder | What | Notes |
|---|---|---|
| `Stafford_Losses/` | One pill per Matthew Stafford regular-season loss (2009–), colored by opponent; 124th loss passes Testaverde (123) for the QB record; 29 teams have beaten him | `"/c/Program Files/R/R-4.4.3/bin/Rscript.exe" stafford_losses.R` from this folder (nflverse schedules + weekly player stats → HTML → PNG). The Dec. 13, 2026 loss at SF is entered by hand in `TODAY` (fill `pf`/`pa` once known; ignored once nflverse scores it). Rendered Dec 13, 2026. |
| `NFL_Stadium_Points/` | Points every team has scored at every stadium since 2002: true home games by building (stacked bars) and a team × road venue heat map. Hook: Bills have 7 points in 3 games at Lambeau | `"/c/Program Files/R/R-4.4.3/bin/Rscript.exe" stadium_points.R` from this folder (`prep.R` builds the venue crosswalk and fixes the 2025 international venues nflverse mislabels). Rendered Dec 13, 2026 (through Dec 10). Published as `docs/adhoc/nfl_road_stadiums.png` (card image) and `nfl_home_stadiums.png` (linked from the card). |
| `NFL_Division_Sweeps/` | The five NFL divisions to go 14-2 against another division since 2002, plus the 13-3s; team records and point diff in those games | `"/c/Program Files/R/R-4.4.3/bin/Rscript.exe" division_sweeps.R` from this folder (nflfastR schedules → HTML → PNG via webshot2). Rendered Dec 6, 2026 (through Week 13). |
| `Jay_Hill_Defense/` | Points allowed per game vs record, every FBS team 2023–2026; Jay Hill's BYU and Michigan defenses highlighted | `python fetch_games.py` (ESPN scoreboard API → `games.csv`), then `python jay_hill_scatter.py`. Rendered Dec 3, 2026 (Army–Navy not yet played). |
| `Jazz_Last100_3PA/` | Jazz rolling 3P% (last 100 3PA) vs opponents and the other 29 teams | `python jazz_3p_gif.py` from this folder; reads `SBC_Streamlit/data_snapshots`. Last rendered Dec 1, 2026 (through Nov 29). |
| `RSL_Path_to_Playoffs/` | 2026 MLS West race and Decision Day, minute by minute | Video and final frame only; the script wasn't saved. |
