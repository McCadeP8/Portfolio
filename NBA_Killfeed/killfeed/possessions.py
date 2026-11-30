"""Turn raw ESPN play-by-play into plays and possessions.

Definitions (McCade's rules):
  * A PLAY ends with a shot attempt, the last free throw of a trip, or a turnover.
  * A POSSESSION ends with a defensive rebound, a made shot (or made last free
    throw), a turnover, or the end of a period.
  * An offensive rebound keeps the possession alive but starts a new play.

Edge handling:
  * And-1: the made basket and its free throw are one play / one possession.
  * Technical free throws never start or end a play or possession. Their points
    are credited to the shooting team's current possession if it has the ball,
    otherwise they are logged as off-possession points.
  * Flagrant / clear-path free throws end the play but the team keeps the ball.
  * Every play remembers whether a whistle (foul, timeout, substitution,
    violation, review) had already blown in its possession, so "within 8
    seconds" achievements can require uninterrupted live play.
  * Possessions with no play at all (dribble-outs, a rebound at the horn) are
    dropped. Scoreless end-of-period possessions that began with 4 seconds or
    fewer left (heaves) are kept but flagged counted=False so they neither
    extend nor break a streak.
"""
from __future__ import annotations

import re
from typing import Any

HEAVE_SECONDS = 4.0

# raw play column positions (see fetch.compact_game)
SEQ, TYPE_ID, TYPE, TEXT, PERIOD, CLOCK, TEAM, SCORE_VALUE, SCORING, SHOOTING, PTS_ATT, AWAY, HOME, P1, P2, P3, WALL = range(17)

_FT_RE = re.compile(r"(\d)\s+of\s+(\d)")
_DIST_RE = re.compile(r"(\d+)-foot")
_TURNOVER_TYPES = ("traveling", "jump ball")  # every other turnover type has "turnover" in its name


def clock_seconds(display: str | None) -> float:
    if not display:
        return 0.0
    if ":" in display:
        m, s = display.split(":")
        return int(m) * 60 + float(s)
    return float(display)


def period_length(period: int) -> int:
    return 720 if period <= 4 else 300


def elapsed_seconds(period: int, clock: float) -> float:
    prior = sum(period_length(p) for p in range(1, period))
    return prior + period_length(period) - clock


def period_label(period: int) -> str:
    return f"Q{period}" if period <= 4 else ("OT" if period == 5 else f"{period - 4}OT")


def classify(play: list[Any]) -> str:
    ttype = (play[TYPE] or "").lower()
    text = (play[TEXT] or "").lower()
    if ttype.startswith("end period") or ttype.startswith("end game"):
        return "end_period"
    if "free throw" in ttype:
        return "tech_ft" if "technical" in ttype else "ft"
    if ttype == "shooting foul":
        return "sfoul"
    if ttype in ("defensive rebound", "offensive rebound"):
        return "reb"
    if ttype in _TURNOVER_TYPES or ("turnover" in ttype and ttype != "no turnover"):
        return "tov"
    if play[SHOOTING] or " makes " in text or " misses " in text or " blocks " in text:
        if "free throw" in text:
            return "tech_ft" if "technical" in text else "ft"
        return "fg"
    return "other"


def parse_game(game: dict[str, Any]) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Return (possessions, plays) for one cached game."""
    meta = game["meta"]
    gid = meta["game_id"]
    home, away = meta["home_id"], meta["away_id"]
    other = {home: away, away: home}
    player_team = {a[0]: a[2] for a in game["athletes"]}

    possessions: list[dict[str, Any]] = []
    plays: list[dict[str, Any]] = []
    poss: dict[str, Any] | None = None
    pending: str | None = None  # 'made_fg' | 'made_ft' | 'miss'
    next_start = "period_start"
    last_end_elapsed = 0.0
    last_end_clock = 720.0
    last_tov: tuple[str, int, float] | None = None
    play_num = 0
    new_play = True

    def open_poss(team: str, period: int) -> None:
        nonlocal poss, pending, play_num, new_play
        poss = {
            "game_id": gid,
            "team_id": team,
            "opp_id": other[team],
            "period": period,
            "start_clock": last_end_clock,
            "start_elapsed": last_end_elapsed,
            "start_type": next_start,
            "stopped": False,
            "points": 0,
            "n_plays": 0,
            "n_oreb": 0,
            "fga": 0,
            "fgm": 0,
            "fg3a": 0,
            "fg3m": 0,
            "fta": 0,
            "ftm": 0,
            "tov": 0,
        }
        pending = None
        play_num = 0
        new_play = True

    def close_poss(reason: str, play: list[Any], clock: float, period: int) -> None:
        nonlocal poss, pending, next_start, last_end_elapsed, last_end_clock
        assert poss is not None
        poss["end_reason"] = reason
        poss["end_clock"] = clock
        poss["end_elapsed"] = elapsed_seconds(period, clock)
        poss["end_period"] = period
        poss["home_score"] = play[HOME]
        poss["away_score"] = play[AWAY]
        heave = reason == "end_period" and poss["points"] == 0 and poss["start_clock"] <= HEAVE_SECONDS
        poss["counted"] = not heave
        if poss["n_plays"] > 0 or poss["points"] > 0:
            possessions.append(poss)
        last_end_elapsed = poss["end_elapsed"]
        last_end_clock = clock
        next_start = {"made_fg": "after_make", "made_ft": "after_make", "def_reb": "def_reb"}.get(reason, "other")
        poss = None
        pending = None

    def implied_close(play: list[Any], clock: float, period: int) -> None:
        """Close the open possession because the other team now has the ball."""
        if poss is None:
            return
        if pending in ("made_fg", "made_ft"):
            close_poss(pending, prev_play or play, prev_clock, prev_period)
        elif pending == "miss":
            close_poss("def_reb", play, clock, period)
        else:
            close_poss("other", play, clock, period)

    def add_play(kind: str, play: list[Any], clock: float, period: int, **extra: Any) -> dict[str, Any]:
        nonlocal play_num, new_play
        assert poss is not None
        if new_play:
            play_num += 1
            poss["n_plays"] += 1
            new_play = False
        row = {
            "game_id": gid,
            "poss_idx": len(possessions),
            "play_num": play_num,
            "team_id": poss["team_id"],
            "period": period,
            "clock": clock,
            "elapsed": elapsed_seconds(period, clock),
            "kind": kind,
            "player_id": play[P1],
            "made": False,
            "points": 0,
            "assist_id": None,
            "block_id": None,
            "steal_id": None,
            "dist": None,
            "dunk": False,
            "second_chance": poss["n_oreb"] > 0,
            "sf_drawn": False,
            "stopped": poss["stopped"],
            "secs_into_poss": max(0.0, elapsed_seconds(period, clock) - poss["start_elapsed"]),
            "start_type": poss["start_type"],
            "home_score": play[HOME],
            "away_score": play[AWAY],
            "text": play[TEXT],
            "seq": play[SEQ],
        }
        row.update(extra)
        plays.append(row)
        return row

    def add_rebound(kind: str, play: list[Any], clock: float, period: int, team: str) -> None:
        """Log who got the board. It is not a play, so it never moves the play counter."""
        assert poss is not None
        plays.append({
            "game_id": gid, "poss_idx": len(possessions), "play_num": play_num, "team_id": team, "period": period,
            "clock": clock, "elapsed": elapsed_seconds(period, clock), "kind": kind, "player_id": play[P1],
            "made": False, "points": 0, "assist_id": None, "block_id": None, "steal_id": None, "dist": None,
            "dunk": False, "second_chance": False, "sf_drawn": False, "stopped": True, "secs_into_poss": 0.0,
            "start_type": poss["start_type"], "home_score": play[HOME], "away_score": play[AWAY],
            "text": play[TEXT], "seq": play[SEQ],
        })

    sf_pending: tuple[str, int, float] | None = None  # (fouling team, period, clock)
    prev_play: list[Any] | None = None
    prev_clock, prev_period = 720.0, 1
    cur_period = 0
    off_poss_points: list[dict[str, Any]] = []

    for play in game["plays"]:
        kind = classify(play)
        if kind == "other":
            # fouls, timeouts, substitutions, violations, reviews: the whistle blew during this possession
            if poss is not None:
                poss["stopped"] = True
            continue
        period = play[PERIOD] or cur_period or 1
        clock = clock_seconds(play[CLOCK])
        team = play[TEAM]
        text = play[TEXT] or ""
        low = text.lower()

        if period != cur_period:
            # new period: anything still open belongs to the previous one
            if poss is not None:
                if pending in ("made_fg", "made_ft"):
                    close_poss(pending, prev_play or play, prev_clock, prev_period)
                else:
                    close_poss("end_period", prev_play or play, 0.0, prev_period)
            cur_period = period
            next_start = "period_start"
            last_end_clock = float(period_length(period))
            last_end_elapsed = elapsed_seconds(period, last_end_clock)
            last_tov = None

        if kind == "end_period":
            if poss is not None:
                if pending in ("made_fg", "made_ft"):
                    close_poss(pending, prev_play or play, prev_clock, prev_period)
                else:
                    close_poss("end_period", play, 0.0, period)
            prev_play, prev_clock, prev_period = play, clock, period
            continue

        if team not in other:
            # infer the team from the acting player when ESPN omits it
            team = player_team.get(play[P1])
            if team not in other:
                continue

        if kind == "sfoul":
            sf_pending = (team, period, clock)
            if poss is not None:
                poss["stopped"] = True
            continue

        if kind == "tech_ft":
            if poss is not None:
                poss["stopped"] = True
            made = bool(play[SCORING]) or " makes " in low
            pts = 1 if made else 0
            if poss is not None and poss["team_id"] == team:
                keep_new = new_play
                row = add_play("TECH_FT", play, clock, period, made=made, points=pts)
                # a technical never counts as a play of its own
                if keep_new:
                    poss["n_plays"] -= 1
                    play_num_fix = row["play_num"] - 1
                    row["play_num"] = max(play_num_fix, 0)
                    play_num = play_num_fix
                    new_play = True
                poss["points"] += pts
            else:
                off_poss_points.append(
                    {
                        "game_id": gid,
                        "poss_idx": -1,
                        "play_num": 0,
                        "team_id": team,
                        "period": period,
                        "clock": clock,
                        "elapsed": elapsed_seconds(period, clock),
                        "kind": "TECH_FT",
                        "player_id": play[P1],
                        "made": made,
                        "points": pts,
                        "assist_id": None,
                        "block_id": None,
                        "steal_id": None,
                        "dist": None,
                        "dunk": False,
                        "second_chance": False,
                        "sf_drawn": False,
                        "stopped": True,
                        "secs_into_poss": 0.0,
                        "start_type": "other",
                        "home_score": play[HOME],
                        "away_score": play[AWAY],
                        "text": text,
                        "seq": play[SEQ],
                    }
                )
            continue

        if kind == "reb":
            if poss is not None and pending == "miss":
                if team == poss["team_id"]:
                    add_rebound("OREB", play, clock, period, team)
                    poss["n_oreb"] += 1
                    pending = None
                    new_play = True
                else:
                    add_rebound("DREB", play, clock, period, team)
                    close_poss("def_reb", play, clock, period)
                    open_poss(team, period)
            prev_play, prev_clock, prev_period = play, clock, period
            continue

        if kind == "tov":
            if last_tov == (team, period, clock) and (poss is None or poss["team_id"] != team or poss["n_plays"] == 0):
                continue  # foul + turnover logged as two events
            if poss is None or poss["team_id"] != team:
                implied_close(play, clock, period)
                open_poss(team, period)
            elif pending in ("made_fg", "made_ft"):
                close_poss(pending, prev_play or play, prev_clock, prev_period)
                open_poss(team, period)
            elif pending == "miss":
                poss["n_oreb"] += 1
                pending = None
                new_play = True
            steal = play[P2] if "steal" in low else None
            add_play("TOV", play, clock, period, steal_id=steal)
            poss["tov"] += 1
            close_poss("turnover", play, clock, period)
            next_start = "live_tov" if steal else "dead_tov"
            last_tov = (team, period, clock)
            open_poss(other[team], period)
            prev_play, prev_clock, prev_period = play, clock, period
            continue

        if kind == "ft":
            ttype = (play[TYPE] or "").lower()
            m = _FT_RE.search(ttype) or _FT_RE.search(low)
            n, of = (int(m.group(1)), int(m.group(2))) if m else (1, 1)
            keeps_ball = "flagrant" in ttype or "clear path" in ttype
            made = bool(play[SCORING]) or " makes " in low
            if poss is None or poss["team_id"] != team:
                implied_close(play, clock, period)
                open_poss(team, period)
            elif pending == "made_fg":
                pending = None  # and-1: same play continues
                new_play = False
            elif pending == "made_ft":
                pending = None
                new_play = True
            elif pending == "miss":
                poss["n_oreb"] += 1  # loose-ball foul: offense keeps it
                pending = None
                new_play = True
            drawn = n == 1 and sf_pending is not None and sf_pending[0] != team and sf_pending[1:] == (period, clock)
            if n == 1:
                sf_pending = None
            add_play("FT", play, clock, period, made=made, points=1 if made else 0, sf_drawn=drawn)
            poss["fta"] += 1
            if made:
                poss["ftm"] += 1
                poss["points"] += 1
            if n >= of:
                new_play = True
                if keeps_ball:
                    pending = None
                else:
                    pending = "made_ft" if made else "miss"
            prev_play, prev_clock, prev_period = play, clock, period
            continue

        if kind == "fg":
            made = bool(play[SCORING]) and (play[SCORE_VALUE] or 0) >= 2
            if not made and " makes " in low and " misses " not in low and (play[SCORE_VALUE] or 0) >= 2:
                made = True
            three = play[PTS_ATT] == 3 or "three point" in low or (made and play[SCORE_VALUE] == 3)
            if poss is None or poss["team_id"] != team:
                implied_close(play, clock, period)
                open_poss(team, period)
            elif pending in ("made_fg", "made_ft"):
                close_poss(pending, prev_play or play, prev_clock, prev_period)
                open_poss(team, period)
            elif pending == "miss":
                poss["n_oreb"] += 1  # rebound event missing
                pending = None
                new_play = True
            pts = (3 if three else 2) if made else 0
            dist = _DIST_RE.search(low)
            blocked = " blocks " in low
            add_play(
                "3PT" if three else "2PT",
                play,
                clock,
                period,
                made=made,
                points=pts,
                assist_id=play[P2] if (made and "assist" in low) else None,
                block_id=play[P2] if blocked else None,
                dist=int(dist.group(1)) if dist else None,
                dunk="dunk" in low or "dunk" in (play[TYPE] or "").lower(),
            )
            poss["fga"] += 1
            poss["fg3a"] += int(three)
            if made:
                poss["fgm"] += 1
                poss["fg3m"] += int(three)
                poss["points"] += pts
                pending = "made_fg"
            else:
                pending = "miss"
            new_play = True
            prev_play, prev_clock, prev_period = play, clock, period
            continue

    if poss is not None and prev_play is not None:
        if pending in ("made_fg", "made_ft"):
            close_poss(pending, prev_play, prev_clock, prev_period)
        else:
            close_poss("end_period", prev_play, 0.0, prev_period)

    # plays reference possessions by position; drop plays of dropped (empty) possessions
    keep = {id(p) for p in possessions}
    for i, p in enumerate(possessions):
        p["poss_num"] = i + 1
    plays = [r for r in plays if r["poss_idx"] < len(possessions)]
    plays += off_poss_points
    plays.sort(key=lambda r: r["seq"])
    del keep
    return possessions, plays
