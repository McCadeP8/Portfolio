"""Fill the In-Season Tournament and postseason brackets in the schedule as they unfold.

The season schedule is generated with placeholder slots ("Wild Card", "#1 Seed",
"TBD"). Each night this module replaces those placeholders with real teams:

* seeded slots fill from seeds (the playoff/IST seed sheet, or, for the IST only,
  the same group-stage rule the In-Season Tournament page uses);
* later rounds fill from the winners (and, for Play-In Round 2, losers) of the
  round before, once that round's matchup period has ended.

Rows are matched to bracket slots by Game_ID order inside each round, which is how
the season template lays them out (West slots first, then East). Only placeholder
cells are written: a team already typed into a slot is never overwritten, and a
disagreement between that team and the computed one is reported instead.
"""

from __future__ import annotations

from dataclasses import dataclass, field
import re
from typing import Iterable, Mapping

import pandas as pd


CONFERENCES = ("West", "East")
_SEED_PLACEHOLDER = re.compile(r"#\s*\d+\s+seed", re.IGNORECASE)
_SHEET_SEED = re.compile(r"(\d+)")


def is_placeholder(value: object) -> bool:
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return True
    text = str(value).strip()
    if not text or text.lower() in {"tbd", "wild card", "nan", "none"}:
        return True
    return bool(_SEED_PLACEHOLDER.fullmatch(text))


# --------------------------------------------------------------------------- layout

@dataclass(frozen=True)
class Source:
    """Where one side of a bracket game comes from."""

    kind: str  # "seed" | "winner" | "loser"
    tournament: str  # "ist" | "playoff"
    conference: str | None = None
    seed: int | None = None
    round_name: str | None = None
    slot: int | None = None
    seed_override: int | None = None


@dataclass(frozen=True)
class Slot:
    sources: tuple[Source, Source]
    # ordered: put the better seed in TeamB (the home side). Otherwise the
    # sources are already (TeamA, TeamB).
    ordered: bool = False


@dataclass
class Participant:
    team: str
    seed: int | None


def _seed(t: str, conf: str, n: int) -> Source:
    return Source("seed", t, conference=conf, seed=n)


def _won(t: str, round_name: str, slot: int, seed_override: int | None = None) -> Source:
    return Source("winner", t, round_name=round_name, slot=slot, seed_override=seed_override)


def _lost(t: str, round_name: str, slot: int) -> Source:
    return Source("loser", t, round_name=round_name, slot=slot)


def _ist_layout() -> list[tuple[str, list[Slot]]]:
    qf, sf = "IST Quarterfinals", "IST Semifinals"
    quarterfinals, semifinals = [], []
    for c, conf in enumerate(CONFERENCES):
        quarterfinals += [
            Slot((_seed("ist", conf, 4), _seed("ist", conf, 1))),  # Wild Card at #1
            Slot((_seed("ist", conf, 3), _seed("ist", conf, 2))),
        ]
        semifinals.append(Slot((_won("ist", qf, c * 2), _won("ist", qf, c * 2 + 1)), ordered=True))
    championship = [Slot((_won("ist", sf, 0), _won("ist", sf, 1)), ordered=True)]
    return [(qf, quarterfinals), (sf, semifinals), ("IST Championship", championship)]


def _playoff_layout() -> list[tuple[str, list[Slot]]]:
    pi1, pi2 = "Play-In Round 1", "Play-In Round 2"
    cqf, csf, cf = "Conference Quarterfinals", "Conference Semifinals", "Conference Finals"
    play_in_1, play_in_2, quarters, semis, conf_finals = [], [], [], [], []
    for c, conf in enumerate(CONFERENCES):
        play_in_1 += [
            Slot((_seed("playoff", conf, 10), _seed("playoff", conf, 9))),
            Slot((_seed("playoff", conf, 8), _seed("playoff", conf, 7))),
        ]
        # 10/9 winner visits the 8/7 loser for the last spot.
        play_in_2.append(Slot((_won("playoff", pi1, c * 2), _lost("playoff", pi1, c * 2 + 1))))
        quarters += [
            Slot((_won("playoff", pi2, c, seed_override=8), _seed("playoff", conf, 1))),
            Slot((_won("playoff", pi1, c * 2 + 1, seed_override=7), _seed("playoff", conf, 2))),
            Slot((_seed("playoff", conf, 6), _seed("playoff", conf, 3))),
            Slot((_seed("playoff", conf, 5), _seed("playoff", conf, 4))),
        ]
        base = c * 4
        semis += [
            Slot((_won("playoff", cqf, base), _won("playoff", cqf, base + 3)), ordered=True),  # 1/8 v 4/5
            Slot((_won("playoff", cqf, base + 1), _won("playoff", cqf, base + 2)), ordered=True),  # 2/7 v 3/6
        ]
        conf_finals.append(Slot((_won("playoff", csf, c * 2), _won("playoff", csf, c * 2 + 1)), ordered=True))
    finals = [Slot((_won("playoff", cf, 0), _won("playoff", cf, 1)), ordered=True)]
    return [(pi1, play_in_1), (pi2, play_in_2), (cqf, quarters), (csf, semis), (cf, conf_finals), ("SBCFBL Finals", finals)]


BRACKET_LAYOUT: list[tuple[str, list[Slot]]] = _ist_layout() + _playoff_layout()

Seeds = dict[str, dict[int, str]]  # conference -> seed number -> team


# --------------------------------------------------------------------------- seeds

def seeds_from_sheet(sheet: pd.DataFrame | None, year: int, column: str, team_conf: Mapping[str, str]) -> Seeds:
    """Read "No. 3 Seed"-style values from the playoff/IST seed sheet."""
    seeds: Seeds = {conf: {} for conf in CONFERENCES}
    if sheet is None or sheet.empty or column not in sheet.columns or "Year" not in sheet.columns:
        return seeds
    rows = sheet[pd.to_numeric(sheet["Year"], errors="coerce").eq(year)]
    for _, row in rows.iterrows():
        team = str(row.get("Team", "")).strip()
        value = row.get(column)
        if not team or value is None or (isinstance(value, float) and pd.isna(value)):
            continue
        text = str(value).strip()
        number = 4 if (column == "IST Seed" and text.lower() in {"wild card", "wc"}) else None
        match = _SHEET_SEED.search(text)
        if number is None and match:
            number = int(match.group(1))
        conf = team_conf.get(team)
        if number is not None and conf in seeds:
            seeds[conf][number] = team
    return seeds


def has_seeds(seeds: Seeds) -> bool:
    return any(seeds.get(conf) for conf in CONFERENCES)


def _played(games: pd.DataFrame) -> pd.DataFrame:
    a = pd.to_numeric(games["TeamAScore"], errors="coerce").fillna(0)
    b = pd.to_numeric(games["TeamBScore"], errors="coerce").fillna(0)
    return games[(a > 0) | (b > 0)]


def _team_lines(team: str, games: pd.DataFrame) -> tuple[int, int, float]:
    wins = losses = 0
    diff = 0.0
    for _, game in games.iterrows():
        if str(game["TeamA"]) == team:
            mine, theirs = float(game["TeamAScore"]), float(game["TeamBScore"])
        elif str(game["TeamB"]) == team:
            mine, theirs = float(game["TeamBScore"]), float(game["TeamAScore"])
        else:
            continue
        diff += mine - theirs
        if mine > theirs:
            wins += 1
        elif theirs > mine:
            losses += 1
    return wins, losses, diff


def _infer_groups(group_games: pd.DataFrame) -> list[list[str]]:
    parent: dict[str, str] = {}

    def find(team: str) -> str:
        parent.setdefault(team, team)
        while parent[team] != team:
            parent[team] = parent[parent[team]]
            team = parent[team]
        return team

    for a, b in zip(group_games["TeamA"].astype(str), group_games["TeamB"].astype(str)):
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[rb] = ra
    components: dict[str, list[str]] = {}
    for team in list(parent):
        components.setdefault(find(team), []).append(team)
    return [sorted(group) for group in components.values()]


def _rank_group(teams: list[str], games: pd.DataFrame) -> list[dict]:
    """Same order as the IST page: record, then head-to-head among tied teams, point diff, name."""
    rows = []
    for team in teams:
        wins, losses, diff = _team_lines(team, games)
        played = wins + losses
        rows.append({"Team": team, "wins": wins, "losses": losses, "pct": wins / played if played else 0.0, "diff": diff})
    rows.sort(key=lambda r: (-r["pct"], -r["wins"], -r["diff"], r["Team"]))
    ranked: list[dict] = []
    for _, tied in pd.DataFrame(rows).groupby(["wins", "losses"], sort=False):
        names = tied["Team"].tolist()
        common = games[games["TeamA"].astype(str).isin(names) & games["TeamB"].astype(str).isin(names)]
        tied = tied.copy()
        h2h = []
        for name in names:
            w, l, _ = _team_lines(name, common)
            h2h.append(w / (w + l) if (w + l) else 0.0)
        tied["h2h"] = h2h
        tied = tied.sort_values(["h2h", "diff", "Team"], ascending=[False, False, True])
        ranked.extend(tied.to_dict("records"))
    return ranked


def ist_seeds_from_groups(schedule: pd.DataFrame, year: int, team_conf: Mapping[str, str]) -> Seeds:
    """IST seeds by the IST page's rule: the three group winners by wins then point
    differential are #1-#3; the best second-place team is the Wild Card (#4)."""
    seeds: Seeds = {conf: {} for conf in CONFERENCES}
    games = schedule[
        pd.to_numeric(schedule["Year"], errors="coerce").eq(year)
        & schedule["Round"].astype(str).str.contains("Group", case=False, na=False)
    ]
    if games.empty:
        return seeds
    played = _played(games)
    for conf in CONFERENCES:
        winners, runners_up = [], []
        for group in _infer_groups(games):
            if team_conf.get(group[0]) != conf:
                continue
            group_games = played[played["TeamA"].astype(str).isin(group) & played["TeamB"].astype(str).isin(group)]
            table = _rank_group(group, group_games)
            if table:
                winners.append(table[0])
            if len(table) > 1:
                runners_up.append(table[1])
        order = lambda r: (-r["wins"], -r["diff"], r["Team"])  # noqa: E731
        for number, row in enumerate(sorted(winners, key=order)[:3], start=1):
            seeds[conf][number] = row["Team"]
        if runners_up:
            seeds[conf][4] = sorted(runners_up, key=order)[0]["Team"]
    return seeds


# --------------------------------------------------------------------------- resolve

@dataclass
class BracketUpdate:
    schedule: pd.DataFrame
    changes: list[dict] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    @property
    def changed_index(self) -> list:
        return sorted({change["index"] for change in self.changes})


def _game_id_order(frame: pd.DataFrame) -> pd.DataFrame:
    order = frame["Game_ID"].astype(str).str.extract(r"_(\d+)$")[0]
    return frame.assign(_order=pd.to_numeric(order, errors="coerce")).sort_values(["_order", "Game_ID"]).drop(columns="_order")


def _result(row: pd.Series, completed_periods: set[int]) -> tuple[str, str] | None:
    """(winner, loser) of a finished game, or None while it is unplayed, live or tied."""
    if is_placeholder(row["TeamA"]) or is_placeholder(row["TeamB"]):
        return None
    try:
        period = int(row["Period"])
    except (TypeError, ValueError):
        return None
    if period not in completed_periods:
        return None
    a = pd.to_numeric(row["TeamAScore"], errors="coerce")
    b = pd.to_numeric(row["TeamBScore"], errors="coerce")
    if pd.isna(a) or pd.isna(b) or (a <= 0 and b <= 0) or a == b:
        return None
    return (str(row["TeamA"]), str(row["TeamB"])) if a > b else (str(row["TeamB"]), str(row["TeamA"]))


def resolve_brackets(
    schedule: pd.DataFrame,
    year: int,
    *,
    ist_seeds: Seeds,
    playoff_seeds: Seeds,
    completed_periods: Iterable[int],
    regular_season_wins: Mapping[str, int] | None = None,
) -> BracketUpdate:
    work = schedule.copy()
    completed = {int(p) for p in completed_periods}
    rs_wins = dict(regular_season_wins or {})
    update = BracketUpdate(work)
    seeds_by_tournament = {"ist": ist_seeds, "playoff": playoff_seeds}
    seed_of_team = {
        tournament: {team: n for conf_seeds in seeds.values() for n, team in conf_seeds.items()}
        for tournament, seeds in seeds_by_tournament.items()
    }
    # Effective seeds of play-in survivors (they play on as the 7 or 8 seed).
    effective: dict[str, dict[str, int]] = {"ist": {}, "playoff": {}}
    in_year = pd.to_numeric(work["Year"], errors="coerce").eq(year)
    round_rows: dict[str, list] = {}

    def resolve(source: Source) -> Participant | None:
        if source.kind == "seed":
            team = seeds_by_tournament[source.tournament].get(source.conference or "", {}).get(source.seed or 0)
            return Participant(team, source.seed) if team else None
        rows = round_rows.get(source.round_name or "", [])
        if source.slot is None or source.slot >= len(rows):
            return None
        outcome = _result(work.loc[rows[source.slot]], completed)
        if outcome is None:
            return None
        team = outcome[0] if source.kind == "winner" else outcome[1]
        if source.seed_override is not None:
            effective[source.tournament][team] = source.seed_override
        seed = effective[source.tournament].get(team, seed_of_team[source.tournament].get(team))
        return Participant(team, seed)

    def home_sort_key(p: Participant) -> tuple:
        # Ascending: worst first, so the better seed ends up in TeamB.
        return (-(p.seed if p.seed is not None else 99), rs_wins.get(p.team, 0), p.team)

    for round_name, slots in BRACKET_LAYOUT:
        rows = _game_id_order(work[in_year & work["Round"].astype(str).eq(round_name)])
        round_rows[round_name] = list(rows.index)
        if rows.empty:
            continue
        if len(rows) != len(slots):
            update.warnings.append(f"{round_name}: expected {len(slots)} games, found {len(rows)}; left as is")
            round_rows[round_name] = []
            continue
        for index, slot in zip(rows.index, slots):
            sides = [resolve(source) for source in slot.sources]
            if slot.ordered:
                if any(side is None for side in sides):
                    continue
                sides = sorted(sides, key=home_sort_key)
            for column, side in zip(("TeamA", "TeamB"), sides):
                if side is None:
                    continue
                current = work.at[index, column]
                if is_placeholder(current):
                    work.at[index, column] = side.team
                    update.changes.append({
                        "index": index,
                        "Game_ID": work.at[index, "Game_ID"],
                        "Round": round_name,
                        "column": column,
                        "from": None if current is None else str(current),
                        "to": side.team,
                    })
                elif str(current).strip() != side.team:
                    update.warnings.append(
                        f"{round_name} {work.at[index, 'Game_ID']}: {column} is {current}, bracket says {side.team}; kept {current}"
                    )
    return update


def completed_periods_from_calendar(calendar: pd.DataFrame, year: int, today: pd.Timestamp) -> set[int]:
    """Periods whose last calendar day is before today."""
    if calendar is None or calendar.empty or not {"Year", "Period", "Date"}.issubset(calendar.columns):
        return set()
    frame = calendar[["Year", "Period", "Date"]].copy()
    frame["Year"] = pd.to_numeric(frame["Year"], errors="coerce")
    frame["Period"] = pd.to_numeric(frame["Period"], errors="coerce")
    frame["Date"] = pd.to_datetime(frame["Date"], errors="coerce")
    frame = frame[frame["Year"].eq(year)].dropna()
    if frame.empty:
        return set()
    ends = frame.groupby("Period")["Date"].max()
    cutoff = pd.Timestamp(today).normalize()
    if cutoff.tzinfo is not None:
        cutoff = cutoff.tz_localize(None)
    return {int(period) for period, end in ends.items() if end.normalize() < cutoff}


def regular_season_wins(schedule: pd.DataFrame, year: int) -> dict[str, int]:
    games = schedule[pd.to_numeric(schedule["Year"], errors="coerce").eq(year) & schedule["Type"].astype(str).eq("Regular Season")]
    wins: dict[str, int] = {}
    for _, game in _played(games).iterrows():
        a, b = float(game["TeamAScore"]), float(game["TeamBScore"])
        if a != b:
            winner = str(game["TeamA"] if a > b else game["TeamB"])
            wins[winner] = wins.get(winner, 0) + 1
    return wins
