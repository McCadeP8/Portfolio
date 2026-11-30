"""Achievement catalog and detectors.

Every achievement is found by walking a game's possessions and plays. A detector
emits raw rows (who, what, how big, when); the catalog's thresholds then turn
the size into a tier: 1 Bronze, 2 Silver, 3 Gold, 4 Platinum (0 = no medal,
kept so game tallies can still be counted for win-rate work).
"""
from __future__ import annotations

from collections import defaultdict
from typing import Any, Callable, Iterable

from .possessions import period_label

TIER_NAMES = {0: "None", 1: "Bronze", 2: "Silver", 3: "Gold", 4: "Platinum"}
TIER_EMOJI = {1: "🥉", 2: "🥈", 3: "🥇", 4: "💎"}
TIER_XP = {0: 0, 1: 10, 2: 25, 3: 50, 4: 100}

# kind: streak  = a run of consecutive possessions/shots, one medal per run
#       moment  = a single play, possession or quarter
#       tally   = how many times it happened in one game (one medal per game)
#       game    = a whole-game feat
CATALOG: list[dict[str, Any]] = [
    # ───────────────────────── TEAM ─────────────────────────
    dict(key="kill_streak", scope="team", kind="streak", emoji="🔪", name="Kill Streak",
         tagline="Score on consecutive possessions",
         rule="The team scores at least one point on N straight possessions.",
         unit="straight scoring possessions", tiers=[3, 5, 7, 10]),
    dict(key="blockade", scope="team", kind="streak", emoji="🧱", name="Blockade",
         tagline="Consecutive stops on defense",
         rule="The opponent comes up empty on N straight possessions (miss + defensive rebound, turnover, or the clock runs out).",
         unit="straight stops", tiers=[3, 5, 7, 10]),
    dict(key="beat_down", scope="team", kind="streak", emoji="👊", name="Beat Down",
         tagline="An unanswered scoring run",
         rule="The team scores N straight points without the opponent scoring at all.",
         unit="unanswered points", tiers=[8, 10, 15, 20]),
    dict(key="domination", scope="team", kind="streak", emoji="👑", name="Domination",
         tagline="Score-and-stop trips, back to back",
         rule="Both ends at once: the team scores on every possession AND gets a stop on every opponent possession, N trips in a row.",
         unit="straight score-and-stop trips", tiers=[3, 4, 5, 7]),
    dict(key="serial_killer", scope="team", kind="tally", emoji="☠️", name="Serial Killer",
         tagline="Kill Streaks piled up in one game",
         rule="How many separate Kill Streaks (Bronze or better: 3+ straight scoring possessions) the team put together in one game.",
         unit="Kill Streaks in the game", tiers=[8, 10, 11, 12]),
    dict(key="fortress", scope="team", kind="tally", emoji="🏰", name="Fortress",
         tagline="Blockades piled up in one game",
         rule="How many separate Blockades (Bronze or better: 3+ straight stops) the team put together in one game.",
         unit="Blockades in the game", tiers=[7, 9, 10, 11]),
    dict(key="dominator", scope="team", kind="tally", emoji="🦾", name="Dominator",
         tagline="Dominations piled up in one game",
         rule="How many separate Dominations (Bronze or better: 3+ straight score-and-stop trips) the team put together in one game.",
         unit="Dominations in the game", tiers=[3, 4, 5, 6]),
    dict(key="airstrike", scope="team", kind="streak", emoji="☄️", name="Airstrike",
         tagline="Threes on consecutive possessions",
         rule="The team makes a three-pointer on N straight possessions (any shooter).",
         unit="straight possessions with a 3PM", tiers=[2, 3, 4, 5]),
    dict(key="heist", scope="team", kind="streak", emoji="🏴‍☠️", name="Heist",
         tagline="Force turnovers on consecutive possessions",
         rule="The opponent turns it over on N straight possessions.",
         unit="straight forced turnovers", tiers=[2, 3, 4, 5]),
    dict(key="clean_sheet", scope="team", kind="streak", emoji="🧼", name="Clean Sheet",
         tagline="A long run of possessions without a turnover",
         rule="The team goes N straight possessions without committing a turnover.",
         unit="straight possessions without a turnover", tiers=[20, 28, 36, 45]),
    dict(key="combo_possession", scope="team", kind="moment", emoji="🧩", name="Combo Possession",
         tagline="4+ points in a single trip",
         rule="One possession worth 4 or more points: and-ones, offensive rebounds, flagrants and technicals all stack.",
         unit="points on one possession", tiers=[4, 5, 6, 7]),
    dict(key="boss_quarter", scope="team", kind="moment", emoji="🐉", name="Boss Quarter",
         tagline="Win a quarter in a blowout",
         rule="Outscore the opponent by N or more in a single regulation quarter.",
         unit="point quarter margin", tiers=[10, 15, 20, 25]),
    dict(key="extra_life", scope="team", kind="tally", emoji="🍄", name="Extra Life",
         tagline="Second-chance scores",
         rule="Possessions where the team grabs an offensive rebound and then scores. Counted per game.",
         unit="second-chance scoring possessions", tiers=[8, 10, 12, 14]),
    dict(key="speedrun", scope="team", kind="tally", emoji="⚡", name="Speedrun",
         tagline="Score within 7 seconds of a live-ball change",
         rule="Possessions that start on a defensive rebound or a steal and produce points within 7 seconds. Counted per game.",
         unit="7-second scores", tiers=[12, 14, 16, 19]),
    dict(key="first_to", scope="team", kind="game", emoji="🩸", name="First Blood",
         tagline="Jump on them from the opening tip",
         rule="How hard a team hits first, measured from 0-0: reach a score before the opponent reaches theirs. One medal per team per game, for the biggest opening it pulled off. The Win Rates tab also shows how often the first team to 1, 10, 25, 50, 75 and 100 wins.",
         unit="", tiers=None,
         tier_labels={1: "Score 5 before the opponent scores", 2: "Reach 15 before the opponent reaches 5",
                      3: "Reach 25 before the opponent reaches 10", 4: "Reach 30 before the opponent reaches 10"}),
    dict(key="back_from_dead", scope="team", kind="moment", emoji="🧟", name="Back From the Dead",
         tagline="Erase a big deficit and take the lead",
         rule="Take the lead after trailing by N or more points. Winning is not required, and it can happen more than once in a game: the hole is measured from the last time the team led.",
         unit="point deficit erased", tiers=[10, 15, 20, 25]),
    dict(key="flawless_victory", scope="team", kind="game", emoji="🏆", name="Flawless Victory",
         tagline="Win without ever trailing",
         rule="Win wire to wire, never trailing at any point. The tier is how early and how big the game was put away: how long the lead held at 10, 15 or 25 without ever dipping back under.",
         unit="", tiers=None,
         tier_labels={1: "Never trailed", 2: "Never trailed, up 10+ for the whole 4th quarter",
                      3: "Never trailed, up 15+ for the whole second half", 4: "Never trailed, up 25+ for the whole second half"}),
    dict(key="wombo_combo", scope="team", kind="streak", emoji="🤝", name="Wombo Combo",
         tagline="Straight made baskets, every one assisted",
         rule="The team makes N field goals in a row and every one of them came off an assist. An unassisted basket ends the streak; misses and free throws in between do not.",
         unit="straight assisted baskets", tiers=[6, 9, 12, 16]),
    # ───────────────────────── PLAYER ─────────────────────────
    dict(key="headshot", scope="player", kind="streak", emoji="🎯", name="Headshot",
         tagline="Threes on back-to-back team possessions",
         rule="One player makes a three-pointer on N straight possessions for his team.",
         unit="straight possessions with a 3PM", tiers=[2, 3, 4, 5]),
    dict(key="killing_spree", scope="player", kind="streak", emoji="😈", name="Killing Spree",
         tagline="Score on consecutive team possessions",
         rule="One player scores (field goal or free throws) on N straight possessions for his team.",
         unit="straight possessions scoring", tiers=[3, 4, 5, 6]),
    dict(key="takeover", scope="player", kind="streak", emoji="🎮", name="Takeover",
         tagline="Consecutive team points by one player",
         rule="One player scores N straight points for his team; no teammate scores in between.",
         unit="straight team points", tiers=[8, 10, 12, 15]),
    dict(key="on_fire", scope="player", kind="streak", emoji="🔥", name="On Fire",
         tagline="Consecutive made field goals",
         rule="A player makes N field goals in a row within a game without a miss.",
         unit="straight makes", tiers=[5, 6, 8, 10]),
    dict(key="medic", scope="player", kind="streak", emoji="🩺", name="Medic",
         tagline="Assist on consecutive team baskets",
         rule="A player assists on N straight made field goals by his team.",
         unit="straight team baskets assisted", tiers=[3, 4, 5, 6]),
    dict(key="assassin", scope="player", kind="tally", emoji="🗡️", name="Assassin",
         tagline="Go-ahead scores, weighted by quarter",
         rule="Every basket or free throw that takes his team from tied or behind to ahead earns points: 1 in the 1st quarter, 2 in the 2nd, 3 in the 3rd, 4 in the 4th or overtime. Added up per game.",
         unit="assassin points", tiers=[6, 9, 13, 18]),
    dict(key="boss_level", scope="player", kind="moment", emoji="👾", name="Boss Level",
         tagline="A huge scoring quarter",
         rule="A player scores N or more points in a single quarter or overtime.",
         unit="points in a quarter", tiers=[14, 17, 20, 25]),
    dict(key="fatality", scope="player", kind="tally", emoji="💀", name="Fatality",
         tagline="Dunks in a game",
         rule="Made dunks by one player in a game.",
         unit="dunks", tiers=[3, 4, 5, 7]),
    dict(key="pickpocket", scope="player", kind="tally", emoji="🥷", name="Pickpocket",
         tagline="Steals that become instant points",
         rule="A steal by the player that his team turns into a made basket within 8 seconds of uninterrupted play: no foul, timeout, substitution or any other whistle in between. Counted per game.",
         unit="steals cashed in within 8s", tiers=[2, 3, 4, 5]),
    dict(key="nemesis", scope="player", kind="tally", emoji="😤", name="Nemesis",
         tagline="Block the same player again and again",
         rule="The most times a player blocks one specific opponent in a game.",
         unit="blocks on the same player", tiers=[2, 3, 4, 5]),
    dict(key="force_field", scope="player", kind="tally", emoji="🛡️", name="Force Field",
         tagline="Blocks that actually end the possession",
         rule="Blocked shots that his team rebounds, so the block becomes a stop. Blocks that go out of bounds or back to the offense do not count. Counted per game.",
         unit="blocks rebounded by his team", tiers=[2, 3, 4, 5]),
    dict(key="respawn", scope="player", kind="tally", emoji="♻️", name="Respawn",
         tagline="Grab the offensive board, then score it yourself",
         rule="The player pulls down an offensive rebound and then scores on that same possession. One per rebound. Counted per game.",
         unit="own offensive rebounds cashed in", tiers=[2, 3, 4, 5]),
    dict(key="critical_hit", scope="player", kind="tally", emoji="💥", name="Critical Hit",
         tagline="Shooting fouls drawn",
         rule="Shooting fouls the player draws in a game (and-ones included).",
         unit="shooting fouls drawn", tiers=[4, 6, 8, 10]),
    dict(key="quickscope", scope="player", kind="tally", emoji="🏹", name="Quickscope",
         tagline="Transition threes",
         rule="A made three within 8 seconds of his team gaining the ball on a defensive rebound or steal, with no foul, timeout or any other whistle in between. Counted per game.",
         unit="transition threes", tiers=[2, 3, 4, 5]),
    dict(key="one_man_army", scope="player", kind="streak", emoji="🪖", name="One-Man Army",
         tagline="Score or assist on every trip of a team scoring streak",
         rule="The team scores on N straight possessions and one player had a hand in every one of them: he scored or assisted on each trip.",
         unit="straight scoring possessions he scored or assisted on", tiers=[4, 5, 6, 7]),
]

# Not a medal: one row per race per game, kept only for the "race to N" win rates.
RACE = dict(key="race_to", scope="team", kind="game", emoji="🏁", name="Race to N", tagline="First team to a score",
            rule="", unit="", tiers=None, tier_labels={})
RACE_TARGETS = (1, 10, 25, 50, 75, 100)
# First Blood ladder: (own points, opponent must still be under), Bronze to Platinum
FIRST_BLOOD = ((5, 1), (15, 5), (25, 10), (30, 10))

BY_KEY = {a["key"]: a for a in CATALOG + [RACE]}
FLOOR = {a["key"]: int(a["tiers"][0]) for a in CATALOG if a["tiers"]}


def tier_for(key: str, value: float) -> int:
    tiers = BY_KEY[key]["tiers"]
    if tiers is None:
        return int(value)
    t = 0
    for i, cut in enumerate(tiers, start=1):
        if value >= cut:
            t = i
    return t


def floor_for(key: str) -> float:
    """Smallest value worth keeping. Tallies keep every count for win-rate work."""
    a = BY_KEY[key]
    if a["tiers"] is None or a["kind"] == "tally":
        return 1
    return a["tiers"][0]


def runs(flags: Iterable[bool], min_len: int = 1) -> list[tuple[int, int]]:
    out, start = [], None
    flags = list(flags)
    for i, f in enumerate(flags):
        if f and start is None:
            start = i
        if not f and start is not None:
            if i - start >= min_len:
                out.append((start, i - 1))
            start = None
    if start is not None and len(flags) - start >= min_len:
        out.append((start, len(flags) - 1))
    return out


def fmt_clock(seconds: float) -> str:
    if seconds >= 60:
        return f"{int(seconds // 60)}:{int(seconds % 60):02d}"
    return f"0:{seconds:04.1f}" if seconds % 1 else f"0:{int(seconds):02d}"


def detect_game(meta: dict[str, Any], poss: list[dict[str, Any]], plays: list[dict[str, Any]],
                names: dict[str, str] | None = None) -> list[dict[str, Any]]:
    names = names or {}
    gid = meta["game_id"]
    home, away = meta["home_id"], meta["away_id"]
    winner = home if meta["home_score"] > meta["away_score"] else away
    out: list[dict[str, Any]] = []

    def emit(key: str, team: str, value: float, detail: str, *, player: str | None = None,
             p0: int | None = None, c0: float | None = None, p1: int | None = None, c1: float | None = None,
             e0: float | None = None, tier: int | None = None) -> None:
        if tier is None:
            if value < floor_for(key):
                return
            tier = tier_for(key, value)
        out.append(dict(game_id=gid, ach=key, scope=BY_KEY[key]["scope"], team_id=team, player_id=player,
                        value=float(value), tier=int(tier), detail=detail,
                        period=p0, clock=c0, end_period=p1, end_clock=c1, elapsed=e0))

    counted = [p for p in poss if p["counted"]]
    plays_by_poss: dict[int, list[dict[str, Any]]] = defaultdict(list)
    for r in plays:
        if r["poss_idx"] >= 0:
            plays_by_poss[r["poss_idx"]].append(r)
    scoring = [r for r in plays if r["points"] > 0]

    def span(ps: list[dict[str, Any]], a: int, b: int) -> dict[str, Any]:
        return dict(p0=ps[a]["period"], c0=ps[a]["start_clock"], p1=ps[b]["end_period"], c1=ps[b]["end_clock"],
                    e0=ps[a]["start_elapsed"])

    for team in (home, away):
        opp = away if team == home else home
        own = [p for p in counted if p["team_id"] == team]
        theirs = [p for p in counted if p["team_id"] == opp]

        # ── possession streaks ──
        for a, b in runs((p["points"] > 0 for p in own), FLOOR["kill_streak"]):
            pts = sum(p["points"] for p in own[a:b + 1])
            emit("kill_streak", team, b - a + 1, f"Scored on {b - a + 1} straight possessions ({pts} pts)", **span(own, a, b))
        for a, b in runs((p["points"] == 0 for p in theirs), FLOOR["blockade"]):
            emit("blockade", team, b - a + 1, f"{b - a + 1} straight stops", **span(theirs, a, b))
        for a, b in runs((p["fg3m"] > 0 for p in own), FLOOR["airstrike"]):
            emit("airstrike", team, b - a + 1, f"Threes on {b - a + 1} straight possessions", **span(own, a, b))
        for a, b in runs((p["end_reason"] == "turnover" for p in theirs), FLOOR["heist"]):
            emit("heist", team, b - a + 1, f"Forced turnovers on {b - a + 1} straight possessions", **span(theirs, a, b))
        for a, b in runs((p["tov"] == 0 for p in own), FLOOR["clean_sheet"]):
            emit("clean_sheet", team, b - a + 1, f"{b - a + 1} straight possessions without a turnover", **span(own, a, b))

        # ── domination: every own trip scores, every opponent trip is a stop ──
        good = [(p["team_id"] == team and p["points"] > 0) or (p["team_id"] == opp and p["points"] == 0) for p in counted]
        for a, b in runs(good, 4):
            seg = counted[a:b + 1]
            scores = sum(1 for p in seg if p["team_id"] == team)
            stops = len(seg) - scores
            trips = min(scores, stops)
            pts = sum(p["points"] for p in seg)
            emit("domination", team, trips, f"{trips} straight score-and-stop trips ({pts}-0 run)", **span(counted, a, b))

        # ── combo possessions ──
        for p in own:
            if p["points"] >= 4:
                emit("combo_possession", team, p["points"], f"{p['points']}-point possession",
                     p0=p["period"], c0=p["start_clock"], p1=p["end_period"], c1=p["end_clock"], e0=p["start_elapsed"])

        # ── tallies ──
        second = [p for p in own if p["points"] > 0 and any(r["second_chance"] and r["points"] > 0 for r in plays_by_poss[p["poss_num"] - 1])]
        if second:
            emit("extra_life", team, len(second), f"{len(second)} second-chance scoring possessions ({sum(p['points'] for p in second)} pts)")
        # how many of each streak the team stacked up in the game
        for src, key, label in (("kill_streak", "serial_killer", "Kill Streak"), ("blockade", "fortress", "Blockade"),
                                ("domination", "dominator", "Domination")):
            n = sum(1 for e in out if e["ach"] == src and e["team_id"] == team and e["tier"] > 0)
            if n:
                emit(key, team, n, f"{n} {label}{'s' if n != 1 else ''} in the game")
        # wombo combo: straight made baskets that were all assisted
        makes = [r for r in plays if r["team_id"] == team and r["kind"] in ("2PT", "3PT") and r["points"] > 0]
        for a, b in runs((bool(r["assist_id"]) for r in makes), FLOOR["wombo_combo"]):
            seg = makes[a:b + 1]
            passers = len({r["assist_id"] for r in seg})
            emit("wombo_combo", team, len(seg),
                 f"{len(seg)} straight assisted baskets ({sum(r['points'] for r in seg)} pts, {passers} different passers)",
                 p0=seg[0]["period"], c0=seg[0]["clock"], p1=seg[-1]["period"], c1=seg[-1]["clock"], e0=seg[0]["elapsed"])
        fast = 0
        for p in own:
            if p["start_type"] in ("def_reb", "live_tov") and p["points"] > 0:
                first = next((r for r in plays_by_poss[p["poss_num"] - 1] if r["points"] > 0), None)
                if first and first["secs_into_poss"] <= 7:
                    fast += 1
        if fast:
            emit("speedrun", team, fast, f"{fast} scores within 7 seconds of a rebound or steal")

    # ── unanswered runs ──
    i = 0
    while i < len(scoring):
        j = i
        while j + 1 < len(scoring) and scoring[j + 1]["team_id"] == scoring[i]["team_id"]:
            j += 1
        pts = sum(r["points"] for r in scoring[i:j + 1])
        a, b = scoring[i], scoring[j]
        emit("beat_down", a["team_id"], pts, f"{pts}-0 run", p0=a["period"], c0=a["clock"], p1=b["period"], c1=b["clock"], e0=a["elapsed"])
        i = j + 1

    # ── score-progression feats ──
    score = {home: 0, away: 0}
    quarter = defaultdict(lambda: {home: 0, away: 0})
    deepest: dict[str, tuple[int, dict[str, Any] | None]] = {home: (0, None), away: (0, None)}  # biggest hole since last leading
    trailed = {home: False, away: False}
    hit: set[int] = set()
    first_blood: dict[str, tuple[int, str, dict[str, Any]]] = {}  # team -> (tier, score line, play), best tier only
    fb_open = list(enumerate(FIRST_BLOOD, start=1))
    lead_changes: list[tuple[dict[str, Any], str]] = []
    states: list[tuple[int, float, int]] = []  # (period, clock, home margin) after every score
    for r in scoring:
        t = r["team_id"]
        o = away if t == home else home
        before = score[t] - score[o]
        score[t] += r["points"]
        quarter[r["period"]][t] += r["points"]
        after = score[t] - score[o]
        states.append((r["period"], r["clock"], score[home] - score[away]))
        if before <= 0 < after:
            lead_changes.append((r, t))
            # back from the dead: took the lead after being down big since they last led
            hole, low = deepest[t]
            if hole >= FLOOR["back_from_dead"] and low is not None:
                emit("back_from_dead", t, hole,
                     f"Down {hole} at {period_label(low['period'])} {fmt_clock(low['clock'])}, took the lead at "
                     f"{period_label(r['period'])} {fmt_clock(r['clock'])}",
                     p0=low["period"], c0=low["clock"], p1=r["period"], c1=r["clock"], e0=low["elapsed"])
        if after > 0:
            deepest[t] = (0, None)  # leading: the hole is gone
            trailed[o] = True
            if after > deepest[o][0]:
                deepest[o] = (after, r)
        for target in RACE_TARGETS:
            if target not in hit and score[t] >= target:
                hit.add(target)
                stamp = f"{period_label(r['period'])} {fmt_clock(r['clock'])}"
                emit("race_to", t, target, f"First to {target} · {stamp}", tier=0,
                     p0=r["period"], c0=r["clock"], p1=r["period"], c1=r["clock"], e0=r["elapsed"])
        # first blood: got to `need` while the opponent was still under `cap`
        for tier, (need, cap) in list(fb_open):
            if score[t] >= need and score[o] < cap:
                fb_open.remove((tier, (need, cap)))
                if tier > first_blood.get(t, (0,))[0]:
                    first_blood[t] = (tier, f"{score[t]}-{score[o]}", r)
            elif score[home] >= cap and score[away] >= cap:
                fb_open.remove((tier, (need, cap)))  # both past the cap: nobody can win this one any more
    for t, (tier, line, r) in first_blood.items():
        emit("first_to", t, FIRST_BLOOD[tier - 1][0], f"Opened the game {line} · {period_label(r['period'])} {fmt_clock(r['clock'])}",
             tier=tier, p0=1, c0=720.0, p1=r["period"], c1=r["clock"], e0=0.0)
    for period, q in quarter.items():
        if period > 4:
            continue
        margin = q[home] - q[away]
        if margin:
            t = home if margin > 0 else away
            o = away if t == home else home
            emit("boss_quarter", t, abs(margin), f"Won Q{period} {q[t]}-{q[o]}", p0=period, c0=720.0, p1=period, c1=0.0,
                 e0=(period - 1) * 720.0)
    loser = away if winner == home else home
    final_margin = abs(meta["home_score"] - meta["away_score"])
    sign = 1 if winner == home else -1

    def margin_entering(period: int, clock: float) -> int:
        """Winner's margin at a moment: the last score before (period, clock)."""
        m = 0
        for p, c, hm in states:
            if p < period or (p == period and c >= clock):
                m = hm * sign
            else:
                break
        return m

    if not trailed[winner]:
        def held_from(period: int, lead: int) -> bool:
            later = [hm * sign for p, _c, hm in states if p >= period]
            return margin_entering(period, 720.0) >= lead and all(m >= lead for m in later)
        tier = 4 if held_from(3, 25) else 3 if held_from(3, 15) else 2 if held_from(4, 10) else 1
        emit("flawless_victory", winner, final_margin, f"Never trailed, won by {final_margin}", tier=tier)
    # ───────────────────────── PLAYER ─────────────────────────
    assassin: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    for r, t in lead_changes:
        if r["player_id"]:
            assassin[(t, r["player_id"])].append(r)
    for (t, pid), rs in assassin.items():
        pts = sum(min(r["period"], 4) for r in rs)
        late = sum(1 for r in rs if r["period"] >= 4)
        last = rs[-1]
        emit("assassin", t, pts, f"{len(rs)} go-ahead score{'s' if len(rs) != 1 else ''} ({late} in the 4th/OT) for {pts} assassin points",
             player=pid, p0=rs[0]["period"], c0=rs[0]["clock"], p1=last["period"], c1=last["clock"], e0=rs[0]["elapsed"])

    for team in (home, away):
        own = [p for p in counted if p["team_id"] == team]
        own_idx = [p["poss_num"] - 1 for p in own]
        tplays = [r for r in plays if r["team_id"] == team]

        # per-possession player flags
        three_by: list[set[str]] = []
        score_by: list[dict[str, int]] = []
        for idx in own_idx:
            threes, pts = set(), defaultdict(int)
            for r in plays_by_poss[idx]:
                if r["points"] > 0 and r["player_id"]:
                    pts[r["player_id"]] += r["points"]
                    if r["kind"] == "3PT":
                        threes.add(r["player_id"])
            three_by.append(threes)
            score_by.append(pts)
        for pid in set().union(*three_by) if three_by else ():
            for a, b in runs((pid in s for s in three_by), FLOOR["headshot"]):
                emit("headshot", team, b - a + 1, f"Threes on {b - a + 1} straight possessions", player=pid, **span(own, a, b))
        scorers = set()
        for d in score_by:
            scorers |= set(d)
        for pid in scorers:
            for a, b in runs((pid in d for d in score_by), FLOOR["killing_spree"]):
                pts = sum(d[pid] for d in score_by[a:b + 1])
                emit("killing_spree", team, b - a + 1, f"Scored on {b - a + 1} straight possessions ({pts} pts)", player=pid, **span(own, a, b))
        # one-man army: scored or assisted on every trip of a team scoring streak
        hand_in: list[set[str]] = []
        for idx, pts_by in zip(own_idx, score_by):
            involved = set(pts_by)
            involved |= {r["assist_id"] for r in plays_by_poss[idx] if r["assist_id"] and r["made"]}
            hand_in.append(involved)
        for pid in set().union(*hand_in) if hand_in else ():
            for a, b in runs((pid in h for h in hand_in), FLOOR["one_man_army"]):
                n_score = sum(1 for d in score_by[a:b + 1] if pid in d)
                team_pts = sum(p["points"] for p in own[a:b + 1])
                emit("one_man_army", team, b - a + 1,
                     f"Scored or assisted on {b - a + 1} straight scoring possessions ({n_score} scored, {b - a + 1 - n_score} assisted, {team_pts} team pts)",
                     player=pid, **span(own, a, b))

        # takeover: consecutive team points by one player
        tscoring = [r for r in tplays if r["points"] > 0 and r["player_id"]]
        i = 0
        while i < len(tscoring):
            j = i
            while j + 1 < len(tscoring) and tscoring[j + 1]["player_id"] == tscoring[i]["player_id"]:
                j += 1
            pts = sum(r["points"] for r in tscoring[i:j + 1])
            a, b = tscoring[i], tscoring[j]
            emit("takeover", team, pts, f"Scored {pts} straight team points", player=a["player_id"],
                 p0=a["period"], c0=a["clock"], p1=b["period"], c1=b["clock"], e0=a["elapsed"])
            i = j + 1

        # on fire / perfect run
        fgs = defaultdict(list)
        for r in tplays:
            if r["kind"] in ("2PT", "3PT") and r["player_id"]:
                fgs[r["player_id"]].append(r)
        for pid, shots in fgs.items():
            for a, b in runs((s["made"] for s in shots), FLOOR["on_fire"]):
                x, y = shots[a], shots[b]
                emit("on_fire", team, b - a + 1, f"{b - a + 1} straight makes", player=pid,
                     p0=x["period"], c0=x["clock"], p1=y["period"], c1=y["clock"], e0=x["elapsed"])

        # medic: assists on consecutive team makes
        makes = [r for r in tplays if r["kind"] in ("2PT", "3PT") and r["made"]]
        i = 0
        while i < len(makes):
            j = i
            if makes[i]["assist_id"]:
                while j + 1 < len(makes) and makes[j + 1]["assist_id"] == makes[i]["assist_id"]:
                    j += 1
                a, b = makes[i], makes[j]
                emit("medic", team, j - i + 1, f"Assisted {j - i + 1} straight team baskets", player=a["assist_id"],
                     p0=a["period"], c0=a["clock"], p1=b["period"], c1=b["clock"], e0=a["elapsed"])
            i = j + 1

        # moments + tallies
        qpts: dict[tuple[str, int], int] = defaultdict(int)
        dunks, crit, quick = defaultdict(int), defaultdict(int), defaultdict(int)
        for r in tplays:
            pid = r["player_id"]
            if not pid:
                continue
            if r["points"] > 0:
                qpts[(pid, r["period"])] += r["points"]
            if r["kind"] in ("2PT", "3PT") and r["made"]:
                if r["dunk"]:
                    dunks[pid] += 1
                if (r["kind"] == "3PT" and r["start_type"] in ("def_reb", "live_tov") and r["secs_into_poss"] <= 8
                        and not r["second_chance"] and not r["stopped"]):
                    quick[pid] += 1
            elif r["kind"] == "FT" and r["sf_drawn"]:
                crit[pid] += 1
        # respawn: own offensive rebound, then own points on the same possession (one per rebound)
        respawn: dict[str, int] = defaultdict(int)
        for idx in own_idx:
            armed: set[str] = set()
            for r in plays_by_poss[idx]:
                if r["kind"] == "OREB" and r["player_id"]:
                    armed.add(r["player_id"])
                elif r["points"] > 0 and r["player_id"] in armed:
                    armed.discard(r["player_id"])
                    respawn[r["player_id"]] += 1
        for (pid, period), pts in qpts.items():
            emit("boss_level", team, pts, f"{pts} points in {period_label(period)}", player=pid, p0=period,
                 c0=720.0 if period <= 4 else 300.0, p1=period, c1=0.0,
                 e0=(min(period, 5) - 1) * 720.0 + max(period - 5, 0) * 300.0)
        for pid, n in dunks.items():
            emit("fatality", team, n, f"{n} dunk{'s' if n != 1 else ''}", player=pid)
        for pid, n in respawn.items():
            emit("respawn", team, n, f"Scored off his own offensive rebound {n} time{'s' if n != 1 else ''}", player=pid)
        for pid, n in crit.items():
            emit("critical_hit", team, n, f"Drew {n} shooting foul{'s' if n != 1 else ''}", player=pid)
        for pid, n in quick.items():
            emit("quickscope", team, n, f"{n} transition three{'s' if n != 1 else ''}", player=pid)

    # defensive tallies are credited from the other team's plays
    victims: dict[tuple[str, str], dict[str, int]] = defaultdict(lambda: defaultdict(int))
    field: dict[tuple[str, str], int] = defaultdict(int)
    picks: dict[tuple[str, str], int] = defaultdict(int)
    by_num = {p["poss_num"]: p for p in poss}
    for r in plays:
        if r["poss_idx"] < 0:
            continue
        defense = away if r["team_id"] == home else home
        if r["block_id"] and r["kind"] in ("2PT", "3PT"):
            if r["player_id"]:
                victims[(defense, r["block_id"])][r["player_id"]] += 1
            rows = plays_by_poss[r["poss_idx"]]
            k = rows.index(r)
            if k + 1 < len(rows) and rows[k + 1]["kind"] == "DREB":
                field[(defense, r["block_id"])] += 1
        if r["steal_id"]:
            nxt = by_num.get(r["poss_idx"] + 2)
            if nxt and nxt["team_id"] == defense and nxt["points"] > 0:
                first = next((x for x in plays_by_poss[nxt["poss_num"] - 1] if x["points"] > 0), None)
                live = first is not None and first["kind"] in ("2PT", "3PT") and not first["stopped"]
                if live and first["period"] == r["period"] and first["elapsed"] - r["elapsed"] <= 8:
                    picks[(defense, r["steal_id"])] += 1
    for (team, pid), vs in victims.items():
        victim, n = max(vs.items(), key=lambda kv: kv[1])
        who = names.get(victim, "the same player")
        emit("nemesis", team, n, f"Blocked {who} {n} time{'s' if n != 1 else ''}", player=pid)
    for (team, pid), n in field.items():
        emit("force_field", team, n, f"{n} block{'s' if n != 1 else ''} rebounded by his team", player=pid)
    for (team, pid), n in picks.items():
        emit("pickpocket", team, n, f"{n} steal{'s' if n != 1 else ''} turned into a basket within 8 live seconds", player=pid)

    del loser
    return out
