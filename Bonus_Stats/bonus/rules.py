"""NBA team-foul and bonus rules (Official Rules, Rule 12-B, Sections V, VII, VIII, X).

* A team is "in the penalty" once it has 4 team fouls in a regulation quarter or
  3 in an overtime period (V.1). If it has not reached that quota before the
  last 2:00 of a period, its first foul inside 2:00 is free and every one after
  that is penalized (V.1.c). So: penalty = fouls >= quota OR fouls inside 2:00 >= 1.
* Team fouls: common (personal, take, inbound), shooting, loose-ball, away-from-play,
  flagrant, clear-path, punching. NOT team fouls: non-flagrant offensive fouls
  (VII.1.c), technicals, double personal fouls (VI.2).
* The bonus itself: a common or loose-ball foul by a team in the penalty sends
  the fouled player to the line for 2 (V.1, VIII.1.d). Shooting, flagrant,
  clear-path, away-from-play and transition-take fouls carry their own free
  throws whether or not the team is in the penalty, so they are never "bonus trips".
"""
from __future__ import annotations

# Fouls that add to the team total.
TEAM_FOULS = {
    "Personal Foul", "Shooting Foul", "Loose Ball Foul", "Personal Take Foul", "Transition Take Foul",
    "Away from Play Foul", "Flagrant Foul Type 1", "Flagrant Foul Type 2", "Clear Path Foul",
    "Inbound Foul", "Punching Foul",
}
# Team fouls that only cost free throws because of the bonus.
BONUS_ELIGIBLE = {"Personal Foul", "Loose Ball Foul", "Personal Take Foul", "Inbound Foul"}

LAST_TWO = 120.0

# Endgame adjustment: a bonus trip is "intentional" when it comes in the 4th
# quarter or overtime and either the fouling team trails late (extend-the-game
# fouls) or leads by exactly 3 in the final seconds (foul-up-3).
INTENT_SECONDS = 120.0
INTENT_MAX_DEFICIT = 10
UP3_SECONDS = 12.0


def quota(period: int) -> int:
    return 4 if period <= 4 else 3


def in_penalty(fouls: int, fouls_last_two: int, period: int) -> bool:
    return fouls >= quota(period) or fouls_last_two >= 1


def is_intentional(period, clock, margin, seconds=INTENT_SECONDS, max_deficit=INTENT_MAX_DEFICIT, up3_seconds=UP3_SECONDS):
    """Vectorizes over pandas Series. margin = fouling team score minus opponent score before the foul."""
    late = period >= 4
    trailing = (clock <= seconds) & (margin <= -1) & (margin >= -max_deficit)
    up3 = (clock <= up3_seconds) & (margin == 3)
    return late & (trailing | up3)


STATE_NAMES = {0: "3 or fewer fouls", 1: "In penalty, no bonus FTs yet", 2: "Cashing the bonus"}
