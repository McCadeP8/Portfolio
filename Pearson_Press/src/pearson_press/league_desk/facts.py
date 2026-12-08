"""The league desk's fact sheet: everything a story may say about the SBC league, and nothing else.

Read from SBC_Streamlit's own files (the nightly job keeps them current): the season
schedule and scores, the period calendar, player stats per matchup, award history, and
Fantrax trades. Records are computed from the scores of finished periods, so a period
still being played never leaks into the standings.

Every number the writer prints is checked against this sheet (editorial/fact_check.py),
so it carries only figures worth printing, rounded the way a story would print them.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from datetime import date, timedelta
from pathlib import Path
from typing import Any

import pandas as pd
import yaml


PROJECT = Path(__file__).resolve().parents[3]
SBC_ROOT = Path(os.environ.get("LEAGUE_DESK_SBC_ROOT", PROJECT.parent / "SBC_Streamlit"))
TEAMS_FILE = PROJECT / "config" / "sbc_teams.yaml"
CALENDAR_SHEET = ("https://docs.google.com/spreadsheets/d/11YuW1DTPVid5OUcludvPE4-EqU751qp5l21lDK6V7PE"
                  "/export?format=csv&gid=698621872")

IST_KNOCKOUT = ("IST Quarterfinals", "IST Semifinals", "IST Championship")
PLAYOFF_ROUNDS = ("Play-In Round 1", "Play-In Round 2", "Conference Quarterfinals", "Conference Semifinals",
                  "Conference Finals", "SBCFBL Finals")
MIN_GAMES = 8  # per-game player leaders need this many NBA games
SCORING = ("Head-to-head matchups over 13 weighted categories, 413 points in all: PTS 61, AST 41, TS% 41, "
           "2P% 31, 3P% 31, +/- 31, BLK 31, DREB 31, OREB 31, STL 31, FT% 21, TOV 21 (fewer wins), MP 11. "
           "Ties split the points; the higher official score wins the matchup. A matchup period runs 3-4 "
           "days (7 in the playoffs); most regular-season periods give each team two opponents, and its "
           "period totals count in both. The In-Season Tournament (IST, the Cup) plays a group stage inside "
           "regular-season periods, then a knockout bracket. 30 teams in two conferences of three "
           "divisions; the playoffs start with a play-in. Player stats are real NBA games, counted for the SBC team that "
           "rostered the player at the time.")


@dataclass
class Matchup:
    game_id: str
    year: int
    period: int
    kind: str  # schedule Type: "Regular Season", "In-Season Tournament", "Play-In", "Playoffs"
    round: str
    a: str
    b: str
    a_score: float
    b_score: float
    division: bool = False
    conference: bool = False

    @property
    def decided(self) -> bool:
        return self.a_score + self.b_score > 0

    @property
    def winner(self) -> str:
        return self.a if self.a_score >= self.b_score else self.b

    @property
    def loser(self) -> str:
        return self.b if self.winner == self.a else self.a

    def result(self, nick: dict[str, str]) -> str:
        top, low = sorted(((self.a, self.a_score), (self.b, self.b_score)), key=lambda item: -item[1])
        return f"{_name(top[0], nick)} {_num(top[1])}, {_name(low[0], nick)} {_num(low[1])}"


@dataclass
class LeagueFacts:
    """The sheet the writer sees, plus the parsed pieces the planner needs."""

    today: date
    year: int
    last_period: int  # the last finished matchup period (0 before the season)
    current_period: int  # the period under way today (0 between periods)
    phase: str  # "Preseason", "Regular", "Play-In", "Playoffs", "Offseason"
    period_end: dict[int, date]
    matchups: list[Matchup]
    trades: list[dict[str, Any]] = field(default_factory=list)
    sheet: dict[str, Any] = field(default_factory=dict)
    spotlighted: list[str] = field(default_factory=list)  # teams already given a spotlight this season

    def finished(self, period: int) -> bool:
        end = self.period_end.get(period)
        return end is not None and end < self.today

    def round_rows(self, round_name: str) -> list[Matchup]:
        return [m for m in self.matchups if m.round == round_name]


def _num(value: float) -> str:
    return f"{value:.1f}".rstrip("0").rstrip(".") if value % 1 else str(int(value))


def _name(key: str, nick: dict[str, str]) -> str:
    return f"{key} {nick[key]}" if key in nick else key


def sbc_year(today: date) -> int:
    """SBC seasons are named for the year they end (2026-27 is 2027)."""

    return today.year + 1 if today.month >= 8 else today.year


def team_info() -> dict[str, dict[str, str]]:
    return yaml.safe_load(TEAMS_FILE.read_text(encoding="utf-8"))


# --------------------------------------------------------------------------
# Reading SBC_Streamlit's files


def _calendar(root: Path, year: int) -> pd.DataFrame:
    """The period calendar: SBC_Streamlit's local snapshot, else the league's Google Sheet
    (the snapshot is not committed, so GitHub Actions reads the sheet)."""

    local = root / "data_snapshots" / "period_calendar.parquet"
    frame = pd.read_parquet(local) if local.exists() else pd.read_csv(CALENDAR_SHEET)
    frame = frame[pd.to_numeric(frame["Year"], errors="coerce") == year].copy()
    frame["Period"] = pd.to_numeric(frame["Period"], errors="coerce")
    frame = frame.dropna(subset=["Period", "Date"])
    frame["Period"] = frame["Period"].astype(int)
    frame["Date"] = pd.to_datetime(frame["Date"]).dt.date
    return frame


def _matchups(root: Path, year: int, teams: dict[str, dict]) -> list[Matchup]:
    scores = pd.read_parquet(root / "all_time_scores.parquet")
    scores = scores[scores["Year"] == year]
    rows = []
    for row in scores.itertuples(index=False):
        rows.append(Matchup(
            game_id=str(row.Game_ID), year=int(row.Year), period=int(row.Period), kind=str(row.Type),
            round=str(row.Round), a=str(row.TeamA), b=str(row.TeamB), a_score=float(row.TeamAScore or 0),
            b_score=float(row.TeamBScore or 0), division=bool(row.DivisionGame), conference=bool(row.ConferenceGame),
        ))
    return rows


def load(today: date, root: Path = SBC_ROOT, *, trades_cache: Path | None = None,
         recent_articles: list[dict[str, Any]] | None = None) -> LeagueFacts:
    """Read the league as of the morning of ``today`` and build the sheet."""

    teams = team_info()
    year = sbc_year(today)
    calendar = _calendar(root, year)
    spans = calendar.groupby("Period")["Date"].agg(["min", "max"])
    period_end = {int(p): row["max"] for p, row in spans.iterrows()}
    period_start = {int(p): row["min"] for p, row in spans.iterrows()}
    finished = [p for p, end in period_end.items() if end < today]
    last_period = max(finished, default=0)
    current = next((p for p in period_end if period_start[p] <= today <= period_end[p]), 0)
    season_of = dict(zip(calendar["Period"].astype(int), calendar["Season"].astype(str), strict=False))
    if not period_end:
        phase = "Offseason"
    elif today < min(period_start.values()):
        phase = "Preseason"
    elif today > max(period_end.values()):
        phase = "Offseason"
    else:
        phase = season_of.get(current or last_period, "Regular")

    facts = LeagueFacts(today, year, last_period, current, phase, period_end, _matchups(root, year, teams))
    if trades_cache is not None:
        try:
            facts.trades = recent_trades(today, trades_cache)
        except Exception as exc:  # Fantrax is optional; the desk writes without it
            facts.trades = []
            print(f"league desk: Fantrax trades unavailable ({type(exc).__name__})")
    facts.sheet = build_sheet(facts, root, teams, recent_articles or [])
    return facts


def recent_trades(today: date, cache: Path, days: int = 7) -> list[dict[str, Any]]:
    """Fantrax trades executed in the last ``days`` days, one entry per trade."""

    from pearson_press.providers.transactions import _fantrax_day, _fantrax_rows

    sets: dict[str, dict[str, Any]] = {}
    for row in _fantrax_rows("TRADE", cache, refresh=True):
        cells = [c.get("content") for c in row.get("cells", [])]
        entry = sets.setdefault(str(row.get("txSetId", "")), {"day": None, "gets": {}})
        when = next((_fantrax_day(c) for c in cells if _fantrax_day(c)), None)
        entry["day"] = entry["day"] or when
        if len(cells) >= 2:
            entry["gets"].setdefault(str(cells[1]), []).append(row.get("scorer", {}).get("name")
                                                                 or row.get("scorer", {}).get("shortName", ""))
    trades = []
    for trade_id, entry in sets.items():
        if entry["day"] is None or not today - timedelta(days=days) <= entry["day"] <= today:
            continue
        trades.append({"id": trade_id, "date": entry["day"].isoformat(),
                       "receives": {team: names for team, names in entry["gets"].items()}})
    return sorted(trades, key=lambda t: t["date"])


# --------------------------------------------------------------------------
# The sheet


def _records(matchups: list[Matchup], teams: dict[str, dict], kinds: set[str]) -> dict[str, dict[str, Any]]:
    table = {key: {"w": 0, "l": 0, "cw": 0, "cl": 0, "dw": 0, "dl": 0, "pf": 0.0, "games": 0, "form": []}
             for key in teams}
    for m in sorted(matchups, key=lambda m: (m.period, m.game_id)):
        if m.kind not in kinds or m.a not in teams or m.b not in teams:
            continue
        for team, mine, theirs in ((m.a, m.a_score, m.b_score), (m.b, m.b_score, m.a_score)):
            row = table[team]
            won = mine > theirs
            row["w" if won else "l"] += 1
            if m.conference:
                row["cw" if won else "cl"] += 1
            if m.division:
                row["dw" if won else "dl"] += 1
            row["pf"] += mine
            row["games"] += 1
            row["form"].append("W" if won else "L")
    return table


def _streak(form: list[str]) -> str:
    if not form:
        return ""
    run = 1
    while run < len(form) and form[-run - 1] == form[-1]:
        run += 1
    return f"{form[-1]}{run}"


def _standings(facts: LeagueFacts, teams: dict[str, dict], through: int) -> dict[str, list[dict[str, Any]]]:
    done = [m for m in facts.matchups if m.period <= through and m.decided]
    table = _records(done, teams, {"Regular Season"})
    by_conf: dict[str, list[dict[str, Any]]] = {}
    for key, row in table.items():
        games = row["w"] + row["l"]
        by_conf.setdefault(teams[key]["conf"], []).append({
            "team": _name(key, {k: v["nickname"] for k, v in teams.items()}), "key": key,
            "division": teams[key]["div"], "record": f"{row['w']}-{row['l']}",
            "conference_record": f"{row['cw']}-{row['cl']}", "division_record": f"{row['dw']}-{row['dl']}",
            "avg_score": _num(round(row["pf"] / games, 1)) if games else "0",
            "last_10": "".join(row["form"][-10:]), "streak": _streak(row["form"]),
            "_pct": row["w"] / games if games else 0.0, "_pf": row["pf"],
        })
    for rows in by_conf.values():
        rows.sort(key=lambda r: (-r["_pct"], -r["_pf"]))
        leader_w, leader_l = (int(x) for x in rows[0]["record"].split("-")) if rows else (0, 0)
        for rank, row in enumerate(rows, 1):
            w, l = (int(x) for x in row["record"].split("-"))
            gb = ((leader_w - w) + (l - leader_l)) / 2
            row["conference_rank"] = rank
            row["games_back"] = "-" if gb == 0 else _num(gb)
    return by_conf


def _ranks(standings: dict[str, list[dict[str, Any]]]) -> dict[str, int]:
    rows = [r for conf in standings.values() for r in conf]
    rows.sort(key=lambda r: (-r["_pct"], -r["_pf"]))
    return {r["key"]: i for i, r in enumerate(rows, 1)}


def _players(root: Path, year: int, through: int, nick: dict[str, str]) -> dict[str, Any]:
    path = root / "sbc_player_matchup_stats.parquet"
    if not path.exists() or through == 0:
        return {}
    stats = pd.read_parquet(path)
    stats = stats[(stats["sbc_year"] == year) & (stats["sbc_period"] <= through)]
    # A period with two opponents lists a player's stats once per matchup.
    stats = stats.drop_duplicates(subset=["fantrax_id", "sbc_period", "sbc_team_key"])
    if stats.empty:
        return {}
    stats = stats.assign(REB=stats["OREB"] + stats["DREB"])
    counting = ["GP", "PTS", "REB", "AST", "ST", "BLK", "TO", "+/-", "3PTM"]
    season = stats.groupby(["player_name", "sbc_team_key"], as_index=False)[counting].sum()
    season = season[season["GP"] > 0]

    def line(row: Any, cols: list[str]) -> str:
        parts = [f"{_num(round(row[c] / row['GP'], 1))} {c.replace('ST', 'STL')}/g" for c in cols]
        return f"{row['player_name']} ({row['sbc_team_key']}): {', '.join(parts)} in {int(row['GP'])} games"

    qualified = season[season["GP"] >= MIN_GAMES]
    leaders = {}
    for col, label in (("PTS", "points"), ("REB", "rebounds"), ("AST", "assists"), ("ST", "steals"),
                       ("BLK", "blocks"), ("+/-", "plus-minus")):
        top = qualified.assign(rate=qualified[col] / qualified["GP"]).nlargest(5, "rate")
        leaders[f"{label}_per_game"] = [line(r, [col]) for _, r in top.iterrows()]
    by_team = {}
    for team, rows in season.groupby("sbc_team_key"):
        top = rows.nlargest(3, "PTS")
        by_team[_name(team, nick)] = [
            f"{r['player_name']}: {_num(r['PTS'])} PTS, {_num(r['REB'])} REB, {_num(r['AST'])} AST in "
            f"{int(r['GP'])} games" for _, r in top.iterrows()]
    last = stats[stats["sbc_period"] == through]
    best_last = last.nlargest(8, "PTS")
    return {
        "season_leaders": leaders,
        "top_scorers_by_team": by_team,
        f"best_scoring_weeks_period_{through}": [
            f"{r['player_name']} ({r['sbc_team_key']}): {_num(r['PTS'])} PTS, {_num(r['REB'])} REB, "
            f"{_num(r['AST'])} AST in {int(r['GP'])} games" for _, r in best_last.iterrows()],
    }


def _bracket(facts: LeagueFacts, rounds: tuple[str, ...], teams: dict[str, dict]) -> list[dict[str, Any]]:
    nick = {k: v["nickname"] for k, v in teams.items()}
    out = []
    for round_name in rounds:
        rows = facts.round_rows(round_name)
        if not rows:
            continue
        games = []
        for m in rows:
            known = m.a in teams and m.b in teams
            if known and facts.finished(m.period) and m.decided:
                games.append({"result": m.result(nick), "winner": _name(m.winner, nick), "status": "final"})
            elif known:
                status = "in progress" if facts.current_period == m.period else "scheduled"
                games.append({"matchup": f"{_name(m.a, nick)} vs. {_name(m.b, nick)}", "status": status})
            else:
                games.append({"matchup": f"{m.a} vs. {m.b}", "status": "to be decided"})
        end = facts.period_end.get(rows[0].period)
        out.append({"round": round_name, "period": rows[0].period,
                    "ends": end.strftime("%b. %d").replace(" 0", " ") if end else "", "games": games})
    return out


def _awards(root: Path, year: int) -> dict[str, Any]:
    out: dict[str, Any] = {}
    last = str(year - 1)
    team_path = root / "data_snapshots" / "team_award_history.parquet"
    if team_path.exists():
        table = pd.read_parquet(team_path)
        if last in table.columns:
            out[f"team_honors_{last}"] = {row["Award"]: row[last] for _, row in table.iterrows()
                                         if row[last] and row[last] != "Not Awarded"}
        champs = table[table["Award"] == "Champion"]
        if not champs.empty:
            out["past_champions"] = {col: champs.iloc[0][col] for col in table.columns[1:]}
        cups = table[table["Award"] == "Cup Winner"]
        if not cups.empty:
            out["past_cup_winners"] = {col: cups.iloc[0][col] for col in table.columns[1:]}
    player_path = root / "data_snapshots" / "award_history.parquet"
    if player_path.exists():
        table = pd.read_parquet(player_path)
        keep = {"MVP", "DPOY", "ROY", "6MOY", "MIP", "Clutch", "Finals MVP", "Cup MVP"}
        if last in table.columns:
            out[f"player_awards_{last}"] = {row["Award"]: row[last] for _, row in table.iterrows()
                                           if row["Award"] in keep and row[last] != "Not Awarded"}
    return out


def build_sheet(facts: LeagueFacts, root: Path, teams: dict[str, dict],
                recent_articles: list[dict[str, Any]]) -> dict[str, Any]:
    nick = {k: v["nickname"] for k, v in teams.items()}
    last = facts.last_period
    standings = _standings(facts, teams, last)
    before = _standings(facts, teams, max(0, last - 3))
    now_rank, then_rank = _ranks(standings), _ranks(before)
    for rows in standings.values():
        for row in rows:
            moved = then_rank.get(row["key"], 0) - now_rank[row["key"]]
            row["league_rank"] = now_rank[row["key"]]
            if last > 3:
                row["league_rank_3_periods_ago"] = then_rank.get(row["key"], 0)
                row["rank_change"] = f"+{moved}" if moved > 0 else str(moved)

    last_results = [m for m in facts.matchups if m.period == last and m.decided and m.a in teams and m.b in teams]
    group_rows = [m for m in facts.matchups if m.round == "Group Stage"]
    ist_group = _records([m for m in group_rows if m.period <= last and m.decided], teams,
                         {"In-Season Tournament"})
    end = facts.period_end.get(last)
    sheet: dict[str, Any] = {
        "today": facts.today.strftime("%A, %B %d, %Y").replace(" 0", " "),
        "league": "SBCFBL (the SBC fantasy basketball league)",
        "season": f"{facts.year - 1}-{str(facts.year)[-2:]}",
        "scoring": SCORING,
        "phase": facts.phase,
        "last_finished_period": last,
        "last_period_dates": (f"ended {end:%B} {end.day}" if end else ""),
        "current_period": facts.current_period,
        "teams": {key: f"{key} {info['nickname']} ({info['conf']}, {info['div']})" for key, info in teams.items()},
        "standings": {conf: [{k: v for k, v in row.items() if not k.startswith("_") and k != "key"}
                             for row in rows] for conf, rows in standings.items()},
        f"period_{last}_results": [m.result(nick) + (f" ({m.round})" if m.kind != "Regular Season" else "")
                                   for m in last_results],
    }
    if group_rows:
        sheet["ist_group_stage_records"] = {
            _name(k, nick): f"{v['w']}-{v['l']}" for k, v in ist_group.items() if v["w"] + v["l"]}
        sheet["ist_bracket"] = _bracket(facts, IST_KNOCKOUT, teams)
    if facts.phase in {"Play-In", "Playoffs"} or any(
            facts.finished(m.period) for m in facts.matchups if m.round in PLAYOFF_ROUNDS):
        sheet["playoff_bracket"] = _bracket(facts, PLAYOFF_ROUNDS, teams)
    upcoming = facts.current_period or last + 1
    sheet[f"period_{upcoming}_schedule"] = [
        f"{_name(m.a, nick)} vs. {_name(m.b, nick)}" + (f" ({m.round})" if m.kind != "Regular Season" else "")
        for m in facts.matchups if m.period == upcoming and m.a in teams and m.b in teams]
    sheet.update(_players(root, facts.year, last, nick))
    if facts.trades:
        sheet["recent_trades"] = facts.trades
    sheet.update(_awards(root, facts.year))
    if recent_articles:
        sheet["recent_league_desk_articles"] = recent_articles
    return sheet
