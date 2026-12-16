"""Team names, nicknames, colors and logos from nflverse -> params/teams.json + web/logos/<ABBR>.png.

Logos are NFL trademarks: they are downloaded for local use only and git-ignored.

Usage: python fit/pull_teams.py
"""
from __future__ import annotations

import json
import urllib.request
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
URL = "https://github.com/nflverse/nflverse-data/releases/download/teams/teams_colors_logos.csv"

if __name__ == "__main__":
    codes = json.loads((ROOT / "params" / "game.json").read_text())["teams"].keys()
    t = pd.read_csv(URL).drop_duplicates("team_abbr").set_index("team_abbr")
    logos = ROOT / "web" / "logos"
    logos.mkdir(parents=True, exist_ok=True)
    out = {}
    for c in codes:
        r = t.loc[c]
        col = lambda k: r[k] if isinstance(r[k], str) else r["team_color2"]
        out[c] = {"name": r["team_name"], "nick": r["team_nick"], "color": r["team_color"],
                  "color2": r["team_color2"], "color3": col("team_color3")}
        dest = logos / f"{c}.png"
        if not dest.exists():
            urllib.request.urlretrieve(r["team_logo_espn"], dest)
    (ROOT / "params" / "teams.json").write_text(json.dumps(out, indent=1))
    print(f"{len(out)} teams, logos in {logos}")
