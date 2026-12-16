"""College football ingest from ESPN's public JSON endpoints (no API key needed).

Produces three tables for a season:
  teams           one row per FBS team (+ a single "FCS" pseudo-team)
  games           one row per game involving at least one FBS team
  team_games      one row per team per completed game (box-score team stats)

Any opponent that isn't FBS (FCS, D-II, ...) is collapsed to team_id "FCS".
Final games are cached on disk forever; unfinished games are re-fetched every run.
"""

from __future__ import annotations

import json
import re
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pandas as pd
import requests

SITE = "https://site.api.espn.com/apis/site/v2/sports/football/college-football"
WEB = "https://site.web.api.espn.com/apis/v2/sports/football/college-football"
CORE = "https://sports.core.api.espn.com/v2/sports/football/leagues/college-football"

FBS_GROUP = 80
FCS_ID = "FCS"
TBD_ID = "TBD"

_session = requests.Session()
_session.headers["User-Agent"] = "summit-rankings/0.1"


# --------------------------------------------------------------------------- http


def get_json(url: str, params: dict | None = None, cache: Path | None = None,
             refresh: bool = False, retries: int = 4) -> dict:
    """GET JSON with retries. If `cache` is given and exists (and not refresh), read it instead."""
    if cache is not None and cache.exists() and not refresh:
        return json.loads(cache.read_text(encoding="utf-8"))
    for attempt in range(retries):
        try:
            r = _session.get(url, params=params, timeout=30)
            if r.status_code == 404:
                return {}
            r.raise_for_status()
            data = r.json()
            break
        except (requests.RequestException, ValueError):
            if attempt == retries - 1:
                raise
            time.sleep(1.5 * (attempt + 1))
    if cache is not None:
        cache.parent.mkdir(parents=True, exist_ok=True)
        cache.write_text(json.dumps(data), encoding="utf-8")
    return data


# --------------------------------------------------------------------------- teams


def fetch_fbs_teams(season: int, cache: Path | None = None) -> pd.DataFrame:
    """FBS teams with conference (and division where one exists) from the standings tree."""
    data = get_json(f"{WEB}/standings", {"group": FBS_GROUP, "season": season}, cache=cache)
    rows: list[dict] = []

    def walk(node: dict, conf: dict | None, division: str | None) -> None:
        if conf is None:  # top-level children are conferences
            conf = {"id": str(node.get("id")), "name": node.get("name"),
                    "abbr": node.get("abbreviation")}
        elif node is not None and node.get("name") != conf["name"]:
            division = node.get("name")
        for entry in node.get("standings", {}).get("entries", []):
            t = entry["team"]
            stats = {s.get("name"): s.get("displayValue") for s in entry.get("stats", [])}
            rows.append({
                "team_id": str(t["id"]),
                "team": t.get("displayName"),
                "school": t.get("location"),
                "mascot": t.get("name"),
                "abbr": t.get("abbreviation"),
                "short_name": t.get("shortDisplayName"),
                "conference_id": conf["id"],
                "conference": conf["name"],
                "conference_abbr": conf["abbr"],
                "division": division,
                "logo": (t.get("logos") or [{}])[0].get("href"),
                "standings_overall": stats.get("overall"),
            })
        for child in node.get("children", []):
            walk(child, conf, division)

    for conf_node in data.get("children", []):
        walk(conf_node, None, None)

    teams = pd.DataFrame(rows).drop_duplicates("team_id")
    teams["is_fbs"] = True
    fcs = pd.DataFrame([{"team_id": FCS_ID, "team": "FCS", "school": "FCS", "mascot": None,
                         "abbr": "FCS", "short_name": "FCS", "conference_id": FCS_ID,
                         "conference": "FCS", "conference_abbr": "FCS", "division": None,
                         "logo": None, "standings_overall": None, "is_fbs": False}])
    return pd.concat([teams, fcs], ignore_index=True)


# --------------------------------------------------------------------------- schedule


def fetch_calendar(season: int) -> list[tuple[int, int]]:
    """[(seasontype, week), ...] for regular season + postseason."""
    data = get_json(f"{SITE}/scoreboard",
                    {"dates": season, "seasontype": 2, "week": 1, "groups": FBS_GROUP, "limit": 500})
    out = []
    for block in data.get("leagues", [{}])[0].get("calendar", []):
        st = int(block["value"])
        if st not in (2, 3):
            continue
        for e in block.get("entries", []):
            wk = int(e["value"])
            if wk == 999:  # ESPN's "all postseason" pseudo-week
                continue
            out.append((st, wk))
    return out


def fetch_week(season: int, seasontype: int, week: int, raw_dir: Path) -> list[dict]:
    cache = raw_dir / "scoreboard" / f"{season}_{seasontype}_{week:02d}.json"
    params = {"dates": season, "seasontype": seasontype, "week": week,
              "groups": FBS_GROUP, "limit": 500}
    data = get_json(f"{SITE}/scoreboard", params, cache=cache)
    events = data.get("events", [])
    # A cached week is only trusted if every game in it was final when cached.
    if cache.exists() and any(not _completed(e) for e in events):
        data = get_json(f"{SITE}/scoreboard", params, cache=cache, refresh=True)
        events = data.get("events", [])
    return events


def _completed(event: dict) -> bool:
    st = event["competitions"][0]["status"]["type"]
    return bool(st.get("completed")) or st.get("name") in ("STATUS_CANCELED", "STATUS_POSTPONED")


def _to_int(x):
    try:
        return int(float(x))
    except (TypeError, ValueError):
        return None


def parse_event(event: dict, fbs_ids: set[str]) -> dict | None:
    comp = event["competitions"][0]
    sides = {c["homeAway"]: c for c in comp["competitors"]}
    if set(sides) != {"home", "away"}:
        return None
    status = comp["status"]["type"]
    row = {
        "game_id": str(event["id"]),
        "season": event["season"]["year"],
        "season_type": "regular" if event["season"]["type"] == 2 else "postseason",
        "week": (event.get("week") or {}).get("number"),
        "start_utc": event.get("date"),
        "status": status.get("name"),
        "completed": bool(status.get("completed")),
        "neutral_site": bool(comp.get("neutralSite")),
        "conference_game": bool(comp.get("conferenceCompetition")),
        "notes": "; ".join(n.get("headline", "") for n in comp.get("notes", []) if n.get("headline")) or None,
        "venue": (comp.get("venue") or {}).get("fullName"),
        "venue_city": ((comp.get("venue") or {}).get("address") or {}).get("city"),
        "venue_state": ((comp.get("venue") or {}).get("address") or {}).get("state"),
        "attendance": comp.get("attendance") or None,
    }
    fbs_count = 0
    for side in ("home", "away"):
        c = sides[side]
        t = c.get("team", {})
        orig_id = str(t.get("id", ""))
        name = t.get("displayName") or "TBD"
        if orig_id in fbs_ids:
            team_id, fbs_count = orig_id, fbs_count + 1
        elif name == "TBD" or orig_id in ("", "-1", "-2"):
            team_id = TBD_ID
        else:
            team_id = FCS_ID
        lines = c.get("linescores") or []
        row.update({
            f"{side}_id": team_id,
            f"{side}_orig_id": orig_id or None,
            f"{side}_name": name,
            f"{side}_pts": _to_int(c.get("score")) if row["completed"] else None,
            f"{side}_ap_rank": (c.get("curatedRank") or {}).get("current") if
                               (c.get("curatedRank") or {}).get("current", 99) <= 25 else None,
            f"{side}_q_scores": ",".join(str(_to_int(ls.get("value"))) for ls in lines) or None,
            f"{side}_color": t.get("color"),
            f"{side}_alt_color": t.get("alternateColor"),
        })
    has_tbd = TBD_ID in (row["home_id"], row["away_id"])
    if fbs_count == 0 and not has_tbd:
        return None  # e.g. FCS-only bowls (Celebration Bowl)
    if row["completed"]:
        row["margin_home"] = row["home_pts"] - row["away_pts"]
        row["overtime"] = len((sides["home"].get("linescores") or [])) > 4
    return row


# --------------------------------------------------------------------------- odds + box


def _num(v):
    if v is None:
        return None
    if isinstance(v, dict):
        v = v.get("american", v.get("alternateDisplayValue"))
    try:
        s = str(v).replace("+", "")
        return 0.0 if s.upper() in ("EVEN", "PK", "PICK") else float(s)
    except ValueError:
        return None


def fetch_odds(game_id: str, completed: bool, raw_dir: Path) -> dict:
    """Pregame lines (open + close) from the top-priority provider. Home-team perspective."""
    cache = raw_dir / "odds" / f"{game_id}.json" if completed else None
    data = get_json(f"{CORE}/events/{game_id}/competitions/{game_id}/odds", cache=cache)
    # ESPN's "Live Odds" feed holds in-game lines (e.g. 102.5 totals) and sorts first: skip it.
    items = [i for i in data.get("items", [])
             if "live" not in i.get("provider", {}).get("name", "").lower()]
    items.sort(key=lambda i: i.get("provider", {}).get("priority", 99))
    if not items:
        return {}
    it = items[0]
    home, away = it.get("homeTeamOdds", {}), it.get("awayTeamOdds", {})
    out = {"line_provider": it.get("provider", {}).get("name")}
    for when in ("open", "close"):
        h = home.get(when, {}) or {}
        tot = (it.get(when) or {}).get("total")
        out[f"spread_home_{when}"] = _num(h.get("pointSpread"))
        out[f"total_{when}"] = _num(tot)
        out[f"ml_home_{when}"] = _num(h.get("moneyLine"))
        out[f"ml_away_{when}"] = _num((away.get(when) or {}).get("moneyLine"))
    # Fallbacks when ESPN only has the flat current numbers.
    if out.get("spread_home_close") is None and it.get("spread") is not None:
        out["spread_home_close"] = float(it["spread"])
    if out.get("total_close") is None and it.get("overUnder") is not None:
        out["total_close"] = float(it["overUnder"])
    return out


_PAIR_NAMES = {
    "thirdDownEff": ("third_down_conv", "third_down_att"),
    "fourthDownEff": ("fourth_down_conv", "fourth_down_att"),
    "completionAttempts": ("pass_comp", "pass_att"),
    "totalPenaltiesYards": ("penalties", "penalty_yards"),
}


def _snake(name: str) -> str:
    return re.sub(r"(?<!^)(?=[A-Z])", "_", name).lower()


def parse_box(summary: dict, game_id: str, fbs_ids: set[str]) -> list[dict]:
    rows = []
    for t in (summary.get("boxscore") or {}).get("teams", []):
        orig = str(t["team"]["id"])
        row = {"game_id": game_id, "team_id": orig if orig in fbs_ids else FCS_ID,
               "orig_team_id": orig, "home_away": t.get("homeAway")}
        for s in t.get("statistics", []):
            name, val = s.get("name"), s.get("displayValue")
            if name in _PAIR_NAMES:
                a, b = re.split(r"[-/]", val, maxsplit=1) if val and re.search(r"[-/]", val) else (None, None)
                row[_PAIR_NAMES[name][0]], row[_PAIR_NAMES[name][1]] = _to_int(a), _to_int(b)
            elif name == "possessionTime":
                m, _, sec = (val or "").partition(":")
                row["possession_sec"] = _to_int(m) * 60 + _to_int(sec) if m and sec else None
            else:
                try:
                    row[_snake(name)] = float(val)
                except (TypeError, ValueError):
                    row[_snake(name)] = None
        rows.append(row)
    return rows


def fetch_game_detail(game: dict, raw_dir: Path, fbs_ids: set[str]) -> tuple[dict, list[dict]]:
    gid, done = game["game_id"], game["completed"]
    if TBD_ID in (game["home_id"], game["away_id"]):
        return {}, []
    odds = fetch_odds(gid, done, raw_dir)
    box = []
    if done:
        summary = get_json(f"{SITE}/summary", {"event": gid}, cache=raw_dir / "summary" / f"{gid}.json")
        box = parse_box(summary, gid, fbs_ids)
    return odds, box


# --------------------------------------------------------------------------- overrides

OVERRIDES = Path(__file__).resolve().parents[1] / "config" / "line_overrides_cfb.csv"


def apply_line_overrides(games_df: pd.DataFrame, path: Path = OVERRIDES) -> pd.DataFrame:
    """Hand-entered lines win over ESPN's. Blank cells in the CSV leave ESPN's value alone."""
    if not path.exists():
        return games_df
    ov = pd.read_csv(path, dtype={"game_id": str})
    games_df = games_df.copy()
    for col in ("spread_home_close", "total_close"):
        if col not in games_df:
            games_df[col] = float("nan")
    for _, r in ov.iterrows():
        mask = games_df.game_id == r.game_id
        for col in ("spread_home_close", "total_close"):
            if col in ov and pd.notna(r[col]):
                games_df.loc[mask, col] = float(r[col])
        games_df.loc[mask, "line_source"] = "manual"
    if "line_source" in games_df:
        games_df["line_source"] = games_df["line_source"].fillna(
            games_df["line_provider"].where(games_df["line_provider"].notna()))
    return games_df


# --------------------------------------------------------------------------- pipeline


ODDS_COLS = ["line_provider"] + [f"{k}_{w}" for w in ("open", "close")
                                  for k in ("spread_home", "total", "ml_home", "ml_away")]


def _reuse(known: tuple[pd.DataFrame, pd.DataFrame] | None) -> dict[str, tuple[dict, list[dict]]]:
    """Odds and box rows for games already final in last run's parquet files, so a fresh
    machine (the nightly GitHub job, with no raw cache) only pulls games that are new."""
    if known is None:
        return {}
    games, team_games = known
    if games.empty or "completed" not in games:
        return {}
    done = games[games.completed.fillna(False).astype(bool)]
    box = {gid: grp.drop(columns=["season", "opponent_id"], errors="ignore").to_dict("records")
           for gid, grp in team_games.groupby("game_id")} if not team_games.empty else {}
    cols = [c for c in ODDS_COLS if c in done]
    out = {}
    for r in done.to_dict("records"):
        if r["game_id"] in box:
            odds = {c: r[c] for c in cols if pd.notna(r[c])}
            out[r["game_id"]] = (odds, box[r["game_id"]])
    return out


def collect_season(season: int, raw_dir: Path, workers: int = 8, log=print,
                   known: tuple[pd.DataFrame, pd.DataFrame] | None = None):
    teams = fetch_fbs_teams(season)
    fbs_ids = set(teams.loc[teams.is_fbs, "team_id"])
    log(f"{season}: {len(fbs_ids)} FBS teams across {teams.loc[teams.is_fbs, 'conference'].nunique()} conferences")

    games = []
    for st, wk in fetch_calendar(season):
        events = fetch_week(season, st, wk, raw_dir)
        parsed = [g for g in (parse_event(e, fbs_ids) for e in events) if g]
        games.extend(parsed)
        log(f"  {'reg' if st == 2 else 'post'} wk {wk:>2}: {len(parsed):>3} games")
    games_df = pd.DataFrame(games).drop_duplicates("game_id")
    # Bowls / CFP enter the data only once they've been played; no future postseason schedule.
    future_post = (games_df.season_type == "postseason") & ~games_df.completed
    games_df = games_df[~future_post].reset_index(drop=True)
    log(f"  dropped {int(future_post.sum())} unplayed postseason games")

    reuse = _reuse(known)
    log(f"  reusing {sum(g in reuse for g in games_df.game_id)} finished games from the last run")
    with ThreadPoolExecutor(max_workers=workers) as pool:
        details = list(pool.map(lambda g: reuse[g["game_id"]] if g["completed"] and g["game_id"] in reuse
                                else fetch_game_detail(g, raw_dir, fbs_ids),
                                games_df.to_dict("records")))
    odds_df = pd.DataFrame([{"game_id": g, **o} for g, (o, _) in zip(games_df.game_id, details) if o])
    if not odds_df.empty:
        games_df = games_df.merge(odds_df, on="game_id", how="left")
    team_games = pd.DataFrame([r for _, box in details for r in box])

    games_df = apply_line_overrides(games_df)

    conf = teams.set_index("team_id")["conference"]
    for side in ("home", "away"):
        games_df.insert(games_df.columns.get_loc(f"{side}_name") + 1, f"{side}_conference",
                        games_df[f"{side}_id"].map(conf))
    if "spread_home_close" in games_df and "margin_home" in games_df:
        # Nullable booleans: NA = no line, not played, or a push.
        ats = games_df["margin_home"] + games_df["spread_home_close"]
        games_df["home_covered"] = (ats > 0).astype("boolean").mask(ats.isna() | (ats == 0))
        tot = games_df["home_pts"] + games_df["away_pts"]
        ou = tot - games_df["total_close"]
        games_df["went_over"] = (ou > 0).astype("boolean").mask(ou.isna() | (ou == 0))

    if not team_games.empty:
        side_cols = games_df.set_index("game_id")
        team_games["season"] = season
        team_games["opponent_id"] = [
            side_cols.at[g, "away_id"] if ha == "home" else side_cols.at[g, "home_id"]
            for g, ha in zip(team_games.game_id, team_games.home_away)]
        lead = ["season", "game_id", "team_id", "orig_team_id", "home_away", "opponent_id"]
        team_games = team_games[lead + [c for c in team_games.columns if c not in lead]]

    games_df = games_df.sort_values(["start_utc", "game_id"]).reset_index(drop=True)
    return teams, games_df, team_games
