"""Pull every FBS regular-season game 2023-2026 from ESPN's public scoreboard API.

Writes games.csv (one row per team-game). Run from this folder: python fetch_games.py
"""
import csv, time, requests

URL = "https://site.api.espn.com/apis/site/v2/sports/football/college-football/scoreboard"
SEASONS = [2023, 2024, 2025, 2026]
# ESPN conference ids for FBS: ACC, Big 12, Big Ten, SEC, Pac-12, C-USA, MAC, MWC, Ind, Sun Belt, American
FBS_CONF = {"1", "4", "5", "8", "9", "12", "15", "17", "18", "37", "151"}

rows, seen = [], set()
for season in SEASONS:
    for week in range(0, 17):
        r = requests.get(URL, params={"groups": 80, "seasontype": 2, "week": week,
                                      "dates": season, "limit": 400}, timeout=30)
        r.raise_for_status()
        for e in r.json().get("events", []):
            if e["id"] in seen:
                continue
            seen.add(e["id"])
            c = e["competitions"][0]
            if not c["status"]["type"]["completed"]:
                continue
            notes = " ".join(n.get("headline", "") for n in c.get("notes", []))
            champ = "championship" in notes.lower()
            t = c["competitors"]
            for me, opp in ((t[0], t[1]), (t[1], t[0])):
                rows.append(dict(season=season, week=week, date=e["date"], game_id=e["id"],
                                 team_id=me["team"]["id"], team=me["team"]["location"],
                                 conf_id=me["team"].get("conferenceId", ""),
                                 fbs=me["team"].get("conferenceId", "") in FBS_CONF,
                                 opp=opp["team"]["location"], pf=int(me["score"]),
                                 pa=int(opp["score"]), conf_champ=champ, notes=notes))
        time.sleep(0.2)
    print(season, sum(r["season"] == season for r in rows), "team-games")

with open("games.csv", "w", newline="", encoding="utf-8") as f:
    w = csv.DictWriter(f, fieldnames=list(rows[0]))
    w.writeheader(); w.writerows(rows)
