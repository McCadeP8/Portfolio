"""What the league desk writes today, if anything.

Two ways a story gets written:

* an event trigger fires (an IST or playoff round just ended, a trade went through, the
  regular season finished). Triggers win, and may run the month a little past its target
  (never past ``monthly_max``). Each event is written once: its ``key`` is stored with the
  article.
* the routine cadence is due: about every ``cadence_days`` days until the month reaches
  ``monthly_target``. If the month falls behind, the gap shrinks so it still gets there.
  Routine pieces rotate through the story types, least recently written first.

At most one article a day. Everything here is pure (no files, no network) so it is tested
directly.
"""

from __future__ import annotations

import calendar
import hashlib
from dataclasses import dataclass
from datetime import date
from typing import Any

from pearson_press.league_desk.facts import IST_KNOCKOUT, PLAYOFF_ROUNDS, LeagueFacts, team_info

# Routine rotation, in tie-break order.
ROTATION = ("power_rankings", "period_recap", "team_spotlight", "playoff_race", "awards_watch")
BIG_ROUNDS = {"IST Championship", "Conference Finals", "SBCFBL Finals"}


@dataclass(frozen=True)
class Settings:
    monthly_target: int = 10
    monthly_max: int = 12
    cadence_days: int = 3


@dataclass(frozen=True)
class Plan:
    type: str  # one of ROTATION, or "ist", "playoffs", "trade"
    key: str  # written once per key
    big: bool  # big events get the premium model
    brief: str  # the assignment, in plain words
    reason: str  # why today ("trigger: ..." / "cadence: ...")


# --------------------------------------------------------------------------
# Event triggers


def _known(facts: LeagueFacts, *teams: str) -> bool:
    names = team_info()
    return all(team in names for team in teams)


def triggers(facts: LeagueFacts) -> list[Plan]:
    """Events worth a story today, biggest first."""

    events: list[tuple[int, Plan]] = []
    year = facts.year
    for rounds, kind, base in ((PLAYOFF_ROUNDS, "playoffs", 80), (IST_KNOCKOUT, "ist", 60)):
        for depth, round_name in enumerate(rounds):
            rows = facts.round_rows(round_name)
            if not rows or not all(facts.finished(m.period) and m.decided and _known(facts, m.a, m.b)
                                   for m in rows):
                continue
            big = round_name in BIG_ROUNDS
            what = ("the championship" if round_name in {"IST Championship", "SBCFBL Finals"}
                    else f"the {round_name}")
            brief = (f"{round_name} results are in. Write the story of {what}: who advanced, how each "
                     f"matchup was won, and what comes next (see the bracket in the facts).")
            if round_name == "IST Championship":
                brief = ("The In-Season Tournament (the Cup) final is decided. Crown the Cup winner: how they "
                         "won the final, their run through the bracket, and what the Cup says about their season.")
            if round_name == "SBCFBL Finals":
                brief = ("The SBCFBL Finals are over. Crown the league champion: how they won the Finals, "
                         "their playoff run, and their place among the past champions in the facts.")
            events.append((base + depth, Plan(kind, f"{kind}-{year}-{_slug(round_name)}", big, brief,
                                              f"trigger: {round_name} finished")))

    # The group stage is over and the knockout bracket is set.
    group = facts.round_rows("Group Stage")
    quarters = facts.round_rows(IST_KNOCKOUT[0])
    if group and quarters and all(facts.finished(m.period) for m in group) and all(
            _known(facts, m.a, m.b) for m in quarters) and not any(facts.finished(m.period) for m in quarters):
        events.append((55, Plan("ist", f"ist-{year}-bracket-set", False,
                                "The IST group stage is over and the knockout bracket is set. Preview the "
                                "quarterfinals: who got in, who was left out, and who is the team to beat.",
                                "trigger: IST bracket set")))

    # The regular season just ended: the playoff picture is final.
    regular = [m for m in facts.matchups if m.kind == "Regular Season"]
    if regular and all(facts.finished(m.period) for m in regular) and facts.phase in {"Play-In", "Playoffs"}:
        events.append((70, Plan("playoff_race", f"playoff_race-{year}-final", True,
                                "The regular season is over. Set the playoff and play-in field: seeds, "
                                "the teams that just missed, and the first-round matchups.",
                                "trigger: regular season finished")))

    if facts.trades:
        ids = ",".join(sorted(t["id"] for t in facts.trades))
        key = "trade-" + hashlib.sha1(ids.encode()).hexdigest()[:10]
        events.append((40, Plan("trade", key, False,
                                "Grade the recent trade(s) in the facts: who won each deal and why, and what "
                                "it changes for both teams this season. Use only players and teams named.",
                                f"trigger: {len(facts.trades)} recent trade(s)")))
    events.sort(key=lambda item: -item[0])
    return [plan for _, plan in events]


def _slug(text: str) -> str:
    return "-".join(text.lower().replace("-", " ").split())


# --------------------------------------------------------------------------
# Routine rotation


def routine_options(facts: LeagueFacts) -> list[Plan]:
    """Routine story types that make sense right now, in rotation order."""

    year, last = facts.year, facts.last_period
    if last == 0 or facts.phase in {"Offseason", "Preseason"}:
        return []
    regular = facts.phase == "Regular"
    options: list[Plan] = []
    if regular and last >= 3:
        options.append(Plan("power_rankings", f"power_rankings-{year}-p{last}", False,
                            f"Power rankings after period {last}: rank all 30 teams 1-30 by how good they "
                            "really are (record, average score, form, rank movement), one or two "
                            "sentences each. Group them in tiers if it helps.", "cadence"))
    options.append(Plan("period_recap", f"period_recap-{year}-p{last}", False,
                        f"Recap matchup period {last}: the biggest results, the upsets and blowouts, who "
                        "carried their team, and what moved in the standings.", "cadence"))
    options.append(Plan("team_spotlight", f"team_spotlight-{year}-{_slug(_spotlight_team(facts))}", False,
                        f"Spotlight the {_spotlight_team(facts)}: where they stand, who is carrying them, what "
                        "is working and what is not, and what the rest of their season looks like.",
                        "cadence"))
    if regular and last >= 12:
        options.append(Plan("playoff_race", f"playoff_race-{year}-p{last}", False,
                            "The playoff race in both conferences: who is safe, who is on the bubble for the "
                            "play-in, and who is fading. Use the standings and games back.", "cadence"))
    if regular and last >= 8:
        options.append(Plan("awards_watch", f"awards_watch-{year}-p{last}", False,
                            "Awards watch: the MVP race and one or two other awards, using the season "
                            "leaders and the teams' records. Name a favorite and the contenders.", "cadence"))
    return options


def _spotlight_team(facts: LeagueFacts) -> str:
    """The biggest mover in the standings (up or down), skipping teams already spotlighted."""

    done = set(facts.spotlighted)
    rows = [row for conf in facts.sheet.get("standings", {}).values() for row in conf]
    rows = [r for r in rows if r["team"] not in done]
    if not rows:
        names = [f"{key} {info['nickname']}" for key, info in team_info().items()]
        rows = [{"team": n, "rank_change": "0"} for n in names if n not in done] or [{"team": names[0]}]
    return max(rows, key=lambda r: abs(int(r.get("rank_change", "0") or 0)))["team"]


# --------------------------------------------------------------------------
# Today's plan


def _day(value: Any) -> date:
    return value if isinstance(value, date) else date.fromisoformat(str(value)[:10])


def plan(today: date, events: list[Plan], routine: list[Plan], history: list[dict[str, Any]],
         settings: Settings | None = None) -> Plan | None:
    """The one story to write today, or None.

    ``history`` holds every article already in the store (date, type, event_key).
    """

    settings = settings or Settings()
    dates = [_day(h["date"]) for h in history]
    if today in dates:
        return None
    month = [d for d in dates if (d.year, d.month) == (today.year, today.month)]
    written = {h.get("event_key") for h in history}

    fresh = [e for e in events if e.key not in written]
    if fresh and len(month) < settings.monthly_max:
        return fresh[0]
    if len(month) >= settings.monthly_target:
        return None

    remaining = settings.monthly_target - len(month)
    days_left = calendar.monthrange(today.year, today.month)[1] - today.day + 1
    gap = settings.cadence_days
    if remaining * gap > days_left:  # behind pace: write more often to reach the target
        gap = max(1, days_left // remaining)
    last = max(dates, default=None)
    if last is not None and (today - last).days < gap:
        return None

    options = [r for r in routine if r.key not in written]
    if not options:
        return None
    last_used = {}
    for h in history:
        last_used[h.get("type")] = max(last_used.get(h.get("type"), date.min), _day(h["date"]))
    order = {t: i for i, t in enumerate(ROTATION)}
    choice = min(options, key=lambda r: (last_used.get(r.type, date.min), order.get(r.type, 99)))
    since = f"{(today - last).days} days since the last article" if last else "first article"
    return Plan(choice.type, choice.key, choice.big, choice.brief,
                f"cadence: {since}, {len(month)} of {settings.monthly_target} this month")
