from base64 import b64encode
from concurrent.futures import ThreadPoolExecutor
import copy
import csv
from functools import lru_cache
import hashlib
import io
from html import escape
import os
from pathlib import Path
import re
import threading
import time

import streamlit as st
from streamlit.runtime.scriptrunner import add_script_run_ctx, get_script_run_ctx

# Streamlit Cloud reruns app.py after a push but can keep the previously
# imported helper modules in memory. Reload them when they're older than this
# script expects, so a fix in fantrax_data.py actually takes effect.
FANTRAX_DATA_VERSION = 3
import importlib
import fantrax_data as _fantrax_data_module
import nfl_games as _nfl_games_module

if getattr(_fantrax_data_module, "MODULE_VERSION", 0) < FANTRAX_DATA_VERSION:
    importlib.reload(_fantrax_data_module)
    importlib.reload(_nfl_games_module)

from fantrax_data import (
    DEFENSE_TEAMS,
    REGULAR_SEASON_WEEKS,
    SEASON_WEEKS,
    display_player_name,
    fetch_player_directory,
    fetch_roster_week,
    fetch_standings,
    enrich_roster_rows,
    load_snapshot,
)
from nfl_games import fetch_week_games, followers_left, game_marker, games_are_final, team_code

# Keep the app bootable while Streamlit Cloud rolls from an older data module.
# Player scores become available automatically as soon as the updated helper is
# present; until then the existing team-score and roster views still work.
try:
    from fantrax_data import fetch_player_scores
except ImportError:
    def fetch_player_scores(week: int, auth_cookie: str = "") -> dict[str, float]:
        import re
        import requests

        def score_value(cell):
            if isinstance(cell, (int, float)) and not isinstance(cell, bool):
                return float(cell)
            if isinstance(cell, str):
                value = cell.strip().replace(",", "")
                return float(value) if re.fullmatch(r"-?\d+(?:\.\d+)?", value) else None
            if isinstance(cell, dict):
                for key in ("value", "rawValue", "content", "text", "displayValue", "score"):
                    if key in cell:
                        value = score_value(cell[key])
                        if value is not None:
                            return value
            return None

        request_data = {
            "view": "STATS",
            "positionOrGroup": "ALL",
            "seasonOrProjection": "SEASON_23l_BY_PERIOD",
            "timeframeTypeCode": "BY_PERIOD",
            "transactionPeriod": str(int(week)),
            "statusOrTeamFilter": "ALL_TAKEN",
            "sortType": "SCORE",
            "sortReversed": False,
            "maxResultsPerPage": "500",
            "pageNumber": "1",
        }
        response = requests.post(
            "https://www.fantrax.com/fxpa/req",
            params={"leagueId": "et040dehmtxkchmx"},
            json={"msgs": [{"method": "getPlayerStats", "data": request_data}]},
            headers={"User-Agent": "Mozilla/5.0 (compatible; VampireHunt/1.0)"},
            timeout=20,
        )
        response.raise_for_status()
        data = response.json()["responses"][0]["data"]
        headers = data.get("tableHeader", {}).get("cells", [])
        score_index = next(
            index for index, header in enumerate(headers)
            if str(header.get("key", "")).lower() == "fpts"
            or str(header.get("sortKey", "")).upper() == "SCORE"
        )
        scores = {}
        for row in data.get("statsTable", []):
            scorer = row.get("scorer") or {}
            cells = row.get("cells") or []
            scorer_id = str(scorer.get("scorerId", "")).strip()
            if not scorer_id or score_index >= len(cells):
                continue
            value = score_value(cells[score_index])
            if value is None:
                continue
            scores[scorer_id] = value
            if scorer.get("team") and scorer.get("teamId") is not None:
                scores[str(scorer["teamId"])] = value
        return scores

try:
    from fantrax_data import STAGE_TWO_LEAGUE_ID
except ImportError:
    STAGE_TWO_LEAGUE_ID = "lklr1vl2mve7w1xg"

try:
    from fantrax_data import fetch_available_players
except ImportError:
    def fetch_available_players(week: int) -> list[dict]:
        return []

try:
    from fantrax_data import fetch_fantasypros_weekly_rankings
except ImportError:
    def fetch_fantasypros_weekly_rankings(week: int) -> list[dict]:
        return []


ASSET_DIR = Path(__file__).parent / "assets"


# Logos are inlined into the page HTML on every rerun and shown at 250px at
# most, so ship a 512px WebP (sharp on 2x screens) instead of the 1254px,
# ~2.5 MB source PNG. That keeps each rerun's HTML at ~1 MB instead of ~100 MB.
LOGO_MAX_PIXELS = 512


@st.cache_resource(show_spinner=False)
def _logo_data_uri(filename: str, modified_ns: int) -> str:
    from PIL import Image

    with Image.open(ASSET_DIR / filename) as image:
        image.thumbnail((LOGO_MAX_PIXELS, LOGO_MAX_PIXELS), Image.LANCZOS)
        buffer = io.BytesIO()
        image.save(buffer, format="WEBP", quality=86, method=4)
    return f"data:image/webp;base64,{b64encode(buffer.getvalue()).decode('ascii')}"


def image_data_uri(filename: str) -> str:
    # The file's mtime is part of the cache key, so replacing a logo shows up at once.
    return _logo_data_uri(filename, (ASSET_DIR / filename).stat().st_mtime_ns)


DEFAULT_LOGO = "https://pbs.twimg.com/profile_images/2050674964735700992/VCvU540g_400x400.jpg"
LEAGUE_LOGO = image_data_uri("league-logo.png")
VAMPIRE_LOGO = image_data_uri("vampire.png")
KING_LOGO = image_data_uri("king.png")
JUGGERNAUT_LOGO = image_data_uri("juggernaut.png")
HYDRA_LOGO = image_data_uri("hydra.png")
GAMBLER_LOGO = image_data_uri("gambler.png")
ALPHA_LOGO = image_data_uri("alpha.png")
MORTAL_LOGO = image_data_uri("mortal.png")
ORACLE_LOGO = image_data_uri("oracle.png")
KNIGHT_LOGO = image_data_uri("knight.png")
WIZARD_LOGO = image_data_uri("wizard.png")
GUARDIAN_LOGO = image_data_uri("guardian.png")
HUNTER_LOGO = image_data_uri("hunter.png")
SIREN_LOGO = image_data_uri("siren.png")
CERBERUS_LOGO = image_data_uri("cerberus.png")
WEREWOLF_LOGO = image_data_uri("werewolf.png")
DRACULA_LOGO = image_data_uri("dracula.png")

CREATURES = [
    {
        "name": "The King",
        "emoji": "👑",
        "lives": 5,
        "ability": "Royal Decree",
        "rule": "Claims the first pick, then drafts again at the end of Round 1.",
        "accent": "#d6ad59",
        "logo": KING_LOGO,
    },
    {
        "name": "The Juggernaut",
        "emoji": "🦾",
        "lives": 6,
        "ability": "Unstoppable Force",
        "rule": "Gains +2 for every opponent left beneath its score each week.",
        "accent": "#b75645",
        "logo": JUGGERNAUT_LOGO,
    },
    {
        "name": "The Hydra",
        "emoji": "🐍",
        "lives": 2,
        "ability": "Two-Week Severance",
        "rule": "Only back-to-back victories can sever one of its lives.",
        "accent": "#5d9b72",
        "logo": HYDRA_LOGO,
    },
    {
        "name": "The Oracle",
        "emoji": "🔮",
        "lives": 4,
        "ability": "Foretold Victory",
        "rule": "Foresees three random midseason weeks and gains +20 in each.",
        "accent": "#9974bd",
        "logo": ORACLE_LOGO,
    },
    {
        "name": "The Knight",
        "emoji": "⚔️",
        "lives": 4,
        "ability": "Last Stand",
        "rule": "Begins with no bonus. Every life lost adds +5 to each weekly score, up to +15 on its final life.",
        "accent": "#8fa8bc",
        "logo": KNIGHT_LOGO,
    },
    {
        "name": "The Wizard",
        "emoji": "🧙",
        "lives": 3,
        "ability": "Withering Hex",
        "rule": "Curses one random player in your starting lineup every week.",
        "accent": "#526fb1",
        "logo": WIZARD_LOGO,
    },
    {
        "name": "The Guardian",
        "emoji": "🛡️",
        "lives": 4,
        "ability": "Sacred Protection",
        "rule": "Shields its two highest scorers from being stolen that week.",
        "accent": "#4f91a7",
        "logo": GUARDIAN_LOGO,
    },
    {
        "name": "The Hunter",
        "emoji": "🏹",
        "lives": 3,
        "ability": "Marked Prey",
        "rule": "Each victory over you adds a permanent +2 to its future scores.",
        "accent": "#af7041",
        "logo": HUNTER_LOGO,
    },
    {
        "name": "The Gambler",
        "emoji": "🎲",
        "lives": 3,
        "ability": "Double or Nothing",
        "rule": "Flips fate each week: a 50–50 chance at +12 or −8.",
        "accent": "#b94355",
        "logo": GAMBLER_LOGO,
    },
    {
        "name": "The Alpha",
        "emoji": "🐺",
        "lives": 3,
        "ability": "First Among Beasts",
        "rule": "Muscles its way to an additional selection in Round 2.",
        "accent": "#817f85",
        "logo": ALPHA_LOGO,
    },
    {
        "name": "The Mortal",
        "emoji": "🕯️",
        "lives": 2,
        "ability": "No Dark Gift",
        "rule": "No gift. No curse. Only a roster and the will to survive.",
        "accent": "#a78d6b",
        "logo": MORTAL_LOGO,
    },
]

PLAYOFF_ROUND_NAMES = {19: "Wild Card", 20: "Divisional", 21: "Conference", 22: "Super Bowl"}


def week_label(week: int) -> str:
    round_name = PLAYOFF_ROUND_NAMES.get(int(week))
    return f"Week {int(week)} · {round_name}" if round_name else f"Week {int(week)}"


def is_playoff_week(week: int) -> bool:
    return int(week) > REGULAR_SEASON_WEEKS


# Stage 2 opens per realm the week after its last Stage 1 creature falls
# (see tier_two_start_week); Week 7 is only a display default before that.
TIER_TWO_START_WEEK = 7
TIER_TWO_WEEKS = list(range(TIER_TWO_START_WEEK, SEASON_WEEKS + 1))
# Season points: each fallen life banks this share of the Vampire's score for
# that week (for the Hydra and Cerberus, every week of the streak it took).
# Once Dracula falls, every week's score counts in full.
SCORE_RATES = {1: 0.04, 2: 0.20, 3: 0.67}
FREE_HUNT_RATE = 1.0
TIER_TWO_CREATURES = [
    {
        "name": "The Siren",
        "emoji": "🧜‍♀️",
        "lives": 2,
        "ability": "Fatal Chorus",
        "rule": "Charms your highest-projected starter at lineup lock. Your best eligible bench follower replaces them, and the charmed follower's actual points belong to the Siren.",
        "accent": "#22C7C9",
        "logo": SIREN_LOGO,
        "roster_size": 30,
    },
    {
        "name": "The Cerberus",
        "emoji": "🐕‍🦺",
        "lives": 1,
        "ability": "The Three Gates",
        "rule": "Must be beaten three weeks in a row. After the first severed head it gains +3; after the second it gains +6. Any loss or tie restores all three heads. Unlike the Hydra, every win over it unlocks a tribute.",
        "accent": "#B8E34D",
        "logo": CERBERUS_LOGO,
        "roster_size": 30,
    },
    {
        "name": "The Werewolf",
        "emoji": "🌕",
        "lives": 4,
        "ability": "The Turning",
        "rule": "Gains +3 for every stolen follower in your starting nine.",
        "accent": "#E56FA8",
        "logo": WEREWOLF_LOGO,
        "roster_size": 30,
    },
]

# Dracula opens per realm from the sheet's Tier3 switch (see tier_three_start_week);
# Week 11 is only a display default before that.
TIER_THREE_START_WEEK = 11
TIER_THREE_WEEKS = list(range(TIER_THREE_START_WEEK, SEASON_WEEKS + 1))
TIER_THREE_CREATURES = [
    {
        "name": "Dracula",
        "emoji": "🦇",
        "lives": 3,
        "ability": "The Final Form",
        "rule": "Begins with no bonus. After losing one life he gains +10 each week; on his final life he gains +25.",
        "accent": "#E1062C",
        "logo": DRACULA_LOGO,
        "roster_size": 50,
    },
]

# Creatures whose lives come from their own tier's state, not the First Wave realm state.
LATER_TIER_NAMES = {creature["name"] for creature in (*TIER_TWO_CREATURES, *TIER_THREE_CREATURES)}

# Dracula's 50-player court, hard-coded instead of a Fantrax league.
# (position, player, Fantrax player ID, NFL team); IDs keep official FPts.
DRACULA_ROSTER = [
    ("QB", "Josh Allen", "04mnz", "BUF"),
    ("QB", "Joe Burrow", "05gtu", "CIN"),
    ("QB", "Brock Purdy", "060tt", "SF"),
    ("QB", "Caleb Williams", "06jdx", "CHI"),
    ("QB", "Trevor Lawrence", "05rlt", "JAX"),
    ("RB", "Jahmyr Gibbs", "06anq", "DET"),
    ("RB", "Kenneth Walker III", "060lt", "KC"),
    ("RB", "Bijan Robinson", "06anf", "ATL"),
    ("RB", "Christian McCaffrey", "048xf", "SF"),
    ("RB", "James Cook III", "060rf", "BUF"),
    ("RB", "Chuba Hubbard", "05roy", "CAR"),
    ("RB", "Bucky Irving", "06l7s", "TB"),
    ("RB", "Javonte Williams", "05rmz", "DAL"),
    ("RB", "D'Andre Swift", "05gu2", "CHI"),
    ("RB", "Bhayshul Tuten", "06s78", "JAX"),
    ("RB", "Jaylen Warren", "0614z", "PIT"),
    ("RB", "Jonathan Taylor", "05gu7", "IND"),
    ("RB", "Kyren Williams", "060ry", "LAR"),
    ("RB", "Chase Brown", "06aqy", "CIN"),
    ("RB", "Derrick Henry", "03wra", "BAL"),
    ("WR", "Jaxon Smith-Njigba", "06an9", "SEA"),
    ("WR", "Ja'Marr Chase", "05rlf", "CIN"),
    ("WR", "Amon-Ra St. Brown", "05roj", "DET"),
    ("WR", "CeeDee Lamb", "05gu3", "DAL"),
    ("WR", "Malik Nabers", "06je1", "NYG"),
    ("WR", "Christian Watson", "060kh", "GB"),
    ("WR", "Tee Higgins", "05gui", "CIN"),
    ("WR", "Matthew Golden", "06s4y", "GB"),
    ("WR", "Justin Jefferson", "05gu5", "MIN"),
    ("WR", "Chris Olave", "060kf", "NO"),
    ("WR", "Drake London", "060jr", "ATL"),
    ("WR", "Parker Washington", "06arv", "JAX"),
    ("WR", "Nico Collins", "05rnp", "HOU"),
    ("WR", "Zay Flowers", "06anj", "BAL"),
    ("WR", "Luther Burden III", "06s4x", "CHI"),
    ("TE", "Brock Bowers", "06je0", "LV"),
    ("TE", "Trey McBride", "060qz", "ARI"),
    ("TE", "George Kittle", "04cf1", "SF"),
    ("TE", "Isaiah Likely", "060s4", "NYG"),
    ("TE", "Colston Loveland", "06rpw", "CHI"),
    ("K", "Ka'imi Fairbairn", "040uv", "HOU"),
    ("K", "Cam Little", "06la8", "JAX"),
    ("K", "Will Reichard", "06lb1", "MIN"),
    ("K", "Brandon Aubrey", "06cpc", "DAL"),
    ("K", "Evan McPherson", "05rpl", "CIN"),
    ("DST", "Minnesota", "20240", "MIN"),
    ("DST", "Seattle", "20320", "SEA"),
    ("DST", "Jacksonville", "20110", "JAX"),
    ("DST", "Denver", "20130", "DEN"),
    ("DST", "Pittsburgh", "20080", "PIT"),
]


def dracula_roster_rows(week: int) -> list[dict]:
    return [
        {
            "week": int(week),
            "team_id": "dracula",
            "team": "Dracula",
            "lives_remaining": None,
            "player_id": player_id,
            "player": player,
            "position": position,
            "nfl_team": nfl_team,
            "status": "ROSTERED",
            "score": None,
        }
        for position, player, player_id, nfl_team in DRACULA_ROSTER
    ]


VAMPIRE_TEAM = {
    "name": "The Vampire",
    "emoji": "🧛",
    "lives": None,
    "ability": "The Endless Hunger",
    "rule": "Outscore the hunted, take a life, and steal one player from the fallen roster.",
    "accent": "#9f2639",
    "logo": VAMPIRE_LOGO,
}

TEAM_LORE = {
    "The Vampire": (
        "For generations, the league has whispered of a twelfth invitation written in blood and delivered without a sender. "
        "This season, it found you. The Vampire does not defend a finite store of lives—it hunts. Every weekly victory opens a vein in another creature's roster, allowing one player to be claimed as tribute. "
        "It begins with the same twenty-player roster as every rival, but unlike the hunted, its roster can change from week to week as stolen players join an twenty-two-week campaign to extinguish every bloodline before the final dawn."
    ),
    "The King": (
        "The King ruled the old leagues before schedules were kept and champions were crowned beneath electric light. He enters with five lives, a court of scouts, and the ancient privilege of first choice. "
        "His Royal Decree bends the opening round around his throne, granting both the first selection and a bonus pick after every rival has spoken. Deep benches gather around him quickly; bringing down the crown will require surviving the kingdom it builds."
    ),
    "The Juggernaut": (
        "No record names the smith who forged the armor, only the cities flattened beneath it. The Juggernaut carries six lives—more than any creature in the hunt—and grows stronger whenever the week's standings place another team below its score. "
        "Every conquered opponent adds two points to its total, turning a strong week into an avalanche. It cannot be reasoned with, frightened, or slowed. The only answer is to score enough that the march finally stops."
    ),
    "The Hydra": (
        "Deep below the stadium, something learned to grow new heads from every defeat. The Hydra possesses only two lives, yet neither can be taken with a single victory. "
        "To cauterize the wound, The Vampire must outscore it in consecutive weeks; fail the second test and the creature returns whole, hissing from the same darkness. Its roster may look mortal on paper, but the schedule itself is its shield. Against the Hydra, timing is deadlier than strength."
    ),
    "The Oracle": (
        "The Oracle has already watched this season end a thousand different ways. She speaks rarely, keeps four lives behind the veil, and has marked three hidden weeks in the middle of the calendar. "
        "When those prophecies arrive, twenty points appear as though they had always been there. No opponent knows which weeks she has foreseen until the vision becomes reality. To hunt her is to prepare for a score that may suddenly stand twenty points taller than expected."
    ),
    "The Knight": (
        "The Knight was buried in armor after a final defense that lasted three nights. The invitation woke him before the fourth. He begins with four lives and no scoring bonus, but each wound draws more power from the oath sealed inside his steel. "
        "Every life lost adds five points to each weekly score, climbing to a fifteen-point last stand on his final life. Weakening the Knight does not make him safer. It only strips away restraint."
    ),
    "The Wizard": (
        "The Wizard studies a playbook written in moving ink, where every lineup contains one name destined to fail. Each week he reaches across the matchup and places a Withering Hex upon one random opposing starter. "
        "Projections bend, certainty disappears, and a trusted player becomes a liability without warning. Behind three lives and a disciplined roster, he prefers confusion to confrontation. Beating him means building a lineup strong enough to survive the one piece he quietly breaks."
    ),
    "The Guardian": (
        "The Guardian was made to protect treasures too dangerous to possess. Now it stands over four lives and treats the best performances on its roster as sacred relics. "
        "Even when defeated, its two highest-scoring players that week remain beyond The Vampire's reach; the rest may be claimed, but its brightest weapons stay behind the shield. Victory against the Guardian is therefore only half the puzzle. The true prize must be found among the players it failed to protect."
    ),
    "The Hunter": (
        "Long before The Vampire received the invitation, The Hunter had already begun tracking it. Patient, practical, and carrying three lives, he turns every victory over you into permanent momentum. "
        "Each week he outscores The Vampire, two points are added to every score he produces thereafter. A single loss leaves a scar; repeated losses create a predator that becomes harder to escape with every meeting. He is the only creature in the league whose favorite quarry is hunting back."
    ),
    "The Gambler": (
        "The Gambler arrived with no luggage, four aces, and a coin that has never landed on its edge. Every week he wagers his score against the dark: an even chance to gain twelve points or surrender eight. "
        "Across three lives, fortune can make him look untouchable one Sunday and doomed the next. Strategy matters around him, but never entirely. To face The Gambler is to accept that the matchup may be decided by a flip no projection can see."
    ),
    "The Alpha": (
        "The Alpha does not join a pack; the pack forms around it. Its howl secures an additional second-round draft pick, placing another premium player beneath its command before the season begins. "
        "With three lives and a roster built to overwhelm, it values dominance over deception. The Alpha wants every opponent to see it coming, because fear is part of the advantage. To take its lives, The Vampire must break both the lineup and the certainty that follows it."
    ),
    "The Mortal": (
        "No prophecy announced The Mortal. No curse protects him, no hidden bonus changes his score, and only two lives stand between him and elimination. Yet every ancient creature in the league watches him carefully. "
        "Mortals built fantasy football, learned its patterns, and survived by making better choices than monsters who believed power was enough. He enters with nothing except the standard roster and the freedom of having no trick to expose. Sometimes the simplest threat is the one the darkness overlooks."
    ),
    "The Siren": (
        "Melusine waits beneath the black water with two lives and a song calibrated to the strongest name in your lineup. "
        "At lineup lock, her Fatal Chorus charms your highest-projected starter, forces the best eligible follower from your bench into the vacancy, and carries every point scored by the charmed player across the water to her own total."
    ),
    "The Cerberus": (
        "Cindermaw guards the three gates with three heads but only one life. A single victory merely severs the first head; a second consecutive victory severs another. "
        "Each wound enrages what remains, granting three points after the first and six after the second. Lose or tie before the third straight victory and every head grows back. "
        "Yet unlike the Hydra, Cindermaw cannot guard his kennel: every victory over him, even one that only severs a head, lets The Vampire steal a follower."
    ),
    "The Werewolf": (
        "Lucian the Werewolf hunts the scent of stolen blood across four lives. Every stolen follower in your starting nine strengthens The Turning by three points. "
        "The stolen remain yours whether Lucian wins or loses; their presence alone feeds the pack's weekly bonus."
    ),
    "Dracula": (
        "At the pyramid's summit waits Dracula, the first hunger and the last opponent. Fifty followers fill his court, and three lives guard the final dawn. "
        "His power deepens as defeat approaches: no bonus at full strength, ten points after the first wound, and twenty-five points each week in his final form."
    ),
}

ALL_TEAMS = [VAMPIRE_TEAM, *CREATURES]
CREATURE_LABELS = {
    "The King": "Aurelian the King",
    "The Juggernaut": "Brakk the Juggernaut",
    "The Hydra": "Vesper the Hydra",
    "The Oracle": "Sibyl the Oracle",
    "The Knight": "Roland the Knight",
    "The Wizard": "Eldrin the Wizard",
    "The Guardian": "Aegis the Guardian",
    "The Hunter": "Garrick the Hunter",
    "The Gambler": "Rook the Gambler",
    "The Alpha": "Fenrir the Alpha",
    "The Mortal": "Elias the Mortal",
    "The Siren": "Melusine the Siren",
    "The Cerberus": "Cindermaw the Cerberus",
    "The Werewolf": "Lucian the Werewolf",
    "Dracula": "Dracula, Lord of the Hunt",
}
BASE_ROSTER = [("QB", 2), ("RB", 6), ("WR", 6), ("TE", 2), ("DST", 2), ("K", 2)]
VAMPIRE_ROSTER = BASE_ROSTER
VAMPIRE_SHEET_ID = "15PuUSykO7h835WDMpThGmdWPNkckEUpiBW05pFO8NAs"


@st.cache_data(ttl=30, show_spinner=False)
def load_vampire_sheet() -> tuple[list[str], list[dict[str, str]]]:
    """Read the public lineup tracker as CSV; no Google credentials are stored in the app."""
    import requests

    url = f"https://docs.google.com/spreadsheets/d/{VAMPIRE_SHEET_ID}/export?format=csv&gid=0"
    response = requests.get(url, timeout=15)
    response.raise_for_status()
    reader = csv.DictReader(io.StringIO(response.content.decode("utf-8-sig")))
    headers = [str(field or "").strip() for field in (reader.fieldnames or [])]
    teams = [field for field in headers[2:] if field]
    rows = []
    for row in reader:
        rows.append({str(key).strip(): str(value or "").strip() for key, value in row.items() if key})
    return teams, rows


@st.cache_data(ttl=3600, show_spinner=False)
def fantrax_player_directory() -> dict:
    players = fetch_player_directory()
    # A refusal or an outage can come back as a tiny dict (an "error" object)
    # instead of thousands of players; raising keeps it out of the cache.
    if not isinstance(players, dict) or "error" in players or len(players) < 500:
        raise RuntimeError("Fantrax returned no player directory.")
    return players


# ---------------------------------------------------------------------------
# Week-aware caching
#
# A week whose NFL games are all final never changes again (apart from rare
# stat corrections), yet the realm history replays every one of those weeks.
# So each week's Fantrax data is cached by how settled the week is:
#   live    - games still to play: refetched every 30-60s as before
#   recent  - the latest finished week: refetched every 10 minutes, which
#             picks up late scoring and stat corrections
#   settled - older finished weeks: refetched every 12 hours
# The "Check in on the battle" button refreshes live and recent weeks only.
# ---------------------------------------------------------------------------
LIVE_WEEK_SECONDS = {"roster": 30, "scores": 60, "rankings": 900}
RECENT_WEEK_SECONDS = 600
SETTLED_WEEK_SECONDS = 12 * 3600
FAILURE_BACKOFF_SECONDS = 60
NFL_SEASON = int(load_snapshot().get("season") or 2026)


class FetchBackoff(RuntimeError):
    """A source failed moments ago; skip it instead of waiting on another timeout."""


@st.cache_resource(show_spinner=False)
def _shared_fetch_state() -> dict:
    """Process-wide (all viewers): finished NFL weeks, the refresh counter, recent failures."""
    return {"final_games": {}, "refresh_nonce": 0, "failures": {}}


_rerun_memo: dict = {}  # Reset on every rerun, because the script re-executes.


def rerun_memo(key: tuple, build):
    """Build a value once per rerun; many tabs ask for the same week's data."""
    if key not in _rerun_memo:
        _rerun_memo[key] = build()
    return _rerun_memo[key]


def guarded_fetch(kind: str, week: int, fetch):
    """Run a fetch, but after a failure skip that source for a minute so an outage
    does not stall every rerun on network timeouts. Failures are never cached."""
    failures = _shared_fetch_state()["failures"]
    key = (kind, int(week))
    failed_at = failures.get(key)
    if failed_at is not None and time.time() - failed_at < FAILURE_BACKOFF_SECONDS:
        raise FetchBackoff(kind)
    try:
        result = fetch()
    except Exception:
        failures[key] = time.time()
        raise
    failures.pop(key, None)
    return result


@st.cache_data(ttl=90, show_spinner=False, max_entries=64)
def _nfl_week_games_live(season: int, week: int, refresh_nonce: int) -> list[dict]:
    return fetch_week_games(int(season), int(week))


def nfl_week_games(season: int, week: int) -> list[dict]:
    """NFL game states; once every game in a week is final it is kept for good."""
    shared = _shared_fetch_state()
    key = (int(season), int(week))
    if key not in shared["final_games"]:
        games = _nfl_week_games_live(int(season), int(week), shared["refresh_nonce"])
        if not games_are_final(games):
            return games
        shared["final_games"][key] = games
    return copy.deepcopy(shared["final_games"][key])


def nfl_week_is_final(week: int) -> bool:
    if not 1 <= int(week) <= SEASON_WEEKS:
        return False
    try:
        return games_are_final(nfl_week_games(NFL_SEASON, int(week)))
    except Exception:
        return False


def week_cache_tier(week: int) -> str:
    if not nfl_week_is_final(week):
        return "live"
    if int(week) < SEASON_WEEKS and nfl_week_is_final(int(week) + 1):
        return "settled"
    return "recent"


def week_cache_token(week: int, kind: str) -> str:
    """Cache-key part that expires on the schedule for this week's tier."""
    tier = week_cache_tier(week)
    seconds = {"live": LIVE_WEEK_SECONDS[kind], "recent": RECENT_WEEK_SECONDS, "settled": SETTLED_WEEK_SECONDS}[tier]
    nonce = 0 if tier == "settled" else _shared_fetch_state()["refresh_nonce"]
    return f"{tier}:{int(time.time() // seconds)}:{nonce}"


def refresh_live_weeks() -> None:
    """Refetch the live and latest finished week; settled weeks keep their cache."""
    shared = _shared_fetch_state()
    shared["refresh_nonce"] += 1
    shared["failures"].clear()
    fantrax_standings.clear()
    fantrax_player_directory.clear()
    _player_directory_index.clear()


@st.cache_resource(ttl=3600, show_spinner=False)
def _player_directory_index() -> dict[str, list[tuple[str, dict]]]:
    """Fantrax players grouped by match key, built once instead of on every overlay."""
    # Names are not unique in Fantrax (e.g. Justin Jefferson MIN WR vs CLE LB),
    # so keep every candidate and resolve by slot position later.
    index: dict[str, list[tuple[str, dict]]] = {}
    for player_id, player in fantrax_player_directory().items():
        name = display_player_name(player.get("name", ""))
        if name:
            index.setdefault(player_match_key(name), []).append((str(player_id), player))
    return index


def player_directory_index() -> dict[str, list[tuple[str, dict]]]:
    try:
        return guarded_fetch("directory", 0, _player_directory_index)
    except Exception:
        return {}


def sheet_vampire_rows(week: int, base_rows: list[dict], team_name: str | None = None) -> list[dict]:
    """Overlay the selected Google Sheet column onto the Vampire roster."""
    team_name = team_name or active_vampire_name
    creature_rows = [row for row in base_rows if row.get("team") not in {"The Vampire", team_name}]
    if not vampire_sheet_rows:
        return creature_rows
    week_rows = [row for row in vampire_sheet_rows if str(row.get("Week", "")) == str(int(week))]
    if not week_rows:
        return creature_rows
    slots = []
    for row in week_rows:
        slot = str(row.get("Slot", "")).strip()
        player_name = str(row.get(team_name, "")).strip()
        if not slot or slot.lower().startswith(("stolen", "tier")) or not player_name:
            continue
        if slot == "K1" and any(existing_slot == "K1" for existing_slot, _ in slots):
            slot = "K2"
        slots.append((slot, player_name))
    if not slots:
        return creature_rows

    base_vampire = [row for row in base_rows if row.get("team") == "The Vampire" or row.get("team") == team_name]
    lives = next((row.get("lives_remaining") for row in base_vampire if row.get("lives_remaining") is not None), None)
    by_name = {player_match_key(row.get("player", "")): row for row in base_vampire}
    by_directory_name = player_directory_index()
    league_player_ids = {str(row.get("player_id", "")) for row in base_rows}

    def directory_match(name_key: str, position: str) -> tuple[str, dict] | None:
        candidates = by_directory_name.get(name_key, [])
        if not candidates:
            return None
        flex_positions = {"RB", "WR", "TE"} if position in {"RWT FLEX", "FLX", "FLEX"} else {position}
        return max(
            candidates,
            key=lambda entry: (
                str(entry[1].get("position", "")) in flex_positions,
                entry[0] in league_player_ids,
            ),
        )
    defense_ids = {defense_match_key(name): (team_id, nfl_team) for team_id, (name, nfl_team) in DEFENSE_TEAMS.items()}

    rebuilt = []
    for slot, player_name in slots:
        clean_name = re.sub(r"\s*\([^)]*\)\s*$", "", player_name).strip()
        existing = by_name.get(player_match_key(clean_name), {})
        position = slot.rstrip("0123456789")
        directory_entry = directory_match(player_match_key(clean_name), position)
        player_id = str(existing.get("player_id", ""))
        player_info = {}
        if directory_entry:
            player_id, player_info = directory_entry
        defense_key = defense_match_key(clean_name)
        if position == "DST" and defense_key in defense_ids:
            player_id, nfl_team = defense_ids[defense_key]
        else:
            nfl_team = str(existing.get("nfl_team") or player_info.get("team") or "FA")
        rebuilt.append({
            "week": int(week),
            "team_id": str(existing.get("team_id", "vampire-sheet")),
            "team": team_name,
            "lives_remaining": lives,
            "player_id": player_id,
            "player": clean_name,
            "position": position,
            "nfl_team": nfl_team,
            "status": "ROSTERED",
            "score": None,
            "slot": slot,
        })
    return creature_rows + rebuilt


@st.cache_data(show_spinner=False, max_entries=256)
def _stage_one_roster_cached(week: int, cache_token: str) -> list[dict]:
    rows = fetch_roster_week(int(week), fantrax_player_directory())
    if not rows:
        raise ValueError("Fantrax returned no Stage 1 rosters.")  # never cache an empty week
    return rows


@st.cache_data(show_spinner=False, max_entries=256)
def _stage_two_roster_cached(week: int, cache_token: str) -> list[dict]:
    return fetch_roster_week(int(week), fantrax_player_directory(), STAGE_TWO_LEAGUE_ID)


def stage_one_roster(week: int) -> tuple[list[dict], str]:
    """Raw Stage 1 Fantrax rosters, falling back to the saved snapshot."""
    try:
        rows = guarded_fetch(
            "stage_one_roster", week,
            lambda: _stage_one_roster_cached(int(week), week_cache_token(int(week), "roster")),
        )
        return rows, "live"
    except Exception:
        return load_snapshot().get("rosters", {}).get(str(min(int(week), REGULAR_SEASON_WEEKS)), []), "snapshot"


def stage_two_roster_rows(week: int) -> list[dict]:
    """Siren, Cerberus and Werewolf rosters from the separate Stage 2 league."""
    try:
        return guarded_fetch(
            "stage_two_roster", week,
            lambda: _stage_two_roster_cached(int(week), week_cache_token(int(week), "roster")),
        )
    except Exception:
        return []


def _copy_rows(rows: list[dict]) -> list[dict]:
    # Rows are flat dicts, so this is a full copy: callers may edit them freely.
    return [dict(row) for row in rows]


def fantrax_roster_for_week(week: int) -> tuple[list[dict], str]:
    """Every creature roster plus the active Vampire's sheet lineup for one week."""
    def build() -> tuple[list[dict], str]:
        rows, source = stage_one_roster(int(week))
        rows = rows + stage_two_roster_rows(int(week)) + dracula_roster_rows(int(week))
        return sheet_vampire_rows(int(week), rows), source

    rows, source = rerun_memo(("roster", int(week), active_vampire_name), build)
    return _copy_rows(rows), source


def vampire_world_rosters(week: int) -> dict[str, list[dict]]:
    """Build one sheet-backed Vampire roster per universe from the shared Fantrax pool."""
    def build() -> dict[str, list[dict]]:
        raw, _ = stage_one_roster(int(week))
        return {
            name: [row for row in sheet_vampire_rows(int(week), raw, name) if row.get("team") == name]
            for name in vampire_sheet_teams
        }

    worlds = rerun_memo(("worlds", int(week)), build)
    return {name: _copy_rows(rows) for name, rows in worlds.items()}


@st.cache_data(ttl=300, show_spinner=False)
def fantrax_standings() -> tuple[list[dict], str]:
    try:
        rows = fetch_standings()
        if rows:
            return rows, "live"
    except Exception:
        pass
    return load_snapshot().get("standings", []), "snapshot"


@st.cache_data(show_spinner=False, max_entries=256)
def _player_scores_cached(week: int, cache_token: str) -> dict[str, float]:
    scores = fetch_player_scores(int(week))
    if not scores and not cache_token.startswith("live"):
        raise ValueError("Fantrax returned no scores for a finished week.")  # don't keep a blank result
    return scores


def fantrax_player_scores(week: int) -> dict[str, float]:
    """Official weekly FPts by player id. Treat the result as read-only."""
    return rerun_memo(
        ("scores", int(week)),
        lambda: guarded_fetch(
            "scores", week,
            lambda: _player_scores_cached(int(week), week_cache_token(int(week), "scores")),
        ),
    )


@st.cache_data(ttl=60, show_spinner=False)
def fantrax_available_players(week: int) -> list[dict]:
    return fetch_available_players(int(week))


@st.cache_data(show_spinner=False, max_entries=128)
def _fantasypros_rankings_cached(week: int, cache_token: str) -> list[dict]:
    rankings = fetch_fantasypros_weekly_rankings(int(week))
    if not rankings and not cache_token.startswith("live"):
        raise ValueError("FantasyPros returned no rankings for a finished week.")
    return rankings


def fantasypros_weekly_rankings(week: int) -> list[dict]:
    return guarded_fetch(
        "rankings", week,
        lambda: _fantasypros_rankings_cached(int(week), week_cache_token(int(week), "rankings")),
    )


def _run_in_parallel(work, items) -> None:
    """Run work(item) on a small thread pool inside this rerun's script context."""
    script_context = get_script_run_ctx()

    def run(item):
        add_script_run_ctx(threading.current_thread(), script_context)
        try:
            work(item)
        except Exception:
            pass  # The normal code path reports failures.

    with ThreadPoolExecutor(max_workers=6) as pool:
        list(pool.map(run, list(items)))


def prefetch_nfl_weeks(first_week: int) -> None:
    """On a cold start, load the NFL weeks in parallel instead of one by one."""
    if not _shared_fetch_state()["final_games"]:
        _run_in_parallel(nfl_week_is_final, range(max(1, int(first_week)), SEASON_WEEKS + 1))


def prefetch_weeks(weeks) -> None:
    """Warm each week's Fantrax caches in parallel. A cold start otherwise makes
    ~5 requests per week one after another (about 3.5s per week)."""
    def warm_week(week: int) -> None:
        stage_one_roster(week)
        stage_two_roster_rows(week)
        guarded_fetch(
            "scores", week,
            lambda: _player_scores_cached(int(week), week_cache_token(int(week), "scores")),
        )

    try:
        fantrax_player_directory()  # Shared input: fetch once before the workers start.
    except Exception:
        pass
    _run_in_parallel(warm_week, [int(week) for week in weeks])


def automatic_active_week(snapshot: dict) -> tuple[int, int]:
    """Advance after the last NFL game of a week reaches final."""
    season = int(snapshot.get("season") or 2026)
    week = max(1, min(SEASON_WEEKS, int(snapshot.get("current_week", 1))))
    while week < SEASON_WEEKS:
        try:
            games = nfl_week_games(season, week)
        except Exception:
            break
        if not games_are_final(games):
            break
        week += 1
    return week, season


def lineup_is_playable(lineup: list[dict], week: int) -> bool:
    """Nine starters, except in the playoffs, when too few NFL teams are left to
    promise a follower at every position: an empty slot there scores 0."""
    return len(lineup) == 9 or (is_playoff_week(week) and bool(lineup))


def add_fantrax_player_scores(rows: list[dict], week: int) -> tuple[list[dict], str]:
    try:
        scores = fantrax_player_scores(int(week))
    except Exception:
        return rows, "unavailable"
    scored_rows = []
    for original in rows:
        row = dict(original)
        player_id = str(row.get("player_id", ""))
        if player_id in scores:
            row["score"] = scores[player_id]
        scored_rows.append(row)
    return scored_rows, "live"


def send_lineup_to_discord(submission: dict) -> None:
    """Post a completed Vampire roster without storing the webhook in code."""
    import requests

    webhook_url = str(st.secrets.get("DISCORD_WEBHOOK_URL", "")).strip()
    if not webhook_url:
        raise RuntimeError("DISCORD_WEBHOOK_URL is missing from Streamlit Secrets.")

    position_order = ("QB", "RB", "WR", "TE", "K", "DST")
    fields = []
    copy_names = []
    for position in position_order:
        players = submission["lineup"].get(position, [])
        copy_names.extend(str(player.get("player", "")).strip() for player in players)
        player_lines = [
            f'''{index}. {player.get("player", "—")} ({player.get("nfl_team", "Other")})'''
            for index, player in enumerate(players, 1)
        ]
        fields.append(
            {
                "name": position,
                "value": "\n".join(player_lines) or "—",
                "inline": position not in {"RB", "WR"},
            }
        )

    payload = {
        "username": "The Vampire Hunt",
        "content": "Copy the lines inside the block into this Vampire's team column, starting at QB1:\n```\n" + "\n".join(copy_names + [""]) + "\n```",
        "embeds": [
            {
                "title": f'''🧛 New Vampire: {submission["team_name"]}''',
                "description": f'''A new roster has entered the Week {submission["week"]} hunt.''',
                "color": 10430009,
                "fields": fields,
                "footer": {"text": "20-player roster · Submitted through The Vampire Hunt"},
            }
        ],
    }
    response = requests.post(webhook_url, json=payload, timeout=15)
    response.raise_for_status()


def send_tribute_to_discord(owner: str, week: int, creature: str, follower: str) -> None:
    """Queue one confirmed weekly tribute for entry in the public realm sheet."""
    import requests

    webhook_url = str(st.secrets.get("DISCORD_WEBHOOK_URL", "")).strip()
    if not webhook_url:
        raise RuntimeError("The Discord webhook is not configured.")
    message = (
        f"🩸 **{owner} the Vampire has stolen {follower} from {team_label(creature)}!**\n"
        f"Week {week} · Tribute claimed using the current scoreboard.\n"
        f"Sheet entry: `{owner}` · Week `{week}` · `Stolen` → `{follower}`"
    )
    response = requests.post(webhook_url, json={"username": "The Vampire Hunt", "content": message}, timeout=15)
    response.raise_for_status()


def send_stage_two_answer_to_discord(owner: str, week: int, accepted: bool) -> None:
    """Announce an owner's answer to the Stage II invitation."""
    import requests

    webhook_url = str(st.secrets.get("DISCORD_WEBHOOK_URL", "")).strip()
    if not webhook_url:
        raise RuntimeError("The Discord webhook is not configured.")
    if accepted:
        message = (
            f"🦇 **{owner} the Vampire has accepted the call of the Second Wave!**\n"
            f"The Siren, the Cerberus, and the Werewolf are waiting. Stage II begins in Week {week}.\n"
            f"Sheet entry: `{owner}` · `Tier2` row → `TRUE`"
        )
    else:
        message = (
            f"🐺 **{owner} the Vampire tried to decline the Second Wave... and was told no.**\n"
            f"There is no retirement plan for the undead. Stage II begins in Week {week} anyway.\n"
            f"Sheet entry: `{owner}` · `Tier2` row → `TRUE`"
        )
    response = requests.post(webhook_url, json={"username": "The Vampire Hunt", "content": message}, timeout=15)
    response.raise_for_status()


def send_stage_three_answer_to_discord(owner: str, week: int, accepted: bool) -> None:
    """Announce an owner's answer to Dracula's summons."""
    import requests

    webhook_url = str(st.secrets.get("DISCORD_WEBHOOK_URL", "")).strip()
    if not webhook_url:
        raise RuntimeError("The Discord webhook is not configured.")
    if accepted:
        message = (
            f"🦇 **{owner} the Vampire has answered Dracula's summons!**\n"
            f"The Second Wave is ash. The Lord of the Hunt descends with fifty followers. Tier III begins in Week {week}."
        )
    else:
        message = (
            f"🩸 **{owner} the Vampire tried to refuse Dracula... and Dracula was not asking.**\n"
            f"The throne room doors have already sealed behind them. Tier III begins in Week {week} anyway."
        )
    response = requests.post(webhook_url, json={"username": "The Vampire Hunt", "content": message}, timeout=15)
    response.raise_for_status()


LINEUP_SLOTS = ["QB", "RB", "RB", "WR", "WR", "TE", "RWT FLEX", "DST", "K"]


def _scored_first(row: dict) -> tuple[bool, float, str]:
    score = row.get("score")
    return isinstance(score, (int, float)), float(score or 0), str(row.get("player", ""))


def _projected_first(row: dict) -> tuple[bool, float, str]:
    projection = row.get("projection")
    return isinstance(projection, (int, float)), float(projection or 0), str(row.get("player", ""))


def best_ball_lineup(roster: list[dict], ranking_key=_scored_first) -> list[dict]:
    """Choose eligible starters by the supplied score key, filling flex last."""
    eligible = []
    seen_followers = set()
    for row in roster:
        if row.get("stolen"):
            continue
        follower_id = str(row.get("player_id") or "").strip() or str(row.get("player") or "").strip().casefold()
        if follower_id in seen_followers:
            continue
        seen_followers.add(follower_id)
        eligible.append(row)
    pools: dict[str, list[dict]] = {}
    for position in ("QB", "RB", "WR", "TE", "DST", "K"):
        pools[position] = sorted(
            [dict(row) for row in eligible if row.get("position") == position],
            key=ranking_key,
            reverse=True,
        )

    chosen: list[dict] = []

    def take(position: str, count: int) -> None:
        for _ in range(count):
            if pools[position]:
                row = pools[position].pop(0)
                row["slot"] = position
                chosen.append(row)

    take("QB", 1)
    take("RB", 2)
    take("WR", 2)
    take("TE", 1)
    flex_pool = sorted(pools["RB"] + pools["WR"] + pools["TE"], key=ranking_key, reverse=True)
    if flex_pool:
        flex = flex_pool[0]
        for pool in (pools["RB"], pools["WR"], pools["TE"]):
            pool[:] = [row for row in pool if row.get("player_id") != flex.get("player_id")]
        flex["slot"] = "RWT FLEX"
        chosen.append(flex)
    take("DST", 1)
    take("K", 1)
    slot_order = {slot: index for index, slot in enumerate(LINEUP_SLOTS)}
    return sorted(chosen, key=lambda row: slot_order.get(row.get("slot", ""), 99))


def follower_identity(row: dict) -> str:
    """Return the stable identity used to compare followers across lineup copies."""
    return str(row.get("player_id") or "").strip() or str(row.get("player") or "").strip().casefold()


def wizard_hex_adjustment(
    vampire_roster: list[dict],
    vampire_lineup: list[dict],
    target: dict,
) -> tuple[dict | None, float]:
    """Remove the cursed starter, then rebuild the Vampire's best legal lineup."""
    target_identity = follower_identity(target)
    reduced_roster = [row for row in vampire_roster if follower_identity(row) != target_identity]
    rebuilt_lineup = best_ball_lineup(reduced_roster)
    original_starters = {follower_identity(row) for row in vampire_lineup}
    replacement = next(
        (row for row in rebuilt_lineup if follower_identity(row) not in original_starters),
        None,
    )
    target_score = target.get("score")
    replacement_score = replacement.get("score") if replacement else None
    if isinstance(target_score, (int, float)) and isinstance(replacement_score, (int, float)):
        return replacement, max(0.0, float(target_score) - float(replacement_score))
    return replacement, 0.0


def seeded_pick(week: int, label: str, choices: list, universe: str = ""):
    digest = hashlib.sha256(f"et040dehmtxkchmx:{universe}:{week}:{label}".encode()).digest()
    return choices[int.from_bytes(digest[:8], "big") % len(choices)]


st.set_page_config(
    page_title="The Vampire Hunt",
    page_icon="🩸",
    layout="wide",
    initial_sidebar_state="collapsed",
)

try:
    vampire_sheet_teams, vampire_sheet_rows = load_vampire_sheet()
except Exception:
    vampire_sheet_teams, vampire_sheet_rows = [], []
if not vampire_sheet_teams:
    vampire_sheet_teams = ["Vampire"]
active_vampire_name = st.selectbox(
    "Vampire",
    vampire_sheet_teams,
    key="active_vampire_name",
    label_visibility="visible",
)
# The selected sheet column is the Vampire identity for this multiverse.
# Sheet overlays are rebuilt each rerun from cached Fantrax data, so changing
# Vampires needs no cache clearing.
VAMPIRE_TEAM["name"] = active_vampire_name
active_vampire_label = f"{active_vampire_name} the Vampire"
snapshot = load_snapshot()
# Bump to wipe data cached by older code on the next run in each server
# process. A push alone doesn't: finished weeks stay cached for 12 hours, and
# an unchanged function keeps its old entries. (2: rosters cached while
# Fantrax refused calls without an API key had no player names.)
CACHE_GENERATION = 4


@st.cache_resource(show_spinner=False)
def _cache_generation(generation: int) -> int:
    st.cache_data.clear()
    _player_directory_index.clear()
    return generation


_cache_generation(CACHE_GENERATION)
prefetch_nfl_weeks(int(snapshot.get("current_week", 1)))
active_week, nfl_season = automatic_active_week(snapshot)
prefetch_weeks(range(1, active_week + 1))
try:
    fantrax_player_directory()  # Cached on success, so this costs nothing normally.
except Exception as exc:
    # Without the directory no Vampire player can be matched to a score, which
    # silently replays the whole season as losses. Say so instead.
    st.error(
        "Fantrax isn't answering, so lives, scores and tiers below are out of date "
        f"until it does. ({exc})"
    )
# Local preview only (never set these on Streamlit Cloud):
# VH_PREVIEW_WEEK=9 jumps the app to that week, and VH_PREVIEW_STAGE_TWO=1
# treats every realm as having cleared Stage 1 the week before.
# VH_PREVIEW_STAGE_THREE=1 starts Dracula in the current week for every realm
# already in Stage 2; any other number pins his start week (e.g. 12).
PREVIEW_WEEK = os.environ.get("VH_PREVIEW_WEEK", "").strip()
if PREVIEW_WEEK.isdigit():
    active_week = max(1, min(SEASON_WEEKS, int(PREVIEW_WEEK)))
PREVIEW_STAGE_TWO = os.environ.get("VH_PREVIEW_STAGE_TWO", "").strip() == "1"
_preview_stage_three = os.environ.get("VH_PREVIEW_STAGE_THREE", "").strip()
PREVIEW_STAGE_THREE_WEEK = (
    (active_week if _preview_stage_three == "1" else int(_preview_stage_three))
    if _preview_stage_three.isdigit() else None
)
IS_LOCAL_PREVIEW = bool(PREVIEW_WEEK or PREVIEW_STAGE_TWO or PREVIEW_STAGE_THREE_WEEK)


SHEET_TRUE_VALUES = {"true", "t", "yes", "y", "x", "on", "✓", "✔"}


def tier_sheet_value(tier: int, realm_name: str | None = None) -> str:
    """Read one realm's tier switch: "true", "false", or a start week.

    Switches are found by their slot label alone, so the sheet can keep them
    in any Week row (currently 23, after the playoffs).

    Hand-typed switches (T, Yes, Y, X, a checkmark) all read as "true", and
    the slot label may be written "Tier3" or "Tier 3".
    """
    owner = realm_name or active_vampire_name
    slot_name = f"tier{int(tier)}"
    raw = next(
        (
            str(row.get(owner, "")).strip().casefold()
            for row in vampire_sheet_rows
            if re.sub(r"\s+", "", str(row.get("Slot", ""))).casefold() == slot_name
        ),
        "",
    )
    if raw in SHEET_TRUE_VALUES:
        return "true"
    return raw if raw.isdigit() else "false"


def tier_is_unlocked(tier: int, realm_name: str | None = None) -> bool:
    if int(tier) == 2:
        return tier_two_start_week(realm_name) is not None
    if int(tier) == 3:
        return tier_three_start_week(realm_name) is not None
    return tier_sheet_value(tier, realm_name) == "true"


tier_four_unlocked = tier_is_unlocked(4)
previous_active_week = st.session_state.get("_automatic_active_week")
if previous_active_week is not None and previous_active_week != active_week:
    # Move every primary week control forward in an already-open browser session.
    st.session_state["creature_roster_week"] = active_week
    st.session_state["scoreboard_week"] = active_week
    st.session_state["realm_summary_week"] = active_week
st.session_state["_automatic_active_week"] = active_week


def team_label(name: str) -> str:
    return active_vampire_label if name == active_vampire_name else CREATURE_LABELS.get(name, name)


def player_match_key(name: str) -> str:
    """Normalize punctuation and generational suffixes for cross-source matching."""
    return _player_match_key(str(name or ""))


@lru_cache(maxsize=None)  # Called ~100k times per rerun on a few thousand names.
def _player_match_key(name: str) -> str:
    value = name.lower().replace("’", "'")
    # Common short-name variants used by different fantasy data providers.
    value = re.sub(r"\bcam(?=\s+skattebo\b)", "cameron", value)
    value = re.sub(r"\bkenny(?=\s+gainwell\b)", "kenneth", value)
    value = re.sub(r"\b(?:chris|christian)(?=\s+brooks\b)", "christopher", value)
    value = re.sub(r"\bandy(?=\s+borregales\b)", "andres", value)
    value = re.sub(r"\b(jr|sr|ii|iii|iv|v)\.?\b", "", value)
    value = re.sub(r"[^a-z0-9]", "", value)
    return value


def defense_match_key(name: str) -> str:
    """Match either Fantrax's city label or a sheet's full NFL team name."""
    value = str(name or "").strip()
    mascots = (
        "49ers", "Bears", "Bengals", "Bills", "Broncos", "Browns", "Buccaneers",
        "Cardinals", "Chargers", "Chiefs", "Colts", "Commanders", "Cowboys",
        "Dolphins", "Eagles", "Falcons", "Giants", "Jaguars", "Jets", "Lions",
        "Packers", "Panthers", "Patriots", "Raiders", "Rams", "Ravens", "Saints",
        "Seahawks", "Steelers", "Texans", "Titans", "Vikings",
    )
    stripped = re.sub(rf"\s+(?:{'|'.join(mascots)})$", "", value, flags=re.I)
    key = player_match_key(stripped)
    return {"losangeles": "la", "newyork": "ny"}.get(key, key)


def stolen_followers_before(week: int, realm_name: str | None = None) -> dict[str, int]:
    """Map stolen follower names to their claim week in one Vampire realm."""
    realm_name = realm_name or active_vampire_name
    stolen = {}
    for sheet_row in vampire_sheet_rows:
        if str(sheet_row.get("Slot", "")).strip().lower() != "stolen":
            continue
        try:
            claimed_week = int(str(sheet_row.get("Week", "")).strip())
        except (TypeError, ValueError):
            continue
        if claimed_week >= int(week):
            continue
        name = re.sub(r"\s*\([^)]*\)\s*$", "", str(sheet_row.get(realm_name, "")).strip())
        key = player_match_key(name)
        if key:
            stolen[key] = claimed_week
    return stolen


def claimed_followers_for_owner(realm_name: str) -> list[tuple[str, int]]:
    """Keep the claimed name as written in the sheet for the lineup picker."""
    claims = {}
    for sheet_row in vampire_sheet_rows:
        if str(sheet_row.get("Slot", "")).strip().lower() != "stolen":
            continue
        try:
            claimed_week = int(str(sheet_row.get("Week", "")).strip())
        except (TypeError, ValueError):
            continue
        name = re.sub(r"\s*\([^)]*\)\s*$", "", str(sheet_row.get(realm_name, "")).strip())
        key = player_match_key(name)
        if key:
            claims[key] = (name, claimed_week)
    return sorted(claims.values(), key=lambda item: (item[1], item[0]))


def mark_stolen_creature_followers(rows: list[dict], week: int, realm_name: str | None = None) -> list[dict]:
    """Keep stolen followers visible on creature rosters, but score them at zero."""
    stolen = stolen_followers_before(week, realm_name)
    if not stolen:
        return rows
    # Tribute stays stolen in every later stage, including Second Wave rosters.
    creature_names = {creature["name"] for creature in (*CREATURES, *TIER_TWO_CREATURES, *TIER_THREE_CREATURES)}
    marked = []
    seen_stolen = set()
    for original in rows:
        row = dict(original)
        follower_key = player_match_key(row.get("player", ""))
        claimed_week = stolen.get(follower_key)
        if row.get("team") in creature_names and claimed_week is not None:
            row["stolen"] = True
            row["stolen_week"] = claimed_week
            row["score"] = 0.0
            seen_stolen.add(follower_key)
        marked.append(row)
    # A Fantrax transaction must not erase the historical creature slot.
    # The original Week 1 roster identifies which creature the follower came from.
    missing_stolen = set(stolen) - seen_stolen
    if missing_stolen:
        original_roster = enrich_roster_rows(load_snapshot().get("rosters", {}).get("1", []))
        for original in original_roster:
            follower_key = player_match_key(original.get("player", ""))
            if original.get("team") not in creature_names or follower_key not in missing_stolen:
                continue
            row = dict(original)
            row["week"] = int(week)
            row["stolen"] = True
            row["stolen_week"] = stolen[follower_key]
            row["score"] = 0.0
            marked.append(row)
            missing_stolen.remove(follower_key)
    return marked


def nfl_team_match_key(code: str) -> str:
    """Match the few NFL abbreviations Fantrax and FantasyPros spell differently."""
    value = str(code or "").upper().strip()
    return {"JAC": "JAX"}.get(value, value)


def add_weekly_projections(rows: list[dict], week: int) -> list[dict]:
    """Match FantasyPros weekly projections onto Fantrax/sheet roster rows."""
    try:
        rankings = fantasypros_weekly_rankings(int(week))
    except Exception:
        return [dict(row) for row in rows]
    by_player = {}
    by_defense = {}
    for ranked in rankings:
        projection = ranked.get("projection")
        if not isinstance(projection, (int, float)):
            continue
        position = str(ranked.get("position") or "")
        if position == "DST":
            by_defense.setdefault(nfl_team_match_key(ranked.get("nfl_team", "")), float(projection))
        else:
            by_player.setdefault((position, player_match_key(ranked.get("player", ""))), float(projection))
    projected_rows = []
    for original in rows:
        row = dict(original)
        position = str(row.get("position") or "")
        if position == "DST":
            projection = by_defense.get(nfl_team_match_key(row.get("nfl_team", "")))
        else:
            projection = by_player.get((position, player_match_key(row.get("player", ""))))
        if projection is not None:
            row["projection"] = projection
        projected_rows.append(row)
    return projected_rows


def mark_siren_target(rows: list[dict], week: int, realm_name: str) -> tuple[list[dict], dict | None]:
    """Flag the highest-projected member of the Vampire's projected starting nine."""
    if not 1 <= int(week) <= SEASON_WEEKS:
        return rows, None
    projected_rows = add_weekly_projections(rows, int(week))
    vampire_roster = [row for row in projected_rows if row.get("team") == realm_name]
    projected_starters = best_ball_lineup(vampire_roster, _projected_first)
    candidates = [row for row in projected_starters if isinstance(row.get("projection"), (int, float))]
    target = max(candidates, key=lambda row: float(row["projection"]), default=None)
    target_key = (
        str(target.get("player_id") or "").strip() or player_match_key(target.get("player", ""))
        if target else ""
    )
    marked = []
    for original in projected_rows:
        row = dict(original)
        row_key = str(row.get("player_id") or "").strip() or player_match_key(row.get("player", ""))
        row["siren_target"] = bool(target_key and row.get("team") == realm_name and row_key == target_key)
        marked.append(row)
    return marked, target


def complete_defense_recommendations(pool: list[dict], taken_teams: set[str]) -> list[dict]:
    """Keep every untaken NFL defense selectable if a rankings pull omits one."""
    listed_teams = {
        nfl_team_match_key(row.get("nfl_team", ""))
        for row in pool if row.get("position") == "DST"
    }
    completed = list(pool)
    for team_id, (short_name, nfl_team) in DEFENSE_TEAMS.items():
        code = nfl_team_match_key(nfl_team)
        if code in taken_teams or code in listed_teams:
            continue
        completed.append({
            "player_id": team_id,
            "player": "Arizona Cardinals" if code == "ARI" else short_name,
            "position": "DST",
            "nfl_team": nfl_team,
            "rank": 1000 + int(team_id),
            "projection": None,
            "score": None,
        })
        listed_teams.add(code)
    return completed


# Stable per-universe seed for all hidden season power schedules.
world_seed = hashlib.sha256(f"vampire-hunt-season-2026:{active_vampire_name}".encode()).hexdigest()


def life_diamonds(starting_lives: int, remaining_lives: int) -> str:
    """Keep every starting life visible, hollowing diamonds lost in this realm."""
    starting = max(0, int(starting_lives))
    remaining = max(0, min(starting, int(remaining_lives)))
    return "◆" * remaining + "◇" * (starting - remaining)


def mccade_week_one_preview() -> dict | None:
    """Treat current Week 1 Fantrax FPts as McCade's provisional final result."""
    if active_vampire_name != "McCade":
        return None
    rows, _ = fantrax_roster_for_week(1)
    rows = enrich_roster_rows(rows)
    rows, score_source = add_fantrax_player_scores(rows, 1)
    if score_source != "live":
        return None
    rosters = {
        name: [row for row in rows if row.get("team") == name]
        for name in [active_vampire_name] + [creature["name"] for creature in CREATURES]
    }
    lineups = {name: best_ball_lineup(roster) for name, roster in rosters.items()}
    if len(rosters[active_vampire_name]) != 20 or len(lineups[active_vampire_name]) != 9:
        return None
    base = {
        name: sum(float(row["score"]) for row in lineup if isinstance(row.get("score"), (int, float)))
        for name, lineup in lineups.items() if lineup
    }
    bonus = {name: 0.0 for name in rosters}
    knight_lives = next(
        (row.get("lives_remaining") for row in rosters["The Knight"] if row.get("lives_remaining") is not None),
        4,
    )
    bonus["The Knight"] = float((4 - max(1, min(4, int(knight_lives)))) * 5)
    bonus["The Gambler"] = float(seeded_pick(1, "gambler-flip", [12, -8], world_seed))
    vampire_lineup = lineups[active_vampire_name]
    wizard_target = seeded_pick(1, "wizard-hex", vampire_lineup, world_seed)
    _, wizard_penalty = wizard_hex_adjustment(
        rosters[active_vampire_name],
        vampire_lineup,
        wizard_target,
    )
    bonus["The Wizard"] = wizard_penalty
    preliminary = {name: score + bonus[name] for name, score in base.items()}
    if "The Juggernaut" in base:
        below = sum(
            1 for name, total in preliminary.items()
            if name != "The Juggernaut" and total < base["The Juggernaut"]
        )
        bonus["The Juggernaut"] = float(below * 2)
    scores = {name: score + bonus[name] for name, score in base.items()}
    vampire_score = scores.get(active_vampire_name)
    if vampire_score is None:
        return None
    outcomes = {}
    remaining = {}
    for creature in CREATURES:
        name = creature["name"]
        creature_score = scores.get(name)
        if creature_score is None:
            outcomes[name] = "pending"
        elif vampire_score > creature_score:
            outcomes[name] = "hit" if name == "The Hydra" else "lost"
        else:
            outcomes[name] = "survived"
        remaining[name] = creature["lives"] - (1 if outcomes[name] == "lost" else 0)
    return {"scores": scores, "outcomes": outcomes, "remaining": remaining}


# Week 1 is live again. Results and life changes stay pending until the normal
# weekly reveal; keep the preview helper available for a future finalization.
week_one_preview = None


def calculate_realm_battle(
    week: int,
    realm_name: str,
    vampire_roster: list[dict],
    creature_roster: list[dict],
    lives_before: dict[str, int],
    hydra_hit_before: bool,
    hunter_bonus_before: float,
) -> dict | None:
    """Score one universe from its own followers and resolve all eleven battles."""
    if len(vampire_roster) != 20 and not is_playoff_week(week):
        return None
    rosters = {realm_name: vampire_roster}
    rosters.update({creature["name"]: [row for row in creature_roster if row.get("team") == creature["name"]] for creature in CREATURES})
    lineups = {name: best_ball_lineup(roster) for name, roster in rosters.items()}
    if not lineup_is_playable(lineups[realm_name], week) or not any(isinstance(row.get("score"), (int, float)) for row in vampire_roster):
        return None
    base = {
        name: sum(float(row["score"]) for row in lineup if isinstance(row.get("score"), (int, float)))
        for name, lineup in lineups.items() if len(lineup) == 9 or name == realm_name
    }
    seed = hashlib.sha256(f"vampire-hunt-season-2026:{realm_name}".encode()).hexdigest()
    bonus = {name: 0.0 for name in rosters}
    bonus["The Knight"] = float((4 - max(1, lives_before["The Knight"])) * 5)
    bonus["The Gambler"] = float(seeded_pick(week, "gambler-flip", [12, -8], seed))
    bonus["The Hunter"] = hunter_bonus_before
    oracle_weeks = sorted(range(5, 16), key=lambda number: hashlib.sha256(f"oracle:{seed}:{number}".encode()).digest())[:3]
    if week in oracle_weeks:
        bonus["The Oracle"] = 20.0

    vampire_lineup = lineups[realm_name]
    hex_target = seeded_pick(week, "wizard-hex", vampire_lineup, seed)
    _, wizard_penalty = wizard_hex_adjustment(vampire_roster, vampire_lineup, hex_target)
    bonus["The Wizard"] = wizard_penalty

    preliminary = {name: score + bonus[name] for name, score in base.items()}
    living_teams = {realm_name} | {
        creature["name"]
        for creature in CREATURES
        if lives_before.get(creature["name"], creature["lives"]) > 0
    }
    if "The Juggernaut" in base and lives_before.get("The Juggernaut", 0) > 0:
        bonus["The Juggernaut"] = float(2 * sum(
            total < base["The Juggernaut"]
            for name, total in preliminary.items()
            if name != "The Juggernaut" and name in living_teams
        ))
    scores = {name: score + bonus[name] for name, score in base.items()}
    vampire_score = scores[realm_name]
    lives_after = dict(lives_before)
    outcomes = {}
    hydra_hit_after = False
    hunter_bonus_after = hunter_bonus_before
    for creature in CREATURES:
        name = creature["name"]
        creature_score = scores.get(name)
        if creature_score is None:
            outcomes[name] = "pending"
            continue
        if vampire_score > creature_score:
            if name == "The Hydra" and not hydra_hit_before:
                outcomes[name] = "hit"
                hydra_hit_after = True
            else:
                outcomes[name] = "lost"
                lives_after[name] = max(0, lives_after[name] - 1)
        else:
            outcomes[name] = "survived"
            if name == "The Hunter" and creature_score > vampire_score:
                hunter_bonus_after += 2.0
    return {
        "scores": scores,
        "outcomes": outcomes,
        "remaining": lives_after,
        "hydra_hit": hydra_hit_after,
        "hunter_bonus": hunter_bonus_after,
    }


def siren_target_for(vampire_roster: list[dict]) -> dict | None:
    """Fatal Chorus charms the highest-projected member of the projected starting nine."""
    projected_lineup = best_ball_lineup(vampire_roster, _projected_first)
    projected = [row for row in projected_lineup if isinstance(row.get("projection"), (int, float))]
    return max(projected, key=lambda row: float(row["projection"]), default=None)


def charmed_vampire_lineup(vampire_roster: list[dict], siren_target: dict | None) -> list[dict]:
    """The Vampire's real best-ball nine with the charmed follower removed.

    If the charmed follower was not an actual starter, the lineup is unchanged.
    """
    if siren_target is None:
        return best_ball_lineup(vampire_roster)
    charmed = follower_identity(siren_target)
    return best_ball_lineup([row for row in vampire_roster if follower_identity(row) != charmed])


def siren_chorus_bonus(vampire_roster: list[dict], siren_target: dict | None) -> tuple[float, float]:
    """Fatal Chorus pays the Siren twice and never lowers the Vampire's own score.

    Returns (charmed points, replacement cost): the charmed follower's actual
    FPts, plus how much the Vampire's best ball would drop if rebuilt without
    them (flex-aware, like the Wizard's hex; zero when they were on the bench).
    """
    if siren_target is None:
        return 0.0, 0.0
    lineup_total = lambda lineup: sum(float(row.get("score") or 0.0) for row in lineup)
    charmed_points = float(siren_target.get("score") or 0.0)
    replacement_cost = max(
        0.0,
        lineup_total(best_ball_lineup(vampire_roster))
        - lineup_total(charmed_vampire_lineup(vampire_roster, siren_target)),
    )
    return charmed_points, replacement_cost


def stolen_starter_count(lineup: list[dict], stolen_keys: dict[str, int] | set[str]) -> int:
    return sum(1 for row in lineup if row.get("stolen") or player_match_key(row.get("player", "")) in stolen_keys)


def calculate_tier_two_battle(
    week: int,
    vampire_roster: list[dict],
    tier_two_rosters: dict[str, list[dict]],
    lives_before: dict[str, int],
    cerberus_streak_before: int = 0,
    stolen_keys: dict[str, int] | set[str] = frozenset(),
) -> dict | None:
    """Resolve the second wave once its master rosters and projections are attached."""
    if not 1 <= int(week) <= SEASON_WEEKS:
        return None
    lineups = {"The Vampire": best_ball_lineup(vampire_roster)}
    lineups.update({name: best_ball_lineup(rows) for name, rows in tier_two_rosters.items()})
    # The Vampire needs a full nine. A creature whose only follower at a
    # position was stolen as tribute plays that slot empty (it scores 0), so
    # the battle still resolves instead of stalling the whole realm.
    if not lineup_is_playable(lineups["The Vampire"], week) or any(not lineups.get(team["name"]) for team in TIER_TWO_CREATURES):
        return None

    base_scores = {
        name: sum(float(row["score"]) for row in lineup if isinstance(row.get("score"), (int, float)))
        for name, lineup in lineups.items()
    }
    scores = dict(base_scores)
    bonuses = {team["name"]: 0.0 for team in TIER_TWO_CREATURES}
    notes = {team["name"]: "No weekly score bonus" for team in TIER_TWO_CREATURES}

    # Fatal Chorus: the Siren gains the charmed follower's points plus the
    # replacement cost; the Vampire keeps its full best-ball score.
    siren_target = siren_target_for(vampire_roster)
    vampire_lineup = lineups["The Vampire"]
    if siren_target is not None:
        charmed_points, replacement_cost = siren_chorus_bonus(vampire_roster, siren_target)
        scores["The Siren"] += charmed_points + replacement_cost
        bonuses["The Siren"] = charmed_points + replacement_cost
        notes["The Siren"] = (
            f"Fatal Chorus · {siren_target.get('player', 'charmed starter')} "
            f"{charmed_points:.2f} + {replacement_cost:.2f} replacement"
        )

    cerberus_bonus = float(max(0, min(2, int(cerberus_streak_before))) * 3)
    scores["The Cerberus"] += cerberus_bonus
    bonuses["The Cerberus"] = cerberus_bonus
    notes["The Cerberus"] = f"The Three Gates · {cerberus_streak_before} head{'s' if cerberus_streak_before != 1 else ''} severed"

    stolen_starters = stolen_starter_count(vampire_lineup, stolen_keys)
    werewolf_bonus = float(3 * stolen_starters)
    scores["The Werewolf"] += werewolf_bonus
    bonuses["The Werewolf"] = werewolf_bonus
    notes["The Werewolf"] = f"The Turning · {stolen_starters} stolen starter{'s' if stolen_starters != 1 else ''}"

    lives_after = dict(lives_before)
    outcomes = {}
    cerberus_streak_after = int(cerberus_streak_before)
    vampire_score = scores["The Vampire"]
    for creature in TIER_TWO_CREATURES:
        name = creature["name"]
        creature_score = scores[name]
        if vampire_score > creature_score:
            if name == "The Cerberus":
                cerberus_streak_after += 1
                if cerberus_streak_after >= 3:
                    outcomes[name] = "lost"
                    lives_after[name] = max(0, lives_after[name] - 1)
                    cerberus_streak_after = 0
                else:
                    outcomes[name] = "hit"
            else:
                outcomes[name] = "lost"
                lives_after[name] = max(0, lives_after[name] - 1)
        else:
            outcomes[name] = "survived"
            if name == "The Cerberus":
                cerberus_streak_after = 0

    return {
        "scores": scores,
        "bonuses": bonuses,
        "bonus_notes": notes,
        "outcomes": outcomes,
        "remaining": lives_after,
        "cerberus_streak": cerberus_streak_after,
        "siren_target": siren_target.get("player") if siren_target else None,
    }


def dracula_bonus_for(lives_before: int) -> float:
    """The Final Form: +0 on three lives, +10 on two, +25 on his last."""
    return {3: 0.0, 2: 10.0, 1: 25.0}.get(max(1, min(3, int(lives_before))), 0.0)


def calculate_tier_three_battle(
    week: int,
    vampire_roster: list[dict],
    dracula_roster: list[dict],
    lives_before: int,
) -> dict | None:
    """Resolve Dracula's final-tier battle once his 50-player roster is attached."""
    if not 1 <= int(week) <= SEASON_WEEKS:
        return None
    vampire_lineup = best_ball_lineup(vampire_roster)
    dracula_lineup = best_ball_lineup(dracula_roster)
    if not lineup_is_playable(vampire_lineup, week) or len(dracula_lineup) != 9:
        return None
    vampire_score = sum(float(row.get("score") or 0.0) for row in vampire_lineup)
    dracula_base = sum(float(row.get("score") or 0.0) for row in dracula_lineup)
    lives_before = max(1, min(3, int(lives_before)))
    dracula_bonus = dracula_bonus_for(lives_before)
    dracula_score = dracula_base + dracula_bonus
    vampire_won = vampire_score > dracula_score
    return {
        "scores": {"The Vampire": vampire_score, "Dracula": dracula_score},
        "bonus": dracula_bonus,
        "outcome": "lost" if vampire_won else "survived",
        "remaining": max(0, lives_before - 1) if vampire_won else lives_before,
    }


def hydra_life_due_after(prior_wins: list[bool]) -> bool:
    """A first consecutive win is a hit; the second removes one Hydra life."""
    hit_pending = False
    lives_left = 2
    for win in prior_wins:
        if not win:
            hit_pending = False
        elif hit_pending:
            lives_left -= 1
            hit_pending = False
        else:
            hit_pending = True
    return hit_pending and lives_left > 0


def hydra_life_due_this_week(week: int, realm_name: str) -> bool:
    """Verify the selected realm's earlier Fantrax results before unlocking Hydra tribute."""
    if week <= 1:
        return False
    prior_wins = []
    for prior_week in range(1, week):
        rows, _ = fantrax_roster_for_week(prior_week)
        rows = enrich_roster_rows(rows)
        rows, score_source = add_fantrax_player_scores(rows, prior_week)
        if score_source != "live":
            return False
        rows = mark_stolen_creature_followers(rows, prior_week, realm_name)
        vampire_roster = [row for row in rows if row.get("team") == realm_name]
        hydra_roster = [row for row in rows if row.get("team") == "The Hydra"]
        vampire_lineup = best_ball_lineup(vampire_roster)
        hydra_lineup = best_ball_lineup(hydra_roster)
        if (len(vampire_roster) != 20 and not is_playoff_week(prior_week)) or not lineup_is_playable(vampire_lineup, prior_week) or len(hydra_lineup) != 9:
            return False
        vampire_score = sum(float(row["score"]) for row in vampire_lineup if isinstance(row.get("score"), (int, float)))
        hydra_score = sum(float(row["score"]) for row in hydra_lineup if isinstance(row.get("score"), (int, float)))
        prior_wins.append(vampire_score > hydra_score)
    return hydra_life_due_after(prior_wins)


def realm_state_entering_week(week: int, realm_name: str) -> dict:
    """Memoized per rerun; several tabs and every tier check ask for the same state."""
    cached, _ = _realm_state_progress(int(week), realm_name)
    return {**cached, "remaining": dict(cached["remaining"])}


def _realm_state_progress(week: int, realm_name: str) -> tuple[dict, bool]:
    """Carry realm-specific lives and permanent powers through finalized weeks.

    Built week over week: the state entering week N is the state entering
    week N-1 plus that week's battle, so each finished week is scored once
    per rerun instead of once for every later week that asks. The flag is
    True once a week couldn't be verified; later weeks then stop advancing.
    """
    def build() -> tuple[dict, bool]:
        if week <= 1:
            initial = {
                "remaining": {creature["name"]: creature["lives"] for creature in CREATURES},
                "hydra_hit": False,
                "hunter_bonus": 0.0,
                "stage_one_cleared_week": None,
            }
            return initial, False
        state, halted = _realm_state_progress(week - 1, realm_name)
        if halted:
            return state, True
        advanced = _advance_realm_state(state, week - 1, realm_name)
        return (state, True) if advanced is None else (advanced, False)

    return rerun_memo(("realm_state", int(week), realm_name), build)


def _advance_realm_state(state: dict, prior_week: int, realm_name: str) -> dict | None:
    """Apply one finished week's battle, or None if that week can't be verified."""
    try:
        if not games_are_final(nfl_week_games(nfl_season, prior_week)):
            return None
        world_roster = vampire_world_rosters(prior_week).get(realm_name, [])
        world_roster, world_score_source = add_fantrax_player_scores(world_roster, prior_week)
        creature_roster, _ = fantrax_roster_for_week(prior_week)
        creature_roster = enrich_roster_rows(creature_roster)
        creature_roster, creature_score_source = add_fantrax_player_scores(creature_roster, prior_week)
        creature_roster = mark_stolen_creature_followers(creature_roster, prior_week, realm_name)
        if world_score_source != "live" or creature_score_source != "live":
            return None
        battle = calculate_realm_battle(
            prior_week,
            realm_name,
            world_roster,
            creature_roster,
            state["remaining"],
            state["hydra_hit"],
            state["hunter_bonus"],
        )
        if battle is None:
            return None
        advanced = {
            **state,
            "remaining": battle["remaining"],
            "hydra_hit": battle["hydra_hit"],
            "hunter_bonus": battle["hunter_bonus"],
        }
        if advanced["stage_one_cleared_week"] is None and not any(advanced["remaining"].values()):
            advanced["stage_one_cleared_week"] = prior_week
        return advanced
    except Exception:
        return None


def finalized_realm_battle(week: int, realm_name: str) -> dict | None:
    """Rebuild one completed week's official best-ball battle for a realm."""
    if int(week) < 1:
        return None
    try:
        if not games_are_final(nfl_week_games(nfl_season, int(week))):
            return None
        state_before = realm_state_entering_week(int(week), realm_name)
        world_roster = vampire_world_rosters(int(week)).get(realm_name, [])
        world_roster, world_score_source = add_fantrax_player_scores(world_roster, int(week))
        creature_roster, _ = fantrax_roster_for_week(int(week))
        creature_roster = enrich_roster_rows(creature_roster)
        creature_roster, creature_score_source = add_fantrax_player_scores(creature_roster, int(week))
        creature_roster = mark_stolen_creature_followers(creature_roster, int(week), realm_name)
        if world_score_source != "live" or creature_score_source != "live":
            return None
        return calculate_realm_battle(
            int(week),
            realm_name,
            world_roster,
            creature_roster,
            state_before["remaining"],
            state_before["hydra_hit"],
            state_before["hunter_bonus"],
        )
    except Exception:
        return None


def matchup_is_settled(
    vampire_roster: list[dict],
    opponent_roster: list[dict],
    games: list[dict] | None,
    opponent_name: str = "",
    all_rosters: dict[str, list[dict]] | None = None,
) -> bool:
    """Settle a matchup as soon as neither side can add another point."""
    if not games or not vampire_roster or not opponent_roster:
        return False
    if followers_left(vampire_roster, games) or followers_left(opponent_roster, games):
        return False
    # Juggernaut is scored after every other first-wave bonus, so his result
    # cannot lock until all twelve original teams are also out of players.
    if opponent_name == "The Juggernaut":
        if not all_rosters:
            return False
        return all(
            roster and followers_left(roster, games) == 0
            for name in {team["name"] for team in ALL_TEAMS}
            for roster in [all_rosters.get(name, [])]
        )
    return True


def live_realm_battle_snapshot(week: int, realm_name: str) -> dict | None:
    """Build one live battle plus the opponents whose results can no longer change."""
    state = realm_state_entering_week(int(week), realm_name)
    try:
        games = nfl_week_games(nfl_season, int(week))
        world_roster = vampire_world_rosters(int(week)).get(realm_name, [])
        world_roster, world_score_source = add_fantrax_player_scores(world_roster, int(week))
        creature_roster, _ = fantrax_roster_for_week(int(week))
        creature_roster = enrich_roster_rows(creature_roster)
        creature_roster, creature_score_source = add_fantrax_player_scores(creature_roster, int(week))
        creature_roster = mark_stolen_creature_followers(creature_roster, int(week), realm_name)
        if world_score_source != "live" or creature_score_source != "live":
            return None
        rosters = {realm_name: world_roster}
        rosters.update({
            creature["name"]: [row for row in creature_roster if row.get("team") == creature["name"]]
            for creature in CREATURES
        })
        battle = calculate_realm_battle(
            int(week), realm_name, world_roster, creature_roster,
            state["remaining"], state["hydra_hit"], state["hunter_bonus"],
        )
        if battle is None:
            return None
        settled = {
            creature["name"]: matchup_is_settled(
                world_roster, rosters[creature["name"]], games, creature["name"], rosters,
            )
            for creature in CREATURES
        }
        return {"state": state, "battle": battle, "settled": settled}
    except Exception:
        return None


def realm_state_with_settled_active_matchups(week: int, realm_name: str) -> dict:
    """Include mathematically finished matchups in live life-count displays."""
    snapshot = live_realm_battle_snapshot(int(week), realm_name)
    if snapshot is None:
        return realm_state_entering_week(int(week), realm_name)
    state = snapshot["state"]
    battle = snapshot["battle"]
    live_state = dict(state)
    live_state["remaining"] = dict(state["remaining"])
    for creature_name, is_settled in snapshot["settled"].items():
        if is_settled:
            live_state["remaining"][creature_name] = battle["remaining"][creature_name]
    return live_state


_tier_two_state_memo: dict[tuple[int, str], dict] = {}


def tier_two_state_entering_week(week: int, realm_name: str) -> dict:
    """Carry Second Wave lives and the Cerberus streak through finalized weeks."""
    key = (int(week), realm_name)
    if key in _tier_two_state_memo:
        return _tier_two_state_memo[key]
    state = {
        "remaining": {creature["name"]: creature["lives"] for creature in TIER_TWO_CREATURES},
        "cerberus_streak": 0,
        "cleared_week": None,
    }
    tier_two_start = tier_two_start_week(realm_name)
    for prior_week in range(tier_two_start, SEASON_WEEKS + 1) if tier_two_start else []:
        if state["cleared_week"] is not None:
            break
        if prior_week >= int(week):
            break
        try:
            battle = _tier_two_week_battle(prior_week, realm_name, state)
        except Exception:
            break
        if battle is None:
            state["cerberus_streak"] = 0
            continue
        state = {
            "remaining": battle["remaining"],
            "cerberus_streak": battle["cerberus_streak"],
            "cleared_week": prior_week if not any(battle["remaining"].values()) else None,
        }
    _tier_two_state_memo[key] = state
    return state


class WeekNotFinal(RuntimeError):
    pass


def _tier_two_week_battle(week: int, realm_name: str, state_before: dict) -> dict | None:
    """Score one finished Second Wave week from the lives and streak entering it.

    Raises WeekNotFinal (or a data error) when the week can't be scored yet.
    """
    if not games_are_final(nfl_week_games(nfl_season, int(week))):
        raise WeekNotFinal(int(week))
    world_roster = vampire_world_rosters(int(week)).get(realm_name, [])
    world_roster, _ = add_fantrax_player_scores(world_roster, int(week))
    world_roster = add_weekly_projections(world_roster, int(week))
    creature_roster, _ = fantrax_roster_for_week(int(week))
    creature_roster = enrich_roster_rows(creature_roster)
    creature_roster, _ = add_fantrax_player_scores(creature_roster, int(week))
    creature_roster = mark_stolen_creature_followers(creature_roster, int(week), realm_name)
    return calculate_tier_two_battle(
        int(week),
        world_roster,
        {
            creature["name"]: [row for row in creature_roster if row.get("team") == creature["name"]]
            for creature in TIER_TWO_CREATURES
        },
        state_before["remaining"],
        state_before["cerberus_streak"],
        stolen_followers_before(int(week), realm_name),
    )


def finalized_tier_two_battle(week: int, realm_name: str) -> dict | None:
    """Rebuild one completed Second Wave week for a realm (None if not scorable)."""
    def build() -> dict | None:
        if int(week) not in tier_two_weeks_for(realm_name):
            return None
        state_before = tier_two_state_entering_week(int(week), realm_name)
        if state_before["cleared_week"] is not None:
            return None
        try:
            return _tier_two_week_battle(int(week), realm_name, state_before)
        except Exception:
            return None

    return rerun_memo(("tier_two_battle", int(week), realm_name), build)


def _tier_three_week_battle(week: int, realm_name: str, lives_before: int) -> dict | None:
    """Score one finished Dracula week from his lives entering it.

    Raises WeekNotFinal (or a data error) when the week can't be scored yet.
    """
    if not games_are_final(nfl_week_games(nfl_season, int(week))):
        raise WeekNotFinal(int(week))
    world_roster = vampire_world_rosters(int(week)).get(realm_name, [])
    world_roster, _ = add_fantrax_player_scores(world_roster, int(week))
    creature_roster, _ = fantrax_roster_for_week(int(week))
    creature_roster = enrich_roster_rows(creature_roster)
    creature_roster, _ = add_fantrax_player_scores(creature_roster, int(week))
    creature_roster = mark_stolen_creature_followers(creature_roster, int(week), realm_name)
    dracula_roster = [row for row in creature_roster if row.get("team") == "Dracula"]
    return calculate_tier_three_battle(int(week), world_roster, dracula_roster, lives_before)


def tier_three_state_entering_week(week: int, realm_name: str) -> dict:
    """Dracula's lives entering a week, carried through finished Tier III weeks.

    Same rules as the Cross-Realm Summary: a week only counts once every NFL
    game is final, and the count stops at the first week that can't be scored.
    """
    def build() -> dict:
        state = {"remaining": {"Dracula": TIER_THREE_CREATURES[0]["lives"]}, "cleared_week": None}
        for prior_week in tier_three_weeks_for(realm_name):
            if prior_week >= int(week) or state["cleared_week"] is not None:
                break
            try:
                battle = _tier_three_week_battle(prior_week, realm_name, state["remaining"]["Dracula"])
            except Exception:
                break
            if battle is None:
                continue
            state = {
                "remaining": {"Dracula": battle["remaining"]},
                "cleared_week": prior_week if battle["remaining"] <= 0 else None,
            }
        return state

    return rerun_memo(("tier_three_state", int(week), realm_name), build)


def finalized_tier_three_battle(week: int, realm_name: str) -> dict | None:
    """One completed Dracula week, shaped like the other tiers' battles
    (outcomes and remaining keyed by creature name)."""
    def build() -> dict | None:
        if int(week) not in tier_three_weeks_for(realm_name):
            return None
        state_before = tier_three_state_entering_week(int(week), realm_name)
        if state_before["cleared_week"] is not None:
            return None
        try:
            battle = _tier_three_week_battle(int(week), realm_name, state_before["remaining"]["Dracula"])
        except Exception:
            return None
        if battle is None:
            return None
        return {**battle, "outcomes": {"Dracula": battle["outcome"]}, "remaining": {"Dracula": battle["remaining"]}}

    return rerun_memo(("tier_three_battle", int(week), realm_name), build)


def creature_lives_entering_week(name: str, week: int, realm_name: str) -> int:
    """Lives any creature has entering a week, whichever tier it belongs to."""
    if name in {creature["name"] for creature in TIER_THREE_CREATURES}:
        state = tier_three_state_entering_week(int(week), realm_name)
    elif name in {creature["name"] for creature in TIER_TWO_CREATURES}:
        state = tier_two_state_entering_week(int(week), realm_name)
    else:
        state = realm_state_entering_week(int(week), realm_name)
    default = next(
        (team["lives"] for team in (*CREATURES, *TIER_TWO_CREATURES, *TIER_THREE_CREATURES) if team["name"] == name),
        0,
    )
    return int(state["remaining"].get(name, default))


def stage_one_cleared_week(realm_name: str | None = None) -> int | None:
    """The finalized week in which this realm's last Stage 1 creature fell."""
    owner = realm_name or active_vampire_name
    cleared = realm_state_entering_week(active_week, owner)["stage_one_cleared_week"]
    if cleared is None and PREVIEW_STAGE_TWO:
        cleared = active_week - 1
    return cleared


def tier_two_start_week(realm_name: str | None = None) -> int | None:
    """Stage 2 opens the week after a realm clears Stage 1.

    TRUE/FALSE in the realm's Tier2 cell never moves that week, so a
    Stage 1 week can't be scored or claimed as Stage 2. Only a number pins a
    start week, and only when Stage 1 can't be verified (it never opens
    Stage 2 before the week after the clearing week).
    """
    return rerun_memo(("tier_two_start", realm_name or active_vampire_name), lambda: _tier_two_start_week(realm_name))


def _tier_two_start_week(realm_name: str | None) -> int | None:
    sheet_value = tier_sheet_value(2, realm_name)
    cleared = stage_one_cleared_week(realm_name)
    start = cleared + 1 if cleared is not None else None
    if sheet_value.isdigit():
        start = max(int(sheet_value), start or 0)
    return start if start is not None and 1 <= start <= SEASON_WEEKS else None


def tier_three_start_week(realm_name: str | None = None) -> int | None:
    """Dracula opens only when the realm's Tier3 cell is switched on.

    TRUE starts him the week after that realm's Second Wave falls; a number
    pins the start week. Either way he never starts before Stage 2 does.
    """
    return rerun_memo(("tier_three_start", realm_name or active_vampire_name), lambda: _tier_three_start_week(realm_name))


def _tier_three_start_week(realm_name: str | None) -> int | None:
    sheet_value = tier_sheet_value(3, realm_name)
    tier_two_start = tier_two_start_week(realm_name)
    if PREVIEW_STAGE_THREE_WEEK and tier_two_start:
        sheet_value = str(PREVIEW_STAGE_THREE_WEEK)
    if sheet_value.isdigit():
        start = max(int(sheet_value), (tier_two_start or 0) + 1)
    elif sheet_value == "true":
        owner = realm_name or active_vampire_name
        cleared = tier_two_state_entering_week(active_week, owner)["cleared_week"]
        start = cleared + 1 if cleared is not None else None
    else:
        start = None
    return start if start is not None and 1 <= start <= SEASON_WEEKS else None


def tier_three_weeks_for(realm_name: str | None = None) -> list[int]:
    start = tier_three_start_week(realm_name)
    return list(range(start, SEASON_WEEKS + 1)) if start else []


def tier_two_weeks_for(realm_name: str | None = None) -> list[int]:
    """Stage 2 runs from its start until Dracula's first week."""
    start = tier_two_start_week(realm_name)
    end = tier_three_start_week(realm_name) or SEASON_WEEKS + 1
    return list(range(start, end)) if start else []


tier_two_unlocked = tier_is_unlocked(2)
tier_three_unlocked = tier_is_unlocked(3)
active_tier_three_weeks = tier_three_weeks_for()
active_tier_three_start = tier_three_start_week() or TIER_THREE_START_WEEK
active_tier_two_weeks = tier_two_weeks_for()
active_tier_two_start = tier_two_start_week() or TIER_TWO_START_WEEK


@st.dialog("🩸 The First Wave Has Fallen", width="medium")
def stage_two_welcome() -> None:
    answer_key = f"stage_two_answer:{active_vampire_name}:{active_week}"
    answer = st.session_state.get(answer_key)
    st.image(LEAGUE_LOGO, width=120)
    if answer is None:
        st.markdown(
            f"**Congratulations on surviving the battle, {active_vampire_label}.**\n\n"
            "All eleven bloodlines lie extinguished at your feet... but the night is not over. "
            "Their dying screams carried farther than you meant them to, and **more creatures are coming**: "
            "Melusine the Siren, Cindermaw the Cerberus, and Lucian the Werewolf.\n\n"
            "*Would you like to continue the hunt?*"
        )
        yes_column, no_column = st.columns(2)
        accepted = None
        if yes_column.button("Yes — continue the hunt", type="primary", width="stretch"):
            accepted = True
        if no_column.button("No — let me rest", width="stretch"):
            accepted = False
        if accepted is not None:
            st.session_state[answer_key] = "yes" if accepted else "no"
            # Local previews never post to the league channel.
            if not IS_LOCAL_PREVIEW:
                try:
                    send_stage_two_answer_to_discord(active_vampire_name, active_week, accepted)
                except Exception:
                    pass
            st.rerun(scope="fragment")
        return
    if answer == "yes":
        st.markdown(
            "🦇 **Spoken like a true apex predator.**\n\n"
            "Melusine is already humming your best starter's name, Cindermaw is drooling from three mouths, "
            "and Lucian can smell the stolen blood on your roster. Your stolen followers march with you.\n\n"
            f"Sharpen your fangs — **Stage II begins in Week {active_week}.**"
        )
    else:
        st.markdown(
            "🐺 **Too bad — you're doing it anyway.**\n\n"
            "There is no retirement plan for the undead. The contract was signed in blood, "
            "the Cerberus has already memorized your scent (all three heads of it), "
            "and your stolen followers refuse to go home.\n\n"
            f"Your Stage II lineup is due before Week {active_week} kickoff."
        )
    if st.button("Enter Stage II", type="primary", width="stretch"):
        st.rerun()


# Monday night or Tuesday morning: once the final Stage 1 week is official,
# the first Stage 2 week becomes active and each owner is welcomed once.
# TRUE in the realm's Tier2 cell records that the owner already answered.
stage_two_welcome_key = f"stage_two_welcomed:{active_vampire_name}:{active_week}"
if (
    tier_two_unlocked
    and tier_sheet_value(2) != "true"
    and active_tier_two_start == active_week
    and stage_one_cleared_week() is not None
    and not st.session_state.get(stage_two_welcome_key)
):
    st.session_state[stage_two_welcome_key] = True
    stage_two_welcome()


@st.cache_resource(show_spinner=False)
def _stage_three_answers() -> dict:
    """Answers to Dracula's summons, shared by every browser session, so an owner
    who answered on their phone isn't asked again on their laptop. (The Tier3
    sheet cell is the unlock switch, so it can't also record the answer.)"""
    return {}


@st.dialog("🦇 The Second Wave Has Fallen", width="medium")
def stage_three_welcome() -> None:
    answer_key = (active_vampire_name, active_week)
    answer = _stage_three_answers().get(answer_key)
    st.image(DRACULA_LOGO, width=120)
    if answer is None:
        st.markdown(
            f"**Congratulations on conquering the Second Wave, {active_vampire_label}.**\n\n"
            "Melusine's song has gone silent. Cindermaw's three heads lie still. Lucian will never hunt again. "
            "Fourteen bloodlines have fallen to you... and someone has been watching every one of them.\n\n"
            "From the high tower, **Dracula, Lord of the Hunt**, finally descends, fifty followers bound to his will. "
            "Wound him once and he grows stronger. Wound him twice and he takes his final form.\n\n"
            "*Will you climb to the summit and face him?*"
        )
        yes_column, no_column = st.columns(2)
        accepted = None
        if yes_column.button("Yes — face Dracula", type="primary", width="stretch"):
            accepted = True
        if no_column.button("No — I've done enough", width="stretch"):
            accepted = False
        if accepted is not None:
            _stage_three_answers()[answer_key] = "yes" if accepted else "no"
            # Local previews never post to the league channel.
            if not IS_LOCAL_PREVIEW:
                try:
                    send_stage_three_answer_to_discord(active_vampire_name, active_week, accepted)
                except Exception:
                    pass
            st.rerun(scope="fragment")
        return
    if answer == "yes":
        st.markdown(
            "🦇 **Then climb.**\n\n"
            "The throne room doors open on their own. Fifty followers turn to face you, and at the end of the hall "
            "Dracula smiles like he has been expecting you all along.\n\n"
            "**Your followers:** anyone who is not sworn to Dracula. Every follower you stole carries over with you.\n\n"
            f"Three lives stand between you and the throne — **Tier III begins in Week {active_week}.**"
        )
    else:
        st.markdown(
            "🩸 **Dracula was not asking.**\n\n"
            "The doors have already sealed behind you. The bats are in the rafters, the candles relit themselves, "
            "and somewhere above you a very old voice is laughing.\n\n"
            "**Your followers:** anyone who is not sworn to Dracula. Every follower you stole carries over with you.\n\n"
            f"Your Tier III lineup is due before Week {active_week} kickoff."
        )
    if st.button("Enter Tier III", type="primary", width="stretch"):
        st.rerun()


# Once the final Second Wave week is official, Dracula's first week becomes
# active and the owner is welcomed once (per browser session until answered).
stage_three_welcome_key = f"stage_three_welcomed:{active_vampire_name}:{active_week}"
if (
    tier_three_unlocked
    and active_tier_three_start == active_week
    and (active_vampire_name, active_week) not in _stage_three_answers()
    and not st.session_state.get(stage_three_welcome_key)
):
    st.session_state[stage_three_welcome_key] = True
    stage_three_welcome()


st.markdown(
    """
    <style>
    @import url('https://fonts.googleapis.com/css2?family=Cormorant+Garamond:wght@500;600;700&family=Inter:wght@400;500;600&display=swap');

    :root {
        --wine: #9f2639;
        --gold: #c8a66a;
        --ink: #e8e0d7;
        --muted: #9d9591;
    }

    .stApp {
        background:
          radial-gradient(circle at 76% 4%, rgba(128, 28, 47, .20), transparent 29rem),
          radial-gradient(circle at 5% 78%, rgba(117, 83, 48, .11), transparent 28rem),
          #0b0a0c;
        color: var(--ink);
    }

    .block-container {
        max-width: 1700px;
        padding-top: 3rem;
        padding-bottom: 4rem;
    }

    [data-testid="stHeader"] { background: transparent; }

    .masthead {
        display: flex;
        align-items: center;
        gap: 1.4rem;
    }

    .league-crest {
        width: 86px;
        height: 86px;
        object-fit: cover;
        border-radius: 50%;
        border: 1px solid #6e4f45;
        box-shadow: 0 0 0 5px rgba(159,38,57,.10), 0 12px 36px rgba(0,0,0,.45);
    }

    .league-kicker {
        color: var(--gold);
        font: 600 .7rem/1 'Inter', sans-serif;
        letter-spacing: .23em;
        text-transform: uppercase;
        margin-bottom: .8rem;
    }

    .league-title {
        color: #f3ece4;
        font: 700 clamp(3.4rem, 8vw, 6rem)/.88 'Cormorant Garamond', serif;
        letter-spacing: .01em;
        margin: 0;
    }

    .league-title span {
        color: var(--wine);
        font-style: italic;
    }

    .league-subtitle {
        color: var(--muted);
        font: 500 .76rem/1.5 'Inter', sans-serif;
        letter-spacing: .16em;
        text-transform: uppercase;
        margin-top: 1.25rem;
    }

    .rule {
        height: 1px;
        background: linear-gradient(90deg, var(--wine), #3b292e 45%, transparent);
        margin: 2rem 0 1.6rem;
    }

    .stTabs [data-baseweb="tab-list"] {
        gap: 3.2rem;
        border-bottom: 1px solid #30292e;
    }

    .stTabs [data-baseweb="tab"] {
        height: 4.15rem;
        padding: 0 .35rem;
        color: #8f8788;
        background: transparent;
        font: 700 1.35rem/1 'Inter', sans-serif !important;
        font-size: 1.35rem !important;
        font-weight: 700 !important;
        letter-spacing: .12em;
        text-transform: uppercase;
    }

    /* Streamlit renders each label inside a nested button/span; keep the
       typography large at every level so the visible label cannot shrink. */
    .stTabs [data-baseweb="tab"] *,
    .stTabs [data-baseweb="tab"] button,
    .stTabs [data-baseweb="tab"] span {
        font-size: 1.35rem !important;
        font-weight: 700 !important;
        line-height: 1 !important;
    }

    /* Current Streamlit tab markup uses the stTab test id rather than
       BaseWeb's older data attribute. */
    .stTabs [data-testid="stTab"],
    .stTabs [data-testid="stTab"] *,
    .stTabs [data-testid="stTab"] p {
        font-size: 1.35rem !important;
        font-weight: 700 !important;
        line-height: 1 !important;
    }
    [data-testid="stTabs"] [data-testid="stTab"],
    [data-testid="stTabs"] [data-testid="stTab"] *,
    [data-testid="stTabs"] [data-testid="stTab"] p {
        font-size: 1.35rem !important;
        font-weight: 700 !important;
        line-height: 1 !important;
    }
    [data-testid="stTab"] {
        min-height: 4.2rem !important;
    }
    [data-testid="stTab"] p,
    [data-testid="stTab"] [data-testid="stMarkdownContainer"] {
        font-size: 1.8rem !important;
        font-weight: 700 !important;
        line-height: 1 !important;
        letter-spacing: .04em !important;
    }
    [role="tab"] p,
    [role="tab"] [data-testid="stMarkdownContainer"],
    [role="tab"] {
        font-size: 2rem !important;
        font-weight: 700 !important;
        line-height: 1 !important;
    }

    .stTabs [aria-selected="true"] { color: #f0e5dd !important; }

    .stTabs [data-baseweb="tab-highlight"] {
        background-color: var(--wine);
        height: 2px;
    }

    .stTabs [data-baseweb="tab-border"] { display: none; }

    .section-kicker {
        color: var(--gold);
        font: 600 .68rem/1 'Inter', sans-serif;
        letter-spacing: .2em;
        text-transform: uppercase;
        margin-bottom: .7rem;
    }

    .section-title {
        color: #f0e7df;
        font: 600 clamp(2rem, 4vw, 3rem)/1 'Cormorant Garamond', serif;
        margin-bottom: .8rem;
    }

    .vampire-card {
        position: relative;
        overflow: hidden;
        display: grid;
        grid-template-columns: 118px 1fr auto;
        align-items: center;
        gap: 1.35rem;
        padding: 1.45rem;
        margin: 2rem 0 2.5rem;
        background: linear-gradient(120deg, rgba(71,18,32,.88), rgba(22,17,21,.98) 60%);
        border: 1px solid #783146;
        border-radius: 6px;
        box-shadow: 0 22px 60px rgba(0,0,0,.24);
    }

    .vampire-card:after {
        content: "";
        position: absolute;
        width: 220px;
        height: 220px;
        right: -85px;
        top: -120px;
        border: 1px solid rgba(200,166,106,.16);
        border-radius: 50%;
    }

    .vampire-card img {
        width: 112px;
        height: 112px;
        border-radius: 4px;
        object-fit: cover;
        border: 1px solid #916174;
    }

    .creature-name {
        color: #f3ebe3;
        font: 600 1.85rem/1 'Cormorant Garamond', serif;
        margin: .25rem 0 .55rem;
    }

    .creature-name .emoji { font-size: 1.35rem; margin-right: .4rem; }

    .ability-name {
        color: var(--gold);
        font: 600 .66rem/1 'Inter', sans-serif;
        letter-spacing: .16em;
        text-transform: uppercase;
    }

    .creature-rule {
        color: #a69e9b;
        font: 400 .84rem/1.55 'Inter', sans-serif;
        max-width: 34rem;
    }

    .roster-mark {
        min-width: 178px;
        color: #d6c9bf;
        font: 500 .73rem/1.8 'Inter', sans-serif;
        letter-spacing: .04em;
        border-left: 1px solid #603140;
        padding-left: 1.2rem;
    }

    .roster-mark strong { color: #f0d9a8; font-weight: 600; }

    .lore {
        max-width: none;
        padding: .5rem 0 1.3rem 1.3rem;
        border-left: 2px solid var(--wine);
    }

    .lore p {
        color: #aaa19f;
        font: 400 1.08rem/1.85 'Inter', sans-serif;
        margin: 0 0 1rem;
    }

    .rules-strip {
        display: grid;
        grid-template-columns: repeat(4, 1fr);
        gap: 1px;
        margin: 1.3rem 0 3.5rem;
        background: #342b30;
        border: 1px solid #342b30;
    }

    .rule-stat { background: #151316; padding: 1rem; }
    .rule-stat b { display: block; color: #eee4dc; font: 600 1.45rem 'Cormorant Garamond', serif; }
    .rule-stat span { color: #827b7b; font: 500 .62rem 'Inter', sans-serif; letter-spacing: .12em; text-transform: uppercase; }

    .monster-card {
        position: relative;
        isolation: isolate;
        overflow: hidden;
        display: grid;
        grid-template-columns: 68px 1fr;
        gap: 1.1rem;
        align-items: center;
        padding: 1rem 1.2rem;
        margin-bottom: .75rem;
        background:
            linear-gradient(105deg, color-mix(in srgb, var(--card-accent) 26%, #171317), rgba(18,16,19,.96) 55%),
            #171317;
        border: 1px solid color-mix(in srgb, var(--card-accent) 54%, #332c31);
        border-left: 5px solid var(--card-accent);
        border-radius: 5px;
        box-shadow: inset 0 1px 0 rgba(255,255,255,.035), 0 10px 25px rgba(0,0,0,.16);
    }

    .monster-card:after {
        content: attr(data-sigil);
        position: absolute;
        z-index: -1;
        left: 42%;
        right: auto;
        top: 50%;
        transform: translateY(-50%) rotate(-8deg);
        color: color-mix(in srgb, var(--card-accent) 14%, transparent);
        font-size: 8rem;
        filter: grayscale(1);
        opacity: .42;
        pointer-events: none;
    }

    .monster-card img {
        width: 64px;
        height: 64px;
        border-radius: 4px;
        object-fit: cover;
        filter: grayscale(.18) contrast(1.1);
        border: 1px solid color-mix(in srgb, var(--card-accent) 62%, #4b4148);
        box-shadow: 0 0 18px color-mix(in srgb, var(--card-accent) 20%, transparent);
    }

    .monster-card.defeated {
        --card-accent: #aaa7aa !important;
        background: rgba(0,0,0,.08);
        border-color: rgba(190,187,191,.28);
        border-left-color: rgba(190,187,191,.42);
        box-shadow: none;
    }
    .monster-card.defeated:after { color:rgba(185,182,186,.035); }
    .monster-card.defeated .creature-name,
    .monster-card.defeated .ability-line,
    .monster-card.defeated .ability-line strong,
    .monster-card.defeated .lives,
    .monster-card.defeated .life-pips { color:#aaa7aa; }
    .monster-card.defeated .creature-name,
    .monster-card.defeated .lives { color:#b6b3b6; }
    .monster-card.defeated .ability-line,
    .monster-card.defeated .ability-line strong { color:#777477; }
    .monster-card.defeated img { filter:none; border-color:rgba(190,187,191,.32); box-shadow:none; }

    .monster-card .creature-name { font-size: 1.5rem; margin: 0 0 .35rem; }

    .ability-line {
        color: #a9a0a0;
        font: 400 .79rem/1.5 'Inter', sans-serif;
        padding-right: 10rem;
    }

    .ability-line strong {
        color: var(--card-accent);
        font-size: .68rem;
        letter-spacing: .13em;
        text-transform: uppercase;
    }

    .lives {
        position: absolute;
        top: 1rem;
        right: 1rem;
        color: #d8ccc4;
        font: 700 1rem 'Inter', sans-serif;
        letter-spacing: .1em;
        text-transform: uppercase;
    }

    .life-pips { color: var(--card-accent); letter-spacing: .08em; margin-left: .3rem; font-size:1.25rem; }

    .base-roster {
        color: #827b7b;
        font: 500 .68rem/1.5 'Inter', sans-serif;
        letter-spacing: .06em;
        text-transform: uppercase;
        margin: -.2rem 0 1.3rem;
    }

    [data-testid="stSelectbox"] {
        max-width: 420px;
        margin: 1.2rem 0 1.7rem;
    }

    [data-testid="stSelectbox"] label p {
        color: var(--gold);
        font-size: .68rem;
        font-weight: 600;
        letter-spacing: .15em;
        text-transform: uppercase;
    }

    [data-testid="stSelectbox"] [data-baseweb="select"] > div {
        background: #171418;
        border-color: #41363d;
    }

    .team-hero {
        position: relative;
        isolation: isolate;
        overflow: hidden;
        display: grid;
        grid-template-columns: 250px 1fr;
        gap: 2rem;
        align-items: center;
        padding: 1.6rem;
        background:
            radial-gradient(circle at 15% 50%, color-mix(in srgb, var(--team-accent) 28%, transparent), transparent 25rem),
            linear-gradient(120deg, color-mix(in srgb, var(--team-accent) 19%, #171419), #111013 62%);
        border: 1px solid color-mix(in srgb, var(--team-accent) 58%, #342d32);
        border-radius: 7px;
        box-shadow: 0 24px 65px rgba(0,0,0,.27);
    }

    .team-hero:after {
        content: attr(data-sigil);
        position: absolute;
        z-index: -1;
        right: 2rem;
        top: 50%;
        transform: translateY(-50%) rotate(-9deg);
        font-size: 12rem;
        opacity: .045;
        filter: grayscale(1);
    }

    .team-hero img {
        width: 250px;
        height: 250px;
        object-fit: cover;
        border-radius: 6px;
        border: 1px solid color-mix(in srgb, var(--team-accent) 68%, #4a4146);
        box-shadow: 0 14px 38px rgba(0,0,0,.42);
    }

    .dossier-label {
        color: var(--team-accent);
        font: 600 .68rem 'Inter', sans-serif;
        letter-spacing: .19em;
        text-transform: uppercase;
    }

    .team-name {
        color: #f2e9e1;
        font: 700 clamp(2.7rem, 6vw, 4.6rem)/.95 'Cormorant Garamond', serif;
        margin: .45rem 0 .8rem;
    }

    .team-power {
        max-width: 42rem;
        color: #b1a7a5;
        font: 400 .91rem/1.65 'Inter', sans-serif;
    }

    .team-power strong { color: var(--team-accent); }

    .dossier-stats {
        display: flex;
        gap: 2.2rem;
        margin-top: 1.5rem;
    }

    .dossier-stat b {
        display: block;
        color: #f0e6de;
        font: 600 1.55rem 'Cormorant Garamond', serif;
    }

    .dossier-stat span {
        color: #7f7778;
        font: 600 .6rem 'Inter', sans-serif;
        letter-spacing: .13em;
        text-transform: uppercase;
    }

    .hunt-timeline { margin-top:1.25rem; padding-top:.9rem; border-top:1px solid color-mix(in srgb,var(--team-accent) 28%,#302a2e); }
    .hunt-timeline-title { display:flex; align-items:center; gap:.42rem; color:#8d8584; font:600 .58rem 'Inter',sans-serif; letter-spacing:.14em; text-transform:uppercase; margin-bottom:.55rem; }
    .timeline-help { position:relative; display:inline-flex; align-items:center; justify-content:center; width:1rem; height:1rem; flex:0 0 1rem; border:1px solid #595155; border-radius:50%; color:#aaa1a2; background:#171417; font:700 .62rem 'Inter',sans-serif; letter-spacing:0; text-transform:none; cursor:help; outline:none; }
    .timeline-help-tip { position:absolute; right:0; bottom:calc(100% + .55rem); z-index:20; width:min(290px,78vw); padding:.7rem .78rem; border:1px solid #4a4145; border-radius:5px; background:#191519; color:#c9c0bb; box-shadow:0 12px 30px rgba(0,0,0,.48); font:500 .67rem/1.55 'Inter',sans-serif; letter-spacing:0; text-align:left; text-transform:none; opacity:0; visibility:hidden; transform:translateY(4px); transition:opacity .15s ease,transform .15s ease,visibility .15s ease; pointer-events:none; }
    .timeline-help:hover .timeline-help-tip,.timeline-help:focus .timeline-help-tip,.timeline-help:focus-within .timeline-help-tip { opacity:1; visibility:visible; transform:translateY(0); }
    .timeline-help-tip b { color:#f1e7df; }
    .hunt-weeks { display:flex; gap:.28rem; flex-wrap:wrap; }
    .hunt-week-cell { width:1.58rem; display:flex; flex-direction:column; align-items:center; gap:.2rem; }
    .hunt-week { width:1.58rem; height:1.58rem; display:flex; align-items:center; justify-content:center; border-radius:50%; border:1px solid #4a4145; background:#171417; color:#8f8787; font:700 .78rem 'Inter',sans-serif; box-sizing:border-box; }
    .hunt-week-number { color:#665f61; font:600 .5rem 'Inter',sans-serif; line-height:1; }
    .hunt-week.survived { color:#8ed3a4; border-color:#4f8d68; background:#13251b; }
    .hunt-week.lost { color:#f08e87; border-color:#9e4b50; background:#32171b; }
    .hunt-week.danger { color:#f2c06b; border-color:#a87736; background:#302312; }
    .hunt-week.stolen { color:#ffb2b4; border-color:#d0495c; background:#4a1520; box-shadow:0 0 10px rgba(210,58,79,.35); }
    .hunt-week.eliminated { color:#726b6d; border-color:#393336; background:#111012; }
    .hunt-week.scheduled { color:#686162; border-color:#302b2f; background:#111012; }
    .hunt-week.gambler-positive { text-decoration:underline 2px #7fc39a; text-underline-offset:3px; }
    .hunt-week.gambler-negative { text-decoration:overline 2px #ef8b83; text-decoration-thickness:2px; }
    .hunt-week.oracle-bonus { box-shadow:0 0 0 2px #9974bd, 0 0 12px rgba(153,116,189,.45); }
    .hunt-legend { margin-top:.55rem; color:#81797a; font:500 .58rem 'Inter',sans-serif; line-height:1.55; }

    .profile-grid {
        display: grid;
        grid-template-columns: 1.4fr .8fr;
        gap: 1rem;
        margin-top: 1rem;
    }

    .profile-grid.archive-full { grid-template-columns: 1fr; }

    .profile-panel {
        background: linear-gradient(145deg, rgba(24,21,25,.98), rgba(15,14,16,.98));
        border: 1px solid #312b30;
        border-radius: 5px;
        padding: 1.35rem 1.45rem;
    }

    .profile-panel h3 {
        color: #eee4dc;
        font: 600 1.5rem 'Cormorant Garamond', serif;
        margin: .25rem 0 .7rem;
    }

    .profile-panel p {
        color: #9f9795;
        font: 400 .86rem/1.75 'Inter', sans-serif;
        margin: 0;
    }

    .position-grid {
        display: grid;
        grid-template-columns: repeat(3, 1fr);
        gap: .55rem;
        margin-top: .7rem;
    }

    .position-slot {
        background: #111012;
        border: 1px solid #302a2e;
        border-top-color: var(--team-accent);
        padding: .7rem;
        text-align: center;
    }

    .position-slot b { display: block; color: #e6ddd5; font: 600 1.2rem 'Cormorant Garamond', serif; }
    .position-slot span { color: #777071; font: 600 .6rem 'Inter', sans-serif; letter-spacing: .1em; }

    .roster-empty {
        display: flex;
        align-items: center;
        justify-content: space-between;
        gap: 1rem;
        margin-top: 1rem;
        padding: 1rem 1.15rem;
        background: color-mix(in srgb, var(--team-accent) 7%, #121013);
        border: 1px dashed color-mix(in srgb, var(--team-accent) 42%, #393137);
        border-radius: 4px;
        color: #898182;
        font: 400 .78rem/1.5 'Inter', sans-serif;
    }

    .roster-empty strong { color: var(--team-accent); font-weight: 600; }

    .roster-header { display:flex; justify-content:space-between; align-items:end; gap:1rem; margin:1.3rem 0 .65rem; }
    .roster-header h3 { color:#eee4dc; font:600 1.75rem 'Cormorant Garamond',serif; margin:.2rem 0 0; }
    .data-status { color:#8c8484; font:600 .61rem 'Inter',sans-serif; letter-spacing:.12em; text-transform:uppercase; }
    .data-status.live { color:#76b790; }
    .roster-table { overflow:hidden; background:#121013; border:1px solid #302a2f; border-radius:5px; }
    .roster-row { display:grid; grid-template-columns:58px minmax(180px,1fr) 100px 110px 90px; align-items:center; min-height:47px; border-bottom:1px solid #272226; }
    .roster-row:last-child { border-bottom:0; }
    .roster-row > div { padding:.62rem .82rem; }
    .roster-row.stolen-following { background:linear-gradient(90deg,rgba(172,46,68,.25),rgba(38,19,25,.55)); box-shadow:inset 3px 0 #d4546a; }
    .roster-row.stolen-following .player strong { color:#ffd9df; }
    .stolen-badge { display:inline-block; margin-left:.6rem; padding:.17rem .4rem; border:1px solid #b74b60; border-radius:3px; background:#521d2b; color:#ffd7dc; font:700 .55rem 'Inter',sans-serif; letter-spacing:.05em; text-transform:uppercase; }
    .siren-badge { display:inline-block; margin-left:.6rem; padding:.17rem .4rem; border:1px solid #22c7c9; border-radius:3px; background:#12383b; color:#9ff6f4; font:700 .55rem 'Inter',sans-serif; letter-spacing:.05em; text-transform:uppercase; box-shadow:0 0 8px rgba(34,199,201,.2); }
    .stolen-score-name { color:#ffb6c1 !important; }
    .stolen-origin { display:block; margin-top:.1rem; color:#a96875; font:500 .57rem 'Inter',sans-serif; }
    .roster-row.header { min-height:34px; background:color-mix(in srgb,var(--team-accent) 12%,#171418); color:#827a7b; font:600 .59rem 'Inter',sans-serif; letter-spacing:.12em; text-transform:uppercase; }
    .roster-player { color:#ddd4cd; font:500 .82rem 'Inter',sans-serif; }
    .roster-meta,.roster-score { color:#807879; font:500 .7rem 'Inter',sans-serif; }
    .pos-pill { display:inline-block; min-width:38px; padding:.25rem .45rem; color:var(--team-accent); background:color-mix(in srgb,var(--team-accent) 10%,#121013); border:1px solid color-mix(in srgb,var(--team-accent) 40%,#302a2f); border-radius:99px; font:600 .62rem 'Inter',sans-serif; text-align:center; }

    .scoreboard-grid {
        display: grid;
        grid-template-columns: minmax(310px, 2fr) minmax(310px, 2fr) minmax(230px, 1fr);
        gap: 1rem;
        align-items: start;
        margin-top: 1rem;
    }

    .score-card, .league-board {
        position: relative;
        overflow: hidden;
        background:
            radial-gradient(circle at 90% 4%, color-mix(in srgb, var(--score-accent) 24%, transparent), transparent 32%),
            linear-gradient(155deg, color-mix(in srgb, var(--score-accent) 15%, #171418), #0d0c0e 62%);
        border: 1px solid color-mix(in srgb, var(--score-accent) 45%, #322b30);
        border-radius: 6px;
        box-shadow: 0 20px 55px rgba(0,0,0,.32), inset 0 1px color-mix(in srgb,var(--score-accent) 55%,transparent);
    }

    .score-card:after { content:attr(data-sigil); position:absolute; right:-.35rem; top:4.2rem; color:color-mix(in srgb,var(--score-accent) 9%,transparent); font-size:8rem; line-height:1; pointer-events:none; }
    .score-card.vampire-side { border-width:2px; box-shadow:0 0 34px rgba(159,38,57,.28),0 22px 60px rgba(0,0,0,.38); }
    .score-card-head { position:relative; z-index:1; display:flex; align-items:center; gap:1rem; min-height:108px; box-sizing:border-box; padding:1.15rem; border-bottom:1px solid #302a2e; }
    .score-card-head img { width:82px; height:82px; object-fit:cover; border-radius:5px; border:1px solid var(--score-accent); box-shadow:0 0 20px color-mix(in srgb,var(--score-accent) 28%,transparent); }
    .score-card-head h3 { color:#f3e9e1; font:700 clamp(1.55rem,2.5vw,2.15rem) 'Cormorant Garamond',serif; margin:.12rem 0 0; }
    .score-card-head span { color:#81797a; font:600 .57rem 'Inter',sans-serif; letter-spacing:.12em; text-transform:uppercase; }
    .head-score { margin-left:auto; text-align:right; }
    .head-score b { display:block; color:var(--score-accent); font:700 2.25rem 'Cormorant Garamond',serif; line-height:.9; }
    .head-score span { font-size:.5rem; }
    .block-mark { margin-left:auto; color:#e5a353 !important; border:1px solid #8d582d; padding:.35rem .5rem; border-radius:3px; }
    .lineup-list { padding:.35rem .8rem; }
    .lineup-row { display:grid; grid-template-columns:68px 1fr 72px; gap:.55rem; align-items:center; min-height:43px; border-bottom:1px solid #292428; }
    .lineup-row:last-child { border-bottom:0; }
    .lineup-row.stolen-following, .bench-row.stolen-following { background:linear-gradient(90deg,rgba(155,38,60,.22),rgba(30,17,22,.44)); }
    .lineup-slot { color:var(--score-accent); font:700 .58rem 'Inter',sans-serif; letter-spacing:.08em; }
    .lineup-player strong { display:block; color:#dcd3cc; font:500 .78rem 'Inter',sans-serif; }
    .lineup-player span { color:#746d6e; font:500 .59rem 'Inter',sans-serif; }
    .lineup-player .stolen-origin { color:#bd7d89; }
    .lineup-player .game-meta { display:flex; align-items:center; flex-wrap:wrap; gap:.35rem; margin-top:.12rem; }
    .game-marker { display:inline-flex; align-items:center; padding:.12rem .35rem; border:1px solid #4b4145; border-radius:3px; color:#b9aaa8; background:#211b1e; font:700 .54rem 'Inter',sans-serif; font-style:normal; white-space:nowrap; }
    .game-marker.scheduled { color:#e0bb78; border-color:#70522f; background:#2b2118; }
    .game-marker.live { color:#a8e8ba; border-color:#417950; background:#1a2a1e; }
    .game-marker.final { color:#9e9798; border-color:#484245; background:#1d1a1d; }
    .game-marker.bye { color:#777073; border-color:#393438; background:#171518; }
    .lineup-points { color:#e9dfd6; font:600 .86rem 'Inter',sans-serif; text-align:right; padding-right:.28rem; }
    .lineup-row.bonus { margin-top:.35rem; background:color-mix(in srgb,var(--score-accent) 8%,#151215); border-top:1px solid color-mix(in srgb,var(--score-accent) 42%,#302a2e); }
    .score-total { display:flex; align-items:end; justify-content:space-between; padding:1rem; background:#0c0b0d; border-top:1px solid #332c31; }
    .score-total span { color:#777071; font:600 .6rem 'Inter',sans-serif; letter-spacing:.12em; text-transform:uppercase; }
    .score-total b { color:var(--score-accent); font:700 2rem 'Cormorant Garamond',serif; }
    .score-card.previously-eliminated { --score-accent:#aaa7aa !important; background:rgba(0,0,0,.06); border-color:rgba(190,187,191,.28); box-shadow:none; }
    .score-card.previously-eliminated .lineup-row { border-color:rgba(170,167,170,.14); }
    .score-card.previously-eliminated .lineup-slot,
    .score-card.previously-eliminated .lineup-points,
    .score-card.previously-eliminated .lineup-player strong { color:#aaa7aa; }
    .score-card.previously-eliminated .lineup-player span { color:#686568; }

    .league-board { --score-accent:#9f2639; height:1035px; min-height:0; box-sizing:border-box; padding:.7rem; background:linear-gradient(160deg,#241117,#0e0d0f 68%); }
    .league-board-title { color:#f0e2d9; font:700 1.8rem 'Cormorant Garamond',serif; margin:.15rem .25rem .7rem; }
    .rank-tiles { display:grid; height:calc(100% - 3rem); grid-template-rows:repeat(12,minmax(0,1fr)); gap:.45rem; }
    .league-board.compact { height:auto; min-height:0; }
    .league-board.compact .rank-tiles { height:auto; grid-template-rows:none; }
    .league-board.fun-board { margin-top:1rem; background:linear-gradient(160deg,#17151a,#0d0c0e 72%); border-color:#343036; }
    .league-board.fun-board .league-board-title { font-size:1.35rem; margin-bottom:.55rem; }
    .rank-tile { position:relative; display:grid; grid-template-columns:26px minmax(0,1fr) 28px auto; gap:.45rem; align-items:center; min-height:55px; padding:.48rem .58rem; overflow:hidden; background:linear-gradient(100deg,color-mix(in srgb,var(--rank-accent) 20%,#171418),#111012 75%); border:1px solid color-mix(in srgb,var(--rank-accent) 35%,#2d282c); border-radius:5px; }
    .rank-team { min-width:0; }
    .rank-score { grid-column:4; white-space:nowrap; }
    .rank-tile.vampire-rank { border-color:#cf4058; background:linear-gradient(100deg,#4a1520,#171014 75%); box-shadow:0 0 15px rgba(190,40,64,.25); }
    .rank-tile.vampire-rank:after { content:none; }
    .rank-tile.vampire-rank { min-height:55px; grid-template-columns:28px minmax(0,1fr) 30px auto; padding:.48rem .62rem; }
    .rank-tile.vampire-rank .rank-team strong { color:#fff0e9; font-size:.98rem; }
    .rank-tile.vampire-rank .rank-team span { color:#e28b98; }
    .rank-tile.vampire-rank .rank-number { font-size:.82rem; }
    .rank-tile.vampire-rank .rank-score { color:#ffb5bd; font-size:1.05rem; }
    .rank-tile.previously-eliminated { --rank-accent:#aaa7aa !important; background:rgba(0,0,0,.06); border-color:rgba(190,187,191,.28); box-shadow:none; }
    .rank-tile.previously-eliminated .rank-number,
    .rank-tile.previously-eliminated .rank-team strong,
    .rank-tile.previously-eliminated .rank-team span,
    .rank-tile.previously-eliminated .rank-score { color:#aaa7aa; }
    .rank-tile.previously-eliminated .rank-team span { color:#686568; }
    .rank-tile.previously-eliminated .rank-pending { color:#8d898d; border-color:rgba(190,187,191,.3); background:transparent; box-shadow:none; }
    .rank-number { color:var(--rank-accent); font:700 .76rem 'Inter',sans-serif; text-align:center; }
    .rank-pending { display:grid; place-items:center; width:27px; height:27px; border:1px solid color-mix(in srgb,var(--rank-accent) 66%,#4b4145); border-radius:99px; color:#f4e9e2; background:color-mix(in srgb,var(--rank-accent) 28%,#1b1619); font:700 .72rem 'Inter',sans-serif; box-shadow:0 0 11px color-mix(in srgb,var(--rank-accent) 16%,transparent); }
    .rank-tile.vampire-rank .rank-pending { width:29px; height:29px; color:#fff; border-color:#e05268; background:#802338; box-shadow:0 0 14px rgba(224,82,104,.38); }
    .rank-pending.final, .rank-tile.vampire-rank .rank-pending.final { color:#fff; background:#080808; border-color:#6e696b; box-shadow:none; }
    .rank-team strong { display:block; overflow:hidden; color:#ddd3cc; font:600 .86rem 'Inter',sans-serif; white-space:nowrap; text-overflow:ellipsis; }
    .rank-team span { display:block; overflow:hidden; color:#746c6e; font:500 .55rem 'Inter',sans-serif; white-space:nowrap; text-overflow:ellipsis; }
    .rank-team span.rank-status { font-weight:700; letter-spacing:.06em; text-transform:uppercase; }
    .rank-status.safe { color:#7fc39a; }
    .rank-status.danger { color:#ef8b83; }
    .rank-status.hunter { color:#f2a4b0; }
    .rank-status.unknown { color:#8b8382; }
    .rank-score { color:#f0e5dc; font:700 1rem 'Inter',sans-serif; }
    .bench-list { margin:.55rem 0 1rem; padding:.35rem .75rem; background:#0e0d0f; border:1px solid #302a2e; border-radius:5px; }
    .bench-title { color:#837b7c; font:700 .56rem 'Inter',sans-serif; letter-spacing:.13em; text-transform:uppercase; padding:.55rem 0 .35rem; }
    .bench-row { display:grid; grid-template-columns:52px 1fr 52px; gap:.5rem; align-items:center; min-height:35px; border-top:1px solid #282327; }
    .bench-row span { color:#756e6f; font:600 .55rem 'Inter',sans-serif; }
    .bench-row strong { color:#c8bfb9; font:500 .68rem 'Inter',sans-serif; }
    .bench-row .bench-meta { display:inline-flex; align-items:center; gap:.28rem; margin-left:.35rem; color:#777071; font:500 .55rem 'Inter',sans-serif; }
    .bench-row b { color:#a49b97; font:600 .67rem 'Inter',sans-serif; text-align:right; }
    .opponent-picker-title { color:#d9c9c0; font:600 .62rem 'Inter',sans-serif; letter-spacing:.14em; text-transform:uppercase; margin-bottom:.35rem; }
    div[data-testid="stVerticalBlockBorderWrapper"]:has(.opponent-picker-title) { min-height:108px; box-sizing:border-box; background:linear-gradient(145deg,#24151b,#130f12); border:1px solid #8f3a4c; border-radius:6px; padding:.55rem .7rem .7rem; box-shadow:0 0 22px rgba(159,38,57,.18); }
    div[data-testid="stVerticalBlockBorderWrapper"]:has(.opponent-picker-title) img { border-radius:5px; box-shadow:0 0 18px rgba(159,38,57,.35); }
    div[data-testid="stVerticalBlockBorderWrapper"]:has(.opponent-picker-title) [data-baseweb="select"] > div { min-height:62px; background:rgba(65,25,34,.92); border:1px solid #a34b60; color:#f5e9e2; font:600 1rem 'Cormorant Garamond',serif; box-shadow:0 0 18px rgba(159,38,57,.16); }
    div[data-testid="stVerticalBlockBorderWrapper"]:has(.opponent-picker-title) [data-baseweb="select"] svg { color:#e3a5ad; }

    .available-intro { display:flex; justify-content:space-between; align-items:end; gap:1rem; margin:.35rem 0 1.1rem; padding:1.15rem 1.3rem; background:linear-gradient(120deg,#251117,#111012 72%); border:1px solid #64303b; border-radius:6px; }
    .available-intro h2 { margin:0; color:#f0e3db; font:700 2rem 'Cormorant Garamond',serif; }
    .available-intro p { max-width:690px; margin:.25rem 0 0; color:#988f8d; font:500 .76rem/1.55 'Inter',sans-serif; }
    .available-week { flex:0 0 auto; color:#df8795; font:700 .7rem 'Inter',sans-serif; letter-spacing:.13em; text-transform:uppercase; }
    .pool-section { --pool-accent:#a82e43; margin:0 0 1.05rem; overflow:hidden; background:#111012; border:1px solid color-mix(in srgb,var(--pool-accent) 42%,#302a2f); border-radius:6px; }
    .pool-heading { display:flex; justify-content:space-between; align-items:center; padding:.8rem 1rem; background:linear-gradient(100deg,color-mix(in srgb,var(--pool-accent) 22%,#191519),#121012 74%); border-bottom:1px solid color-mix(in srgb,var(--pool-accent) 36%,#302a2f); }
    .pool-heading strong { color:#f1e5dd; font:700 1.45rem 'Cormorant Garamond',serif; }
    .pool-heading span { color:var(--pool-accent); font:700 .68rem 'Inter',sans-serif; letter-spacing:.13em; text-transform:uppercase; }
    .pool-row { display:grid; grid-template-columns:42px minmax(150px,1fr) 65px; gap:.5rem; align-items:center; min-height:42px; padding:0 .9rem; border-bottom:1px solid #292428; }
    .pool-row:last-child { border-bottom:0; }
    .pool-row.header { min-height:31px; color:#746d6e; font:700 .55rem 'Inter',sans-serif; letter-spacing:.12em; text-transform:uppercase; }
    .pool-rank { color:var(--pool-accent); font:700 .72rem 'Inter',sans-serif; }
    .pool-player { color:#ddd3cc; font:600 .79rem 'Inter',sans-serif; }
    .pool-team { overflow:hidden; color:#807879; font:500 .66rem 'Inter',sans-serif; white-space:nowrap; text-overflow:ellipsis; }
    .realm-intro { margin:.35rem 0 1rem; padding:1.15rem 1.3rem; background:linear-gradient(115deg,#251117,#111012 72%); border:1px solid #64303b; border-radius:6px; }
    .realm-intro h2 { margin:0; color:#f0e3db; font:700 2rem 'Cormorant Garamond',serif; }
    .realm-intro p { margin:.25rem 0 0; color:#988f8d; font:500 .76rem/1.5 'Inter',sans-serif; }
    .realm-table { overflow:hidden; background:#111012; border:1px solid #3d2b31; border-radius:6px; }
    .realm-row { display:grid; grid-template-columns:48px minmax(180px,1.2fr) 100px 110px minmax(170px,1fr) minmax(150px,1fr); gap:.55rem; align-items:center; min-height:65px; padding:.35rem .8rem; border-bottom:1px solid #292428; }
    .realm-row:last-child { border-bottom:0; }
    .realm-row.header { min-height:34px; color:#756d6e; font:700 .56rem 'Inter',sans-serif; letter-spacing:.1em; text-transform:uppercase; }
    .realm-row img { width:44px; height:44px; object-fit:cover; border-radius:4px; border:1px solid var(--realm-accent); }
    .realm-team strong { display:block; color:#e6dcd5; font:700 .9rem 'Inter',sans-serif; }
    .realm-team span,.realm-cell { color:#948a89; font:500 .67rem 'Inter',sans-serif; }
    .realm-score { color:#f0e5dc; font:700 1rem 'Inter',sans-serif; }
    .realm-row.vampire { background:linear-gradient(100deg,#4a1520,#171014 75%); box-shadow:inset 3px 0 #cf4058; }
    .realm-cross-wrap { overflow-x:auto; background:#111012; border:1px solid #3d2b31; border-radius:6px; }
    .realm-cross { width:100%; min-width:1080px; border-collapse:collapse; color:#eee; font-family:'Inter',sans-serif; }
    .realm-cross th,.realm-cross td { padding:.55rem .45rem; text-align:center; border-bottom:1px solid #292428; font-size:.7rem; }
    .realm-cross thead th { color:#a99b99; font-size:.58rem; text-transform:uppercase; letter-spacing:.06em; background:#1b1518; }
    .realm-cross thead th img { display:block; width:34px; height:34px; margin:0 auto .25rem; object-fit:cover; border-radius:50%; }
    .realm-cross tbody th { text-align:left; white-space:nowrap; color:#f0e5dc; font-size:.82rem; }
    .realm-cross tbody th small { display:block; color:#8f8182; font-size:.58rem; font-weight:500; }
    .realm-cross tbody tr.active { background:linear-gradient(100deg,#4a1520,#171014 75%); box-shadow:inset 3px 0 #cf4058; }
    .realm-cross tbody tr.victorious { background:linear-gradient(100deg,rgba(70,119,83,.36),rgba(25,24,19,.92) 75%); box-shadow:inset 3px 0 #8fc47f; }
    .realm-cross tbody tr.victorious th { color:#d9efcf; }
    .victory-label { color:#aee09c; font:800 .72rem 'Inter',sans-serif; letter-spacing:.1em; text-transform:uppercase; text-shadow:0 0 10px rgba(143,196,127,.28); }
    .realm-cross td { color:#cbbfba; font-weight:700; }
    .realm-cross td.stolen { color:#e6b86a; font-weight:600; min-width:150px; }
    .realm-cross td.life-diamonds { color:#d45a68; letter-spacing:.12em; font-size:1rem; white-space:nowrap; }
    .realm-cross td.life-diamonds small { display:block; margin-top:.2rem; font:700 .52rem 'Inter',sans-serif; letter-spacing:.08em; }
    .realm-cross td.life-diamonds small.beat { color:#f6a7a9; }
    .realm-cross td.life-diamonds small.safe { color:#8fb4a4; }
    .realm-cross td.life-diamonds small.hit { color:#e7bb70; }
    .realm-cross td.life-diamonds small.live { color:#b5a8a0; }
    .realm-cross td.realm-score small { display:block; margin-top:.18rem; color:#998e8b; font:.55rem 'Inter',sans-serif; }
    .summary-hero { display:grid; grid-template-columns:minmax(0,1.3fr) minmax(0,1fr); gap:1rem; align-items:end; margin:.35rem 0 1rem; padding:1.2rem 1.35rem; background:linear-gradient(115deg,#2a1219,#111012 70%); border:1px solid #64303b; border-radius:8px; }
    .summary-kicker { color:#cf4058; font:700 .58rem 'Inter',sans-serif; letter-spacing:.14em; text-transform:uppercase; }
    .summary-hero-title { margin:.1rem 0 0; color:#f0e3db; font:700 2.2rem/1.15 'Cormorant Garamond',serif; }
    .summary-hero p { margin:.3rem 0 0; color:#a2978f; font:500 .76rem/1.55 'Inter',sans-serif; max-width:46ch; }
    .summary-hero-stats { display:grid; grid-template-columns:repeat(2,minmax(0,1fr)); gap:.5rem; }
    .summary-hero-stats div { padding:.55rem .7rem; background:rgba(14,11,13,.72); border:1px solid #3d2b31; border-radius:6px; }
    .summary-hero-stats span { display:block; color:#8f8384; font:700 .54rem 'Inter',sans-serif; letter-spacing:.1em; text-transform:uppercase; }
    .summary-hero-stats strong { color:#f2e6dd; font:800 1.25rem 'Inter',sans-serif; }
    .summary-hero-stats strong small { color:#8f8384; font-size:.7rem; font-weight:600; }
    .summary-hero-stats strong.stage-text { color:#e4b96f; font-size:1rem; }
    .overall-board { margin:0 0 1.1rem; padding:.85rem .9rem .5rem; border:1px solid #50343d; border-radius:8px; background:linear-gradient(150deg,#211015,#100e11 72%); }
    .board-head, .section-head { display:flex; justify-content:space-between; align-items:baseline; gap:1rem; }
    .summary-title { margin:0; color:#f0e2d9; font:700 1.55rem/1.2 'Cormorant Garamond',serif; letter-spacing:0; text-transform:none; }
    .board-head span, .section-head span { color:#8f8384; font:600 .62rem 'Inter',sans-serif; letter-spacing:.06em; text-transform:uppercase; }
    .section-head { margin:1.3rem 0 .55rem; }
    .board-legend { display:flex; flex-wrap:wrap; gap:.9rem; margin:.35rem 0 .45rem; color:#9b9090; font:600 .6rem 'Inter',sans-serif; }
    .board-legend span { display:inline-flex; align-items:center; gap:.3rem; }
    .board-legend i { display:inline-block; width:12px; height:8px; border-radius:2px; }
    .board-row { display:grid; grid-template-columns:46px minmax(180px,1fr) 150px 100px 120px; gap:.75rem; align-items:center; min-height:66px; padding:.5rem .6rem; border-top:1px solid #30272c; border-radius:4px; }
    .board-row.active { background:linear-gradient(90deg,rgba(122,24,43,.42),transparent); box-shadow:inset 3px 0 #cf4058; }
    .board-row.champion { background:linear-gradient(90deg,rgba(129,101,45,.38),transparent); box-shadow:inset 3px 0 #d5b466; }
    .board-rank { color:#f0e2d9; font:800 1.15rem 'Inter',sans-serif; text-align:center; }
    .board-rank .move { display:block; font:700 .56rem 'Inter',sans-serif; }
    .board-rank .move.up { color:#7fc79a; } .board-rank .move.down { color:#e27c86; } .board-rank .move.same { color:#6f6668; }
    .board-team strong { display:block; color:#eee3dc; font:700 .9rem 'Inter',sans-serif; }
    .board-team small { display:block; margin:.12rem 0 .35rem; color:#938889; font:600 .6rem 'Inter',sans-serif; }
    .board-bar { display:flex; gap:2px; height:8px; background:#1d171a; border-radius:4px; overflow:hidden; }
    .seg { display:block; height:100%; border-radius:2px; }
    .seg-1 { background:#338ced; } .seg-2 { background:#e76624; } .seg-3 { background:#00a888; } .seg-4 { background:#d28e05; }
    .seg-sealed { background:repeating-linear-gradient(45deg,#4a3b40 0 4px,#2a2125 4px 8px); }
    .stage-chip { display:inline-block; padding:.22rem .55rem; border-radius:999px; font:700 .6rem 'Inter',sans-serif; letter-spacing:.05em; border:1px solid #4a3b40; color:#d9ccc4; background:#1b1518; }
    .stage-chip.stage-3 { border-color:#8b2c3d; color:#f2b8bf; } .stage-chip.stage-4 { border-color:#a8873e; color:#f0d59a; }
    .stage-chip.sealed { color:#9b8f8f; border-style:dashed; }
    .board-week { color:#cbbfba; font:700 .8rem 'Inter',sans-serif; text-align:right; }
    .board-week span { display:block; color:#7d7375; font:600 .56rem 'Inter',sans-serif; letter-spacing:.07em; text-transform:uppercase; }
    .board-total { color:#e4b96f; font:800 1.3rem 'Inter',sans-serif; text-align:right; }
    .board-total small { display:block; color:#8a7f80; font:600 .58rem 'Inter',sans-serif; }
    .rates-wrap { margin:0 0 .4rem; }
    .rates-head p { margin:.2rem 0 .65rem; color:#9b9090; font:500 .72rem/1.5 'Inter',sans-serif; }
    .rate-cards { display:grid; grid-template-columns:repeat(4,minmax(0,1fr)); gap:.6rem; }
    .rate-card { padding:.7rem .8rem; background:#141113; border:1px solid #3d2b31; border-top:3px solid #4a3b40; border-radius:6px; }
    .rate-card.rate-1 { border-top-color:#338ced; } .rate-card.rate-2 { border-top-color:#e76624; } .rate-card.rate-3 { border-top-color:#00a888; } .rate-card.rate-4 { border-top-color:#d28e05; }
    .rate-card.sealed { border-style:dashed; }
    .rate-card span { display:block; color:#a89c98; font:700 .58rem 'Inter',sans-serif; letter-spacing:.09em; text-transform:uppercase; }
    .rate-card strong { display:block; color:#f2e6dd; font:800 1.6rem 'Inter',sans-serif; }
    .rate-card small { display:block; color:#8f8384; font:500 .64rem 'Inter',sans-serif; }
    .rate-card em { display:block; margin-top:.3rem; color:#e4b96f; font:600 .62rem 'Inter',sans-serif; font-style:normal; }
    .week-cards { display:grid; grid-template-columns:repeat(auto-fit,minmax(230px,1fr)); gap:.65rem; }
    .week-card { padding:.75rem .85rem; background:#131012; border:1px solid #3d2b31; border-radius:6px; }
    .week-card.active { border-color:#8b2c3d; box-shadow:inset 0 3px #cf4058; }
    .week-card-head { display:flex; justify-content:space-between; align-items:center; }
    .week-card-head strong { color:#eee3dc; font:700 .86rem 'Inter',sans-serif; }
    .week-card-head span { color:#9b9090; font:700 .58rem 'Inter',sans-serif; letter-spacing:.06em; text-transform:uppercase; }
    .week-card-score { display:grid; grid-template-columns:1fr 1fr; gap:.4rem; margin:.5rem 0; color:#f0e5dc; font:800 1.05rem 'Inter',sans-serif; }
    .week-card-score div:last-child { color:#e4b96f; text-align:right; }
    .week-card-score small { display:block; color:#7d7375; font:600 .54rem 'Inter',sans-serif; letter-spacing:.07em; text-transform:uppercase; }
    .week-card ul { list-style:none; margin:0; padding:0; }
    .week-card li { display:flex; justify-content:space-between; gap:.5rem; padding:.28rem 0; border-top:1px solid #241d21; color:#cbbfba; font:500 .68rem 'Inter',sans-serif; }
    .week-card li span { color:#e4b96f; font-weight:700; }
    .week-card li.none, .week-card li.sealed { color:#7d7375; }
    .week-card-foot { margin-top:.4rem; color:#8f8384; font:500 .62rem 'Inter',sans-serif; }
    .week-card-foot b { color:#e6b86a; }
    .tier-label { margin:.9rem 0 .35rem; color:#cf4058; font:700 .62rem 'Inter',sans-serif; letter-spacing:.12em; text-transform:uppercase; }
    .realm-cross.compact { min-width:520px; }
    .tier-cleared { padding:.6rem .8rem; color:#9fcf9a; background:rgba(70,119,83,.14); border:1px solid rgba(143,196,127,.35); border-radius:6px; font:600 .72rem 'Inter',sans-serif; }

    @media (max-width: 760px) {
        .block-container { padding-top: 2rem; }
        .league-crest { width: 64px; height: 64px; }
        .vampire-card { grid-template-columns: 76px 1fr; }
        .vampire-card img { width: 72px; height: 72px; }
        .roster-mark { grid-column: 1 / -1; border-left: 0; border-top: 1px solid #603140; padding: .8rem 0 0; }
        .rules-strip { grid-template-columns: repeat(2, 1fr); }
        .stTabs [data-baseweb="tab-list"] { gap: 1.4rem; }
        .monster-card:after { display: none; }
        .ability-line { padding-right: 0; }
        .lives { position: static; grid-column: 2; grid-row: 2; margin-top: .4rem; }
        .team-hero { grid-template-columns: 1fr; }
        .team-hero img { width: 100%; height: auto; aspect-ratio: 1; }
        .profile-grid { grid-template-columns: 1fr; }
        .scoreboard-grid { grid-template-columns: 1fr; }
        .score-card:after { display:none; }
        .league-board { height:auto; min-height:0; }
        .rank-tiles { height:auto; grid-template-rows:none; }
        .roster-row { grid-template-columns:52px 1fr 70px; }
        .roster-row > div:nth-child(4), .roster-row > div:nth-child(5) { display:none; }
        .summary-hero { grid-template-columns:1fr; }
        .board-row { grid-template-columns:34px minmax(0,1fr) 92px; gap:.45rem; }
        .board-stage, .board-week { display:none; }
        .rate-cards { grid-template-columns:repeat(2,minmax(0,1fr)); }
        .available-intro { align-items:start; flex-direction:column; }
        .pool-row { grid-template-columns:32px 1fr 62px; }
    }

    footer { visibility: hidden; }
    </style>
    """,
    unsafe_allow_html=True,
)


st.markdown(
    f"""<div class="masthead">
        <img class="league-crest" src="{LEAGUE_LOGO}" alt="The Vampire Hunt league crest">
        <div><div class="league-kicker">Fantasy Football League</div>
        <div class="league-title">The Vampire <span>Hunt</span></div>
        <div class="league-subtitle">Can you kill them all?</div></div>
    </div>""",
    unsafe_allow_html=True,
)
st.markdown('<div class="rule"></div>', unsafe_allow_html=True)

overview_tab, teams_tab, scoreboard_tab, realm_summary_tab, available_tab, about_tab = st.tabs(
    ["Overview", "Creatures", "Scoreboard", "Realm Summary", "Submit Lineup", "About"]
)

with overview_tab:
    # The Overview belongs to the selected Vampire's realm. Carry every
    # finalized battle through the start of the active week so the front-page
    # life counts update as soon as the previous NFL week goes final.
    overview_realm_state = realm_state_with_settled_active_matchups(active_week, active_vampire_name)
    overview_lives = overview_realm_state["remaining"]
    st.markdown(
        f"""<div class="vampire-card">
            <img src="{VAMPIRE_LOGO}" alt="The Vampire logo">
            <div>
                <div class="ability-name">You are the monster in the dark</div>
                <div class="creature-name"><span class="emoji">🧛</span>{escape(active_vampire_label)}</div>
                <div class="creature-rule">Hunt every creature. Your roster evolves whenever you take a life and claim a player from the fallen.</div>
            </div>
            <div class="roster-mark"><strong>STANDARD ROSTER</strong><br>2 QB · 6 RB · 6 WR<br>2 TE · 2 DST · 2 K</div>
        </div>""",
        unsafe_allow_html=True,
    )

    st.markdown('<div class="section-kicker">The covenant</div>', unsafe_allow_html=True)
    st.markdown('<div class="section-title">Twelve entered. One must feed.</div>', unsafe_allow_html=True)
    st.markdown(
        """<div class="lore">
            <p>Every eighteen years, when the season turns and the stadium lights burn against the early dark, twelve creatures answer the same invitation. Eleven arrive believing they have been summoned to compete. The twelfth arrives hungry. This year, that creature is you: The Vampire.</p>
            <p>Your prey is not found in crypts or moonlit forests, but in eleven rival realms bound to the same cursed season. Every week, you face all eleven creatures at once, while the league's best performances quietly determine who grows weaker and who survives another night.</p>
            <p>The rule of blood is simple: if your weekly score is higher, your opponent loses one life. Ties go against you—the Vampire must outscore the creature to claim the kill. Every creature begins with a different number of lives and a different supernatural advantage, so every matchup carries its own danger.</p>
            <p>Whenever you defeat an opponent and take a life, you may steal one player from one creature you beat that week. That victory unlocks your next weekly choice: once each week, you may select a fresh 20-player following from your roster, your stolen players, and any other eligible choices. The eleven creatures cannot change their rosters this way; only the Vampire hunts and adapts from week to week.</p>
            <p>You have twenty-two weeks, all the way to the Super Bowl, to extinguish all eleven bloodlines. Study each creature's curse, decide which battle to pick, and build the strongest possible following before the next kickoff. By the final whistle, either every realm has fallen to your hunger—or dawn finds the Vampire with no lives left to claim.</p>
            <p><strong>Hunt wisely, feed completely, and leave no realm alive.</strong></p>
        </div>""",
        unsafe_allow_html=True,
    )
    st.markdown(
        """<div class="rules-strip">
            <div class="rule-stat"><b>12</b><span>Creatures enter</span></div>
            <div class="rule-stat"><b>22</b><span>Weeks to hunt</span></div>
            <div class="rule-stat"><b>1 life</b><span>Lost when outscored</span></div>
            <div class="rule-stat"><b>1 follower</b><span>Stolen after a group of kills</span></div>
        </div>""",
        unsafe_allow_html=True,
    )

    st.markdown('<div class="section-kicker">The hunted</div>', unsafe_allow_html=True)
    st.markdown('<div class="section-title">Eleven creatures stand between you and dawn.</div>', unsafe_allow_html=True)
    st.markdown(
        '<div class="base-roster">Base roster · 2 QB · 6 RB · 6 WR · 2 TE · 2 DST · 2 K</div>',
        unsafe_allow_html=True,
    )

    for creature in CREATURES:
        lives_left = overview_lives.get(creature["name"], creature["lives"])
        hearts = life_diamonds(creature["lives"], lives_left)
        lives_label = "Defeated" if lives_left == 0 else f"{lives_left} {'life' if lives_left == 1 else 'lives'}"
        creature_logo = creature.get("logo", DEFAULT_LOGO)
        st.markdown(
            f"""<div class="monster-card {'defeated' if lives_left == 0 else ''}" data-sigil="{creature['emoji']}" style="--card-accent:{creature['accent']}">
                <div class="lives">{lives_label} <span class="life-pips" title="{lives_left} of {creature['lives']} lives remain">{hearts}</span></div>
                <img src="{creature_logo}" alt="{creature['name']} logo">
                <div><div class="creature-name"><span class="emoji">{creature['emoji']}</span>{escape(team_label(creature['name']))}</div>
                <div class="ability-line"><strong>{creature['ability']}</strong> — {creature['rule']}</div></div>
            </div>""",
            unsafe_allow_html=True,
        )

    if tier_two_unlocked:
        st.markdown('<div class="section-kicker">The second wave</div>', unsafe_allow_html=True)
        st.markdown('<div class="section-title">Three greater horrors answer the bloodshed.</div>', unsafe_allow_html=True)
        st.markdown(
            f'<div class="base-roster">Stage II · 30-player Fantrax rosters · Begins Week {active_tier_two_start}</div>',
            unsafe_allow_html=True,
        )
        st.markdown(
            """<div class="lore">
                <p>The first wave was never the whole covenant. Its dying cries carry beyond the walls and three older hunters answer: Melusine sings from black water, Cindermaw bars the road with three snarling heads, and Lucian follows the scent of stolen blood on your hands. Each arrives with thirty followers chosen from what remains—armies broad enough to punish every weakness the first eleven exposed. The hunt has changed. You are no longer stalking scattered prey; now the darkness has begun to hunt you back.</p>
            </div>""",
            unsafe_allow_html=True,
        )
        overview_tier_two_lives = tier_two_state_entering_week(active_week, active_vampire_name)["remaining"]
        for creature in TIER_TWO_CREATURES:
            lives_left = overview_tier_two_lives.get(creature["name"], creature["lives"])
            hearts = life_diamonds(creature["lives"], lives_left)
            lives_label = "Defeated" if lives_left == 0 else f"{lives_left} {'life' if lives_left == 1 else 'lives'}"
            st.markdown(
                f"""<div class="monster-card {'defeated' if lives_left == 0 else ''}" data-sigil="{creature['emoji']}" style="--card-accent:{creature['accent']}">
                    <div class="lives">{lives_label} <span class="life-pips" title="{lives_left} of {creature['lives']} lives remain">{hearts}</span></div>
                    <img src="{creature['logo']}" alt="{creature['name']} logo">
                    <div><div class="creature-name"><span class="emoji">{creature['emoji']}</span>{escape(team_label(creature['name']))}</div>
                    <div class="ability-line"><strong>{creature['ability']}</strong> — {creature['rule']}</div></div>
                </div>""",
                unsafe_allow_html=True,
            )

    if tier_three_unlocked:
        st.markdown('<div class="section-kicker">The summit</div>', unsafe_allow_html=True)
        st.markdown('<div class="section-title">The final opponent awakens.</div>', unsafe_allow_html=True)
        st.markdown(
            f'<div class="base-roster">Tier III · 50-player master roster · Begins Week {active_tier_three_start}</div>',
            unsafe_allow_html=True,
        )
        st.markdown(
            """<div class="lore">
                <p>If you survive the second wave, the invitation's true author finally steps from the high tower. Dracula has watched every theft, every fallen bloodline, and every follower gathered to your side—and at last he descends with fifty names bound to his will. Wound him once and he grows stronger; wound him twice and he assumes his final form. There is no deeper chamber beyond him. Take all three lives and the remaining nights belong to you. Fail, and every victory before his throne becomes only the story of how far you climbed before the king of monsters cast you down.</p>
            </div>""",
            unsafe_allow_html=True,
        )
        for creature in TIER_THREE_CREATURES:
            lives_left = creature_lives_entering_week(creature["name"], active_week, active_vampire_name)
            hearts = life_diamonds(creature["lives"], lives_left)
            lives_label = "Defeated" if lives_left == 0 else f"{lives_left} {'life' if lives_left == 1 else 'lives'}"
            st.markdown(
                f"""<div class="monster-card {'defeated' if lives_left == 0 else ''}" data-sigil="{creature['emoji']}" style="--card-accent:{creature['accent']}">
                    <div class="lives">{lives_label} <span class="life-pips" title="{lives_left} of {creature['lives']} lives remain">{hearts}</span></div>
                    <img src="{creature['logo']}" alt="{creature['name']} logo">
                    <div><div class="creature-name"><span class="emoji">{creature['emoji']}</span>{escape(team_label(creature['name']))}</div>
                    <div class="ability-line"><strong>{creature['ability']}</strong> — {creature['rule']}</div></div>
                </div>""",
                unsafe_allow_html=True,
            )

    if tier_four_unlocked:
        st.markdown('<div class="section-kicker">The reign</div>', unsafe_allow_html=True)
        st.markdown('<div class="section-title">The throne is yours.</div>', unsafe_allow_html=True)
        st.markdown(
            """<div class="lore">
                <p>Congratulations, Vampire. Dracula has fallen, his final life extinguished beneath your hand, and the land no longer answers to his throne—it answers to you. The gates stand open, every follower in every realm is yours to command, and no bloodline remains beyond your reach. For all the nights that remain, choose freely, build the most merciless following the realm has ever known, and turn every point you score into proof of your dominion. The hunt is over. Now the age of the Vampire begins.</p>
            </div>""",
            unsafe_allow_html=True,
        )
        st.markdown(
            f"""<div class="monster-card" data-sigil="🧛" style="--card-accent:{VAMPIRE_TEAM['accent']}">
                <div class="lives">∞ lives <span class="life-pips" title="Infinite lives">∞</span></div>
                <img src="{VAMPIRE_LOGO}" alt="{escape(active_vampire_label)} logo">
                <div><div class="creature-name"><span class="emoji">🧛</span>{escape(active_vampire_label)}</div>
                <div class="ability-line"><strong>The Eternal Reign</strong> — The throne is claimed. Every follower is yours to command, and every remaining score becomes tribute to your rule.</div></div>
            </div>""",
            unsafe_allow_html=True,
        )

with teams_tab:
    st.markdown('<div class="section-kicker">Creature dossiers</div>', unsafe_allow_html=True)
    st.markdown('<div class="section-title">Know what waits across the field.</div>', unsafe_allow_html=True)
    st.caption("Select a team to inspect its history, power, lives, and roster.")

    all_teams = [
        *ALL_TEAMS,
        *(TIER_TWO_CREATURES if tier_two_unlocked else []),
        *(TIER_THREE_CREATURES if tier_three_unlocked else []),
    ]
    team_names = [team["name"] for team in all_teams]
    selected_name = st.selectbox(
        "Choose a team",
        team_names,
        format_func=lambda name: f"{next(team['emoji'] for team in all_teams if team['name'] == name)}  {team_label(name)}",
    )
    selected_team = next(team for team in all_teams if team["name"] == selected_name)
    is_vampire = selected_name == active_vampire_name
    is_tier_two = selected_name in {team["name"] for team in TIER_TWO_CREATURES}
    is_tier_three = selected_name in {team["name"] for team in TIER_THREE_CREATURES}
    roster_weeks = (active_tier_three_weeks or TIER_THREE_WEEKS) if is_tier_three else (active_tier_two_weeks or TIER_TWO_WEEKS) if is_tier_two else list(range(1, SEASON_WEEKS + 1))
    tier_start_week = active_tier_three_start if is_tier_three else active_tier_two_start
    default_roster_week = max(tier_start_week, active_week) if (is_tier_two or is_tier_three) else active_week
    selected_week = st.select_slider(
        "Roster week",
        options=roster_weeks,
        value=min(SEASON_WEEKS, default_roster_week),
        format_func=week_label,
        help="Review the roster and life timeline for any week. Vampire rosters can change after each hunt.",
        key="tier_three_roster_week" if is_tier_three else "tier_two_roster_week" if is_tier_two else "creature_roster_week",
    )

    if is_tier_two or is_tier_three:
        roster_rows, roster_source = fantrax_roster_for_week(selected_week)
        roster_rows = enrich_roster_rows(roster_rows)
        roster_rows, player_score_source = add_fantrax_player_scores(roster_rows, selected_week)
        roster_rows = mark_stolen_creature_followers(roster_rows, selected_week)
        team_roster = [row for row in roster_rows if row.get("team") == selected_name]
        selected_realm_state = None
    else:
        roster_rows, roster_source = fantrax_roster_for_week(selected_week)
        roster_rows = enrich_roster_rows(roster_rows)
        roster_rows, player_score_source = add_fantrax_player_scores(roster_rows, selected_week)
        roster_rows = mark_stolen_creature_followers(roster_rows, selected_week)
        if is_vampire and selected_week in active_tier_two_weeks:
            roster_rows, _ = mark_siren_target(roster_rows, selected_week, active_vampire_name)
        team_roster = [row for row in roster_rows if row.get("team") == selected_name]
        selected_realm_state = (
            realm_state_with_settled_active_matchups(selected_week, active_vampire_name)
            if selected_week == active_week
            else realm_state_entering_week(selected_week, active_vampire_name)
        )
    if is_vampire:
        lives_display = "—"
    elif is_tier_two or is_tier_three:
        lives_display = str(creature_lives_entering_week(selected_name, min(selected_week, active_week), active_vampire_name))
    else:
        lives_display = str(selected_realm_state["remaining"].get(selected_name, selected_team["lives"]))
    condition_display = "HUNTING" if is_vampire else life_diamonds(selected_team["lives"], int(lives_display))

    previous_week = selected_week - 1
    if is_tier_three:
        previous_battle = finalized_tier_three_battle(previous_week, active_vampire_name)
    elif is_tier_two:
        previous_battle = finalized_tier_two_battle(previous_week, active_vampire_name)
    else:
        previous_battle = finalized_realm_battle(previous_week, active_vampire_name)
    previous_scores = previous_battle.get("scores", {}) if previous_battle else {}
    last_week_score = previous_scores.get(selected_name)
    last_week_display = f"{last_week_score:.2f}" if isinstance(last_week_score, (int, float)) else "—"
    if (is_tier_two or is_tier_three) and not isinstance(last_week_score, (int, float)):
        tier_label = "Tier III" if is_tier_three else "Tier II"
        tier_start = active_tier_three_start if is_tier_three else active_tier_two_start
        last_week_detail = f"{tier_label} begins in Week {tier_start}" if selected_week == tier_start else f"Awaiting {tier_label} results"
    elif isinstance(last_week_score, (int, float)):
        last_week_finish = 1 + sum(
            score > last_week_score
            for score in previous_scores.values()
            if isinstance(score, (int, float))
        )
        suffix = "th" if 10 <= last_week_finish % 100 <= 20 else {1: "st", 2: "nd", 3: "rd"}.get(last_week_finish % 10, "th")
        last_week_detail = f"Week {previous_week} · {last_week_finish}{suffix} finish"
    elif previous_week < 1:
        last_week_detail = "No prior week"
    else:
        last_week_detail = "Awaiting Fantrax score"
    position_order = {position: index for index, (position, _) in enumerate(BASE_ROSTER)}
    team_roster.sort(
        key=lambda row: (
            position_order.get(str(row.get("position", "")), 99),
            str(row.get("player", "")),
        )
    )
    roster_html_parts = []
    for index, row in enumerate(team_roster, start=1):
        stolen_badge = f'<span class="stolen-badge">Stolen after Week {row["stolen_week"]}</span>' if row.get("stolen") else ""
        projection = row.get("projection")
        siren_badge = (
            f'<span class="siren-badge">Siren target · {projection:.2f} projected</span>'
            if row.get("siren_target") and isinstance(projection, (int, float)) else ""
        )
        score_text = f'{row["score"]:.2f}' if isinstance(row.get("score"), (int, float)) else '—'
        roster_html_parts.append(
            f'''<div class="roster-row {'stolen-following' if row.get('stolen') else ''}">
                <div>{index}</div>
                <div class="player"><strong>{escape(str(row.get("player") or "Unknown follower"))}</strong>{stolen_badge}{siren_badge}</div>
                <div><span class="pos-pill">{escape(str(row.get("position") or "—"))}</span></div>
                <div>{escape(str(row.get("nfl_team") or "FA"))}</div>
                <div class="score">{score_text}</div>
            </div>'''
        )
    roster_rows_html = "".join(roster_html_parts)
    if not roster_rows_html:
        empty_title = "Awaiting the Tier III draft" if is_tier_three else "Awaiting the Tier II draft" if is_tier_two else "Roster unavailable"
        empty_detail = "This 50-player master roster will be attached after the Week 10 draft." if is_tier_three else "This 30-player master roster will be attached after the Week 6 draft." if is_tier_two else "The last Fantrax snapshot did not contain this team."
        roster_rows_html = f'<div class="roster-empty"><div><strong>{empty_title}</strong><br>{empty_detail}</div></div>'
    roster_note = "Stolen followers remain visible here but score 0 FPts in this realm." if any(row.get("stolen") for row in team_roster) else ""
    roster_table = f'''<div class="roster-header">
        <div><div class="dossier-label">The active ledger</div><h3>Week {selected_week} roster</h3></div>
    </div>
    <div class="roster-table">
        <div class="roster-row header"><div>#</div><div>Follower</div><div>Position</div><div>NFL team</div><div>Week score</div></div>
        {roster_rows_html}
    </div>
    <div class="roster-note">{roster_note}</div>'''

    # A deterministic season timeline keeps special-week markers stable between reruns.
    oracle_weeks = sorted(
        sorted(range(5, 16), key=lambda week: hashlib.sha256(f"oracle:{world_seed}:{week}".encode()).digest())[:3]
    )
    stolen_through_active_week = stolen_followers_before(active_week)
    timeline_weeks = (active_tier_three_weeks or TIER_THREE_WEEKS) if is_tier_three else (active_tier_two_weeks or TIER_TWO_WEEKS) if is_tier_two else list(range(1, SEASON_WEEKS + 1))
    # A creature's followers are everyone on its roster in any week shown, so
    # Second Wave creatures (a separate Fantrax league) are matched too, not
    # only the Week 1 First Wave snapshot.
    original_creature_roster = enrich_roster_rows(snapshot.get("rosters", {}).get("1", []))
    creature_followers = {
        player_match_key(row.get("player", ""))
        for row in original_creature_roster
        if row.get("team") == selected_name
    }
    for roster_week in [week for week in timeline_weeks if week <= active_week]:
        roster_rows_for_week, _ = fantrax_roster_for_week(roster_week)
        creature_followers.update(
            player_match_key(row.get("player", ""))
            for row in roster_rows_for_week
            if row.get("team") == selected_name
        )
    stolen_weeks = {
        claimed_week
        for follower, claimed_week in stolen_through_active_week.items()
        if follower in creature_followers and not is_vampire
    }
    timeline_bits = []
    current_live_snapshot = (
        live_realm_battle_snapshot(active_week, active_vampire_name)
        if not is_vampire and not is_tier_two and not is_tier_three
        else None
    )
    creature_eliminated = False
    for week in timeline_weeks:
        if creature_eliminated:
            break
        status, status_class, symbol = "Scheduled", "scheduled", "·"
        if is_vampire:
            battle = None
        elif is_tier_three:
            battle = finalized_tier_three_battle(week, active_vampire_name) if week <= active_week else None
        elif is_tier_two:
            battle = finalized_tier_two_battle(week, active_vampire_name) if week <= active_week else None
        else:
            battle = finalized_realm_battle(week, active_vampire_name) if week < active_week else None
        if (
            week == active_week
            and current_live_snapshot is not None
            and current_live_snapshot["settled"].get(selected_name, False)
        ):
            battle = current_live_snapshot["battle"]
        if battle is not None:
            outcome = battle["outcomes"].get(selected_name, "pending")
            hit_status = "A head severed; no life lost" if selected_name == "The Cerberus" else "Hydra took a hit; no life lost"
            status, status_class, symbol = {
                "survived": ("Survived", "survived", "✓"),
                "lost": ("Lost a life", "lost", "✕"),
                "hit": (hit_status, "danger", "⚠"),
                "pending": ("Score pending", "unknown", "?"),
            }[outcome]
            if outcome == "lost" and week in stolen_weeks:
                status, status_class, symbol = "Lost a life and follower stolen", "stolen", "☠"
            elif outcome == "hit" and week in stolen_weeks:
                # Cerberus pays tribute on every win, even one that only severs a head.
                status, status_class, symbol = f"{hit_status} · follower stolen", "stolen", "☠"
        elif week < active_week:
            status, status_class, symbol = "Result unavailable", "unknown", "?"
        elif week == active_week:
            status, status_class, symbol = "Current week in progress", "unknown", "?"
        if selected_name == "The Gambler" and battle is not None:
            gambler_outcome = seeded_pick(week, "gambler-flip", [12, -8], world_seed)
            status = f"{status} · Gambler {gambler_outcome:+d}"
            status_class = f"{status_class} gambler-positive" if gambler_outcome > 0 else f"{status_class} gambler-negative"
        if selected_name == "The Oracle" and battle is not None and week in oracle_weeks:
            status = f"Oracle +20 week · {status}"
            status_class = f"{status_class} oracle-bonus"
        timeline_bits.append(
            f'<span class="hunt-week-cell"><span class="hunt-week {status_class}" title="Week {week}: {status}" '
            f'aria-label="Week {week}: {status}">{symbol}</span><span class="hunt-week-number">{week}</span></span>'
        )
        if battle is not None and battle["remaining"].get(selected_name, 1) <= 0:
            creature_eliminated = True
    selected_display_name = team_label(selected_name)
    timeline_help = '''<span class="timeline-help" tabindex="0" aria-label="Timeline legend">?
        <span class="timeline-help-tip" role="tooltip"><b>✓ Green</b> — creature survived<br>
        <b>✕ Red</b> — creature lost a life<br>
        <b>☠ Pink</b> — life lost and a follower stolen<br>
        <b>⚠ Gold</b> — setup hit; no life lost yet<br>
        <b>? Gray</b> — current or unavailable result<br>
        <b>· Dark</b> — future scheduled week<br>
        Purple ring marks an Oracle +20 week. Underline/overline marks the Gambler's positive/negative draw.</span></span>'''
    timeline_html = f'''<div class="hunt-timeline"><div class="hunt-timeline-title">Season life timeline · {escape(selected_display_name)} {timeline_help}</div>
        <div class="hunt-weeks">{''.join(timeline_bits)}</div>
    </div>'''
    timeline_fragment = timeline_html if not is_vampire else '<div class="timeline-slot"></div>'

    st.markdown(
        f"""<div style="--team-accent:{selected_team['accent']}">
            <div class="team-hero" data-sigil="{selected_team['emoji']}">
                <img src="{selected_team['logo']}" alt="{selected_display_name} logo">
                <div>
                    <div class="dossier-label">Official creature dossier</div>
                    <div class="team-name">{selected_team['emoji']} {escape(selected_display_name)}</div>
                    <div class="team-power"><strong>{selected_team['ability']}</strong> — {selected_team['rule']}</div>
                    <div class="dossier-stats">
                        <div class="dossier-stat"><b>{condition_display}</b><span>Current condition</span></div>
                        <div class="dossier-stat"><b>{last_week_display}</b><span>Last week score · {last_week_detail}</span></div>
                    </div>
                    {timeline_fragment}
                </div>
            </div>
            <div class="profile-grid archive-full">
                <div class="profile-panel">
                    <div class="dossier-label">From the forbidden archive</div>
                    <h3>Origin &amp; legend</h3>
                <p>{TEAM_LORE.get(selected_name, TEAM_LORE["The Vampire"])}</p>
                </div>
            </div>
            {roster_table}
        </div>""",
        unsafe_allow_html=True,
    )
with scoreboard_tab:
    week_filter_col, live_score_col = st.columns([3, 2], vertical_alignment="bottom")
    with week_filter_col:
        scoreboard_week = st.selectbox(
            "Scoring week",
            list(range(1, SEASON_WEEKS + 1)),
            index=active_week - 1,
            format_func=week_label,
            key="scoreboard_week",
        )
    with live_score_col:
        if st.button(
            "↻  Check in on the battle",
            key="refresh_fantrax_scores",
            width="stretch",
            type="primary",
        ):
            refresh_live_weeks()
            st.session_state["fantrax_refresh_notice"] = True
            st.rerun()

    scoreboard_is_tier_three = scoreboard_week in active_tier_three_weeks
    scoreboard_is_tier_two = not scoreboard_is_tier_three and scoreboard_week in active_tier_two_weeks
    scoreboard_creatures = TIER_THREE_CREATURES if scoreboard_is_tier_three else TIER_TWO_CREATURES if scoreboard_is_tier_two else CREATURES
    scoreboard_teams = [VAMPIRE_TEAM, *scoreboard_creatures]
    scoreboard_roster_teams = [*ALL_TEAMS, *TIER_TWO_CREATURES, *TIER_THREE_CREATURES]

    if st.session_state.pop("fantrax_refresh_notice", False):
        st.success("Fantrax rosters and official player FPts refreshed; team scores are calculated here from players.", icon="✅")

    latest_completed_week = active_week - 1
    if latest_completed_week >= 1:
        latest_recorded_tribute = next(
            (
                str(row.get(active_vampire_name, "")).strip()
                for row in vampire_sheet_rows
                if str(row.get("Week", "")) == str(latest_completed_week)
                and str(row.get("Slot", "")).strip().lower() == "stolen"
                and str(row.get(active_vampire_name, "")).strip()
            ),
            "",
        )
        latest_tribute_key = f"tribute:{active_vampire_name}:{latest_completed_week}"
        if latest_recorded_tribute:
            st.success(f"Week {latest_completed_week} tribute selected: {latest_recorded_tribute}", icon="🩸")
        elif st.session_state.get(latest_tribute_key):
            st.success(
                f"Week {latest_completed_week} tribute sent: {st.session_state[latest_tribute_key]}. Waiting for the realm sheet to update.",
                icon="🩸",
            )
        elif (
            latest_completed_week in active_tier_three_weeks
            and creature_lives_entering_week("Dracula", latest_completed_week, active_vampire_name) <= 0
        ):
            pass  # Dracula was already dead that week, so there was no one to steal from.
        elif scoreboard_week != latest_completed_week:
            def open_latest_tribute() -> None:
                st.session_state["scoreboard_week"] = latest_completed_week

            st.warning(f"Week {latest_completed_week} tribute is still waiting.", icon="🩸")
            st.button(
                f"Choose Week {latest_completed_week} tribute",
                key=f"open_tribute_week_{latest_completed_week}",
                on_click=open_latest_tribute,
            )

    score_rosters, score_roster_source = fantrax_roster_for_week(scoreboard_week)
    score_rosters = enrich_roster_rows(score_rosters)
    score_rosters, score_player_source = add_fantrax_player_scores(score_rosters, scoreboard_week)
    score_rosters = mark_stolen_creature_followers(score_rosters, scoreboard_week)
    if scoreboard_is_tier_two:
        score_rosters, _ = mark_siren_target(score_rosters, scoreboard_week, active_vampire_name)
        score_rosters = add_weekly_projections(score_rosters, scoreboard_week)
    scores_revealed = scoreboard_week <= active_week
    try:
        week_games = nfl_week_games(nfl_season, scoreboard_week)
    except Exception:
        week_games = None

    rosters_by_team = {
        team["name"]: [row for row in score_rosters if row.get("team") == team["name"]]
        for team in scoreboard_roster_teams
    }
    lineups = {name: best_ball_lineup(rows) for name, rows in rosters_by_team.items()}
    scoreboard_siren_target = None
    scoreboard_stolen_keys = stolen_followers_before(scoreboard_week)
    if scoreboard_is_tier_two and rosters_by_team.get(active_vampire_name):
        # The Vampire keeps its full nine; the charm only feeds the Siren.
        scoreboard_siren_target = siren_target_for(rosters_by_team[active_vampire_name])
    # Fantrax team totals are intentionally ignored. Every score is rebuilt
    # from the nine best-ball starters' individual weekly player FPts.
    base_scores = {}
    if scores_revealed:
        for name, lineup in lineups.items():
            if name == active_vampire_name and not rosters_by_team.get(name):
                continue
            scored_players = [row.get("score") for row in lineup if isinstance(row.get("score"), (int, float))]
            base_scores[name] = sum(float(score) for score in scored_players)

    vampire_lineup = lineups[active_vampire_name]
    wizard_target = None
    wizard_replacement = None
    wizard_bonus = 0.0
    if vampire_lineup:
        wizard_target = seeded_pick(scoreboard_week, "wizard-hex", vampire_lineup, world_seed)
        wizard_replacement, wizard_bonus = wizard_hex_adjustment(
            rosters_by_team[active_vampire_name],
            vampire_lineup,
            wizard_target,
        )

    bonus_by_team = {team["name"]: 0.0 for team in scoreboard_roster_teams}
    bonus_notes = {team["name"]: "No weekly score bonus" for team in scoreboard_roster_teams}

    scoreboard_realm_state = (
        realm_state_with_settled_active_matchups(active_week, active_vampire_name)
        if scoreboard_week > active_week
        else realm_state_entering_week(scoreboard_week, active_vampire_name)
    )
    knight_lives = max(1, min(4, int(scoreboard_realm_state["remaining"].get("The Knight", 4))))
    bonus_by_team["The Knight"] = float((4 - knight_lives) * 5)
    bonus_notes["The Knight"] = f"Last Stand · {knight_lives} lives"

    gambler_bonus = float(seeded_pick(scoreboard_week, "gambler-flip", [12, -8], world_seed)) if scores_revealed else 0.0
    bonus_by_team["The Gambler"] = gambler_bonus
    bonus_notes["The Gambler"] = ("Fate's draw · +12" if gambler_bonus > 0 else "Fate's draw · −8") if scores_revealed else "Fate's draw · revealed at kickoff"

    hunter_bonus = scoreboard_realm_state["hunter_bonus"]
    bonus_by_team["The Hunter"] = hunter_bonus
    hunter_wins = int(hunter_bonus / 2)
    bonus_notes["The Hunter"] = f"Marked Prey · {hunter_wins} prior win{'s' if hunter_wins != 1 else ''} · +{hunter_bonus:.2f}"
    bonus_by_team["The Wizard"] = wizard_bonus
    if wizard_target:
        replacement_name = wizard_replacement.get("player", "no replacement") if wizard_replacement else "no replacement"
        bonus_notes["The Wizard"] = f"Hex · {wizard_target.get('player')} → {replacement_name}"
    else:
        bonus_notes["The Wizard"] = "Hex draw pending roster"
    bonus_notes["The Oracle"] = "Prophecy not selected"
    bonus_notes["The Hydra"] = "Two-week shield intact"
    bonus_notes["The Siren"] = "Fatal Chorus · target pending roster"
    bonus_notes["The Cerberus"] = "The Three Gates · all three heads intact"
    bonus_notes["The Werewolf"] = "The Turning · +3 per stolen starter"
    bonus_notes["Dracula"] = "The Final Form · 3 lives · +0"

    if scoreboard_is_tier_two:
        if scoreboard_siren_target is not None:
            charmed_points, replacement_cost = siren_chorus_bonus(
                rosters_by_team[active_vampire_name], scoreboard_siren_target
            )
            bonus_by_team["The Siren"] = charmed_points + replacement_cost if scores_revealed else 0.0
            bonus_notes["The Siren"] = (
                f"Fatal Chorus · {scoreboard_siren_target.get('player', 'charmed starter')} "
                f"{charmed_points:.2f} + {replacement_cost:.2f} replacement"
            )
        tier_two_state = tier_two_state_entering_week(scoreboard_week, active_vampire_name)
        cerberus_heads = max(0, min(2, int(tier_two_state["cerberus_streak"])))
        bonus_by_team["The Cerberus"] = float(cerberus_heads * 3)
        bonus_notes["The Cerberus"] = (
            f"The Three Gates · {cerberus_heads} head{'s' if cerberus_heads != 1 else ''} severed"
            if cerberus_heads else "The Three Gates · all three heads intact"
        )
        stolen_starters = stolen_starter_count(lineups.get(active_vampire_name, []), scoreboard_stolen_keys)
        bonus_by_team["The Werewolf"] = float(3 * stolen_starters)
        bonus_notes["The Werewolf"] = f"The Turning · {stolen_starters} stolen starter{'s' if stolen_starters != 1 else ''}"

    if scoreboard_is_tier_three:
        dracula_lives = creature_lives_entering_week("Dracula", scoreboard_week, active_vampire_name)
        if dracula_lives > 0:
            bonus_by_team["Dracula"] = dracula_bonus_for(dracula_lives)
            bonus_notes["Dracula"] = (
                f"The Final Form · {dracula_lives} {'life' if dracula_lives == 1 else 'lives'} · "
                f"+{dracula_bonus_for(dracula_lives):.0f}"
            )
        else:
            bonus_notes["Dracula"] = "Destroyed · power inactive"

    first_wave_team_names = {active_vampire_name} | {
        creature["name"]
        for creature in CREATURES
        if scoreboard_realm_state["remaining"].get(creature["name"], creature["lives"]) > 0
    }
    preliminary_totals = {
        name: float(score) + bonus_by_team.get(name, 0.0)
        for name, score in base_scores.items()
        if name in first_wave_team_names
    }
    juggernaut_base = base_scores.get("The Juggernaut")
    juggernaut_alive = scoreboard_realm_state["remaining"].get("The Juggernaut", 0) > 0
    if isinstance(juggernaut_base, (int, float)) and juggernaut_alive:
        teams_below = sum(
            1 for name, total in preliminary_totals.items()
            if name != "The Juggernaut" and total < float(juggernaut_base)
        )
        bonus_by_team["The Juggernaut"] = float(teams_below * 2)
        bonus_notes["The Juggernaut"] = f"Unstoppable Force · above {teams_below} teams"
    elif isinstance(juggernaut_base, (int, float)):
        bonus_notes["The Juggernaut"] = "Previously eliminated · power inactive"

    # Only the third straight win over Cerberus takes its life and a tribute.
    cerberus_final_gate = (
        scoreboard_is_tier_two
        and tier_two_state_entering_week(scoreboard_week, active_vampire_name)["cerberus_streak"] >= 2
    )

    adjusted_scores = {
        team["name"]: (
            float(base_scores[team["name"]]) + bonus_by_team[team["name"]]
            if team["name"] in base_scores else None
        )
        for team in scoreboard_roster_teams
    }

    game_by_team = {
        team_code(nfl_team): game
        for game in (week_games or [])
        for nfl_team in game["teams"]
    }

    def scoreboard_team_is_eliminated(team: dict) -> bool:
        """Return true only for creatures that entered the selected week already dead."""
        name = team["name"]
        if name == active_vampire_name:
            return False
        if name in LATER_TIER_NAMES:
            lives_before = creature_lives_entering_week(name, scoreboard_week, active_vampire_name)
        else:
            lives_before = scoreboard_realm_state["remaining"].get(name, team.get("lives") or 1)
        return lives_before <= 0

    def game_marker_html(nfl_team: str) -> str:
        code = team_code(nfl_team)
        if week_games is None or code in {"", "FA", "—"}:
            return ""
        label, status_class = game_marker(game_by_team.get(code))
        return f'<em class="game-marker {status_class}">{escape(label)}</em>'

    def lineup_html(team: dict, role: str, include_head: bool = True) -> str:
        display_name = active_vampire_label if team["name"] == active_vampire_name else team["name"]
        team_eliminated = scoreboard_team_is_eliminated(team)
        rows = lineups.get(team["name"], [])
        by_slot: dict[str, list[dict]] = {}
        for row in rows:
            by_slot.setdefault(row.get("slot", ""), []).append(row)
        rendered_rows = []
        used_by_slot: dict[str, int] = {}
        for slot in LINEUP_SLOTS:
            slot_index = used_by_slot.get(slot, 0)
            candidates = by_slot.get(slot, [])
            row = candidates[slot_index] if slot_index < len(candidates) else {}
            used_by_slot[slot] = slot_index + 1
            projection = row.get("projection")
            siren_badge = (
                f'<span class="siren-badge">Siren target · {projection:.2f} projected</span>'
                if row.get("siren_target") and isinstance(projection, (int, float)) else ""
            )
            if row.get("stolen"):
                original_name = escape(str(row.get("player") or "Unknown follower"))
                player_markup = f'<strong class="stolen-score-name">Stolen Player</strong>{siren_badge}<span class="stolen-origin">{original_name} · taken after Week {row["stolen_week"]}</span>'
            else:
                player_markup = f'<strong>{escape(str(row.get("player") or "Awaiting roster"))}</strong>{siren_badge}'
            nfl_team = escape(str(row.get("nfl_team") or "—"))
            score = row.get("score")
            score_text = f"{score:.2f}" if isinstance(score, (int, float)) else "—"
            display_slot = "FLX" if slot == "RWT FLEX" else slot
            rendered_rows.append(
                f'''<div class="lineup-row {'stolen-following' if row.get('stolen') else ''}"><div class="lineup-slot">{display_slot}</div>
                <div class="lineup-player">{player_markup}<span class="game-meta">{nfl_team} {'' if row.get('stolen') else game_marker_html(str(row.get('nfl_team') or ''))}</span></div>
                <div class="lineup-points">{score_text}</div></div>'''
            )
        bonus = bonus_by_team.get(team["name"], 0.0)
        bonus_text = f"{bonus:+.2f}" if bonus else "0.00"
        rendered_rows.append(
            f'''<div class="lineup-row bonus"><div class="lineup-slot">BONUS</div>
            <div class="lineup-player"><strong>{escape(bonus_notes.get(team['name'], 'No weekly score bonus'))}</strong></div>
            <div class="lineup-points">{bonus_text}</div></div>'''
        )
        total = adjusted_scores.get(team["name"])
        total_text = f"{total:.2f}" if isinstance(total, (int, float)) else "—"
        head_html = f'''<div class="score-card-head"><img src="{team['logo']}" alt="{display_name} logo">
            <div><span>{role} · Week {scoreboard_week}</span><h3>{team['emoji']} {display_name}</h3></div></div>''' if include_head else ""
        return f'''<div class="score-card {'vampire-side' if team['name'] == active_vampire_name else ''} {'previously-eliminated' if team_eliminated else ''}" data-sigil="{team['emoji']}" style="--score-accent:{team['accent']}">
            {head_html}<div class="lineup-list">{''.join(rendered_rows)}</div>
        </div>'''

    def bench_html(team: dict) -> str:
        starters = {row.get("player_id") for row in lineups.get(team["name"], [])}
        position_order = {position: index for index, (position, _) in enumerate(BASE_ROSTER)}
        bench = sorted(
            [row for row in rosters_by_team.get(team["name"], []) if row.get("stolen") or row.get("player_id") not in starters],
            key=lambda row: (
                position_order.get(row.get("position"), 99),
                -float(row["score"]) if isinstance(row.get("score"), (int, float)) else float("inf"),
                str(row.get("player", "")).casefold(),
            ),
        )
        bench_rows = []
        for row in bench:
            original_name = escape(str(row.get("player") or "Awaiting roster"))
            stolen_origin = f'<small class="stolen-origin">{original_name} · taken after Week {row["stolen_week"]}</small>' if row.get("stolen") else ""
            projection = row.get("projection")
            siren_badge = (
                f'<span class="siren-badge">Siren target · {projection:.2f} projected</span>'
                if row.get("siren_target") and isinstance(projection, (int, float)) else ""
            )
            display_name = "Stolen Player" if row.get("stolen") else original_name
            score_text = f'{row["score"]:.2f}' if isinstance(row.get("score"), (int, float)) else '—'
            bench_rows.append(
                f'''<div class="bench-row {'stolen-following' if row.get('stolen') else ''}"><span>{escape(str(row.get("position") or "—"))}</span>
                <strong class="{'stolen-score-name' if row.get('stolen') else ''}">{display_name}{siren_badge}{stolen_origin}<small class="bench-meta">{escape(str(row.get("nfl_team") or "—"))} {'' if row.get('stolen') else game_marker_html(str(row.get('nfl_team') or ''))}</small></strong><b>{score_text}</b></div>'''
            )
        rows = "".join(bench_rows)
        empty = "<div class='score-note'>No bench data available.</div>"
        return f'<div class="bench-list"><div class="bench-title">Bench · {len(bench)} players</div>{rows or empty}</div>'

    eliminated_by_team = {team["name"]: scoreboard_team_is_eliminated(team) for team in scoreboard_teams}
    ranked_teams = sorted(
        scoreboard_teams,
        key=lambda team: (
            adjusted_scores.get(team["name"]) if adjusted_scores.get(team["name"]) is not None else float("-inf"),
            0 if team["name"] != active_vampire_name else -1,
        ),
        reverse=True,
    )
    rank_rows = []
    vampire_rank = next((index for index, team in enumerate(ranked_teams, start=1) if team["name"] == active_vampire_name), len(ranked_teams) + 1)
    alive_rank = 0
    for order_index, team in enumerate(ranked_teams, start=1):
        team_eliminated = eliminated_by_team[team["name"]]
        if not team_eliminated:
            alive_rank += 1
        rank_display = "X" if team_eliminated else str(alive_rank)
        total = adjusted_scores.get(team["name"])
        total_text = f"{total:.2f}" if isinstance(total, (int, float)) else "—"
        bonus = bonus_by_team.get(team["name"], 0.0)
        detail = f"Bonus {bonus:+.2f}" if bonus else "No bonus"
        pending_html = ""
        if week_games is not None and rosters_by_team.get(team["name"]):
            remaining = followers_left(rosters_by_team[team["name"]], week_games)
            pending_html = (
                '<div class="rank-pending final" title="All follower games final" aria-label="All follower games final">F</div>'
                if remaining == 0 else
                f'<div class="rank-pending" title="{remaining} followers with an NFL game not final" aria-label="{remaining} followers with an NFL game not final">{remaining}</div>'
            )
        matchup_settled = matchup_is_settled(
            rosters_by_team.get(active_vampire_name, []),
            rosters_by_team.get(team["name"], []),
            week_games,
            team["name"],
            rosters_by_team,
        )
        if team["name"] in LATER_TIER_NAMES:
            lives_before = creature_lives_entering_week(team["name"], scoreboard_week, active_vampire_name)
        else:
            lives_before = scoreboard_realm_state["remaining"].get(team["name"], team.get("lives") or 0)
        vampire_total = adjusted_scores.get(active_vampire_name)
        vampire_won = (
            isinstance(vampire_total, (int, float))
            and isinstance(total, (int, float))
            and float(vampire_total) > float(total)
        )
        # Hydra's first win and Cerberus's first two straight wins only wound.
        hydra_first_hit = (
            (team["name"] == "The Hydra" and not scoreboard_realm_state["hydra_hit"])
            or (team["name"] == "The Cerberus" and not cerberus_final_gate)
        )
        if team["name"] == active_vampire_name:
            status_label, status_class = "", "hunter"
        elif lives_before <= 0:
            status_label, status_class = "Previously Eliminated", "unknown"
        elif week_one_preview and scoreboard_week == 1:
            status_label, status_class = {
                "survived": ("Survived", "safe"),
                "lost": ("Lost a life", "danger"),
                "hit": ("Took a hit", "danger"),
                "pending": ("Status pending", "unknown"),
            }[week_one_preview["outcomes"].get(team["name"], "pending")]
        elif not isinstance(total, (int, float)) or not isinstance(adjusted_scores.get(active_vampire_name), (int, float)):
            status_label, status_class = "Status pending", "unknown"
        elif matchup_settled and vampire_won:
            if hydra_first_hit:
                status_label, status_class = "Took a hit", "danger"
            elif lives_before == 1:
                status_label, status_class = "Eliminated", "danger"
            else:
                status_label, status_class = "Lost a life", "danger"
        elif matchup_settled:
            status_label, status_class = "Survived", "safe"
        elif vampire_won:
            if hydra_first_hit:
                status_label, status_class = "On pace to take a hit", "danger"
            elif lives_before == 1:
                status_label, status_class = "On pace to be eliminated", "danger"
            else:
                status_label, status_class = "On pace to lose a life", "danger"
        elif order_index < vampire_rank:
            status_label, status_class = "Safe", "safe"
        else:
            status_label, status_class = "Status pending", "unknown"
        status_html = f'<span class="rank-status {status_class}">{status_label}</span>' if status_label else ""
        # Keep each tile on one uninterrupted line. Indented multiline HTML can
        # be interpreted by Markdown as a code block when a conditional fragment
        # is empty, which previously exposed the Vampire tile's markup onscreen.
        rank_rows.append(
            f'<div class="rank-tile {"vampire-rank" if team["name"] == active_vampire_name else ""} {"previously-eliminated" if team_eliminated else ""}" style="--rank-accent:{team["accent"]}">'
            f'<div class="rank-number">{rank_display}</div>'
            f'<div class="rank-team"><strong>{team["emoji"]} {escape(team_label(team["name"]))}</strong>{status_html}<span>{detail}</span></div>'
            f'{pending_html}'
            f'<div class="rank-score">{total_text}</div>'
            '</div>'
        )
    main_board_class = "league-board compact" if (scoreboard_is_tier_two or scoreboard_is_tier_three) else "league-board"
    league_board = (
        f'<div class="{main_board_class}">'
        f'<div class="league-board-title">{week_label(scoreboard_week)} Scoreboard</div>'
        f'<div class="rank-tiles">{"".join(rank_rows)}</div>'
        '</div>'
    )

    def wave_scoreboard_html(teams: list[dict], title: str) -> str:
        eliminated_wave = {team["name"]: scoreboard_team_is_eliminated(team) for team in teams}
        ranked_wave = sorted(
            teams,
            key=lambda team: (
                not eliminated_wave[team["name"]],
                adjusted_scores.get(team["name"]) if adjusted_scores.get(team["name"]) is not None else float("-inf"),
            ),
            reverse=True,
        )
        wave_rows = []
        wave_alive_rank = 0
        for team in ranked_wave:
            total = adjusted_scores.get(team["name"])
            total_text = f"{total:.2f}" if isinstance(total, (int, float)) else "—"
            bonus = bonus_by_team.get(team["name"], 0.0)
            team_eliminated = eliminated_wave[team["name"]]
            if not team_eliminated:
                wave_alive_rank += 1
            rank_display = "X" if team_eliminated else str(wave_alive_rank)
            detail = "Previously Eliminated" if team_eliminated else f"Bonus {bonus:+.2f}" if bonus else "No bonus"
            wave_rows.append(
                f'<div class="rank-tile {"vampire-rank" if team["name"] == active_vampire_name else ""} {"previously-eliminated" if team_eliminated else ""}" style="--rank-accent:{team["accent"]}">'
                f'<div class="rank-number">{rank_display}</div>'
                f'<div class="rank-team"><strong>{team["emoji"]} {escape(team_label(team["name"]))}</strong><span>{detail}</span></div>'
                f'<div class="rank-score">{total_text}</div>'
                '</div>'
            )
        return (
            '<div class="league-board compact fun-board">'
            f'<div class="league-board-title">{escape(title)}</div>'
            f'<div class="rank-tiles">{"".join(wave_rows)}</div>'
            '</div>'
        )

    board_cols = st.columns([1.8, 1.8, 1.4], gap="medium")
    with board_cols[0]:
        with st.container(border=True):
            st.markdown(f'<div class="opponent-picker-title">Week {scoreboard_week}</div>', unsafe_allow_html=True)
            picker_cols = st.columns([.38, .62], gap="small")
            with picker_cols[0]:
                st.image(VAMPIRE_TEAM["logo"], width=96)
            with picker_cols[1]:
                st.markdown(f'<div style="padding-top:1.1rem;color:#f5e9e2;font:600 1.35rem Cormorant Garamond,serif;">{VAMPIRE_TEAM["emoji"]} {active_vampire_label}</div>', unsafe_allow_html=True)
        st.markdown(lineup_html(VAMPIRE_TEAM, "THE HUNTER", include_head=False), unsafe_allow_html=True)
        st.markdown(bench_html(VAMPIRE_TEAM), unsafe_allow_html=True)
    with board_cols[1]:
        opponent_key = "scoreboard_opponent_tier_three" if scoreboard_is_tier_three else "scoreboard_opponent_tier_two" if scoreboard_is_tier_two else "scoreboard_opponent"
        opponent_name = st.session_state.get(opponent_key, scoreboard_creatures[0]["name"])
        if opponent_name not in {team["name"] for team in scoreboard_creatures}:
            opponent_name = scoreboard_creatures[0]["name"]
        opponent_team = next(team for team in scoreboard_creatures if team["name"] == opponent_name)
        with st.container(border=True):
            st.markdown('<div class="opponent-picker-title">Choose your prey</div>', unsafe_allow_html=True)
            picker_cols = st.columns([.38, .62], gap="small")
            with picker_cols[0]:
                st.image(opponent_team["logo"], width=96)
            with picker_cols[1]:
                opponent_name = st.selectbox(
                    "Opponent",
                    [team["name"] for team in scoreboard_creatures],
                    format_func=lambda name: f"{next(team['emoji'] for team in scoreboard_creatures if team['name'] == name)}  {team_label(name)}",
                    key=opponent_key,
                    label_visibility="collapsed",
                )
        opponent_team = next(team for team in scoreboard_creatures if team["name"] == opponent_name)
        st.markdown(lineup_html(opponent_team, "THE HUNTED", include_head=False), unsafe_allow_html=True)
        st.markdown(bench_html(opponent_team), unsafe_allow_html=True)
    with board_cols[2]:
        st.markdown(league_board, unsafe_allow_html=True)
        if scoreboard_is_tier_three:
            st.markdown(wave_scoreboard_html([VAMPIRE_TEAM, *TIER_TWO_CREATURES], "Second Wave Scoreboard"), unsafe_allow_html=True)
        if scoreboard_is_tier_two or scoreboard_is_tier_three:
            st.markdown(wave_scoreboard_html([VAMPIRE_TEAM, *CREATURES], "First Wave Scoreboard"), unsafe_allow_html=True)

    # Keep the entire tribute interface hidden until the full NFL week is final.
    # Missing/incomplete NFL data must never unlock a claim.
    tribute_ready = games_are_final(week_games or [])
    if tribute_ready:
        st.divider()
        st.subheader("Claim your tribute")
    recorded_tribute = next(
        (
            str(row.get(active_vampire_name, "")).strip()
            for row in vampire_sheet_rows
            if str(row.get("Week", "")) == str(scoreboard_week)
            and str(row.get("Slot", "")).strip().lower() == "stolen"
            and str(row.get(active_vampire_name, "")).strip()
        ),
        "",
    )
    tribute_key = f"tribute:{active_vampire_name}:{scoreboard_week}"
    claim_lock = None
    if not tribute_ready:
        claim_lock = "pending"
    elif recorded_tribute:
        st.success(f"Week {scoreboard_week} tribute recorded: {recorded_tribute}")
        claim_lock = "recorded"
    elif st.session_state.get(tribute_key):
        st.success(f"Tribute sent: {st.session_state[tribute_key]}. It will appear here after the realm sheet is updated.")
        claim_lock = "sent"
    elif scoreboard_week > active_week:
        claim_lock = "This week has not begun."
    elif len(rosters_by_team.get(active_vampire_name, [])) != 20 and not is_playoff_week(scoreboard_week):
        claim_lock = "A complete 20-follower Vampire lineup is needed before claiming tribute."
    elif score_player_source != "live" or not lineup_is_playable(lineups.get(active_vampire_name, []), scoreboard_week):
        claim_lock = "Fantrax follower scores are unavailable. The claim stays locked until scores can be verified."

    if claim_lock and claim_lock not in {"recorded", "sent", "pending"}:
        st.info(claim_lock)
    elif not claim_lock:
        vampire_total = adjusted_scores.get(active_vampire_name)
        try:
            hydra_claimable = hydra_life_due_this_week(scoreboard_week, active_vampire_name)
        except Exception:
            hydra_claimable = False
        eligible_creatures = [
            creature for creature in scoreboard_creatures
            if isinstance(vampire_total, (int, float))
            and isinstance(adjusted_scores.get(creature["name"]), (int, float))
            and vampire_total > adjusted_scores[creature["name"]]
            and not scoreboard_team_is_eliminated(creature)
            and (len(lineups.get(creature["name"], [])) == 9 or creature in TIER_TWO_CREATURES and lineups.get(creature["name"]))
            and rosters_by_team.get(creature["name"])
            and (creature["name"] != "The Hydra" or hydra_claimable)
        ]
        if not eligible_creatures:
            st.info("No creature lost a life to this Vampire this week, so there is no tribute to claim.")
        else:
            if scoreboard_is_tier_three:
                st.caption("Dracula is the final opponent. Defeat him to take one of his three lives.")
            elif scoreboard_is_tier_two:
                st.caption("Choose from Tier II creatures you beat this week. Cerberus pays tribute on every win, even when it only loses a head.")
            else:
                st.caption("Choose from creatures that lost a life this week. A first hit on Hydra does not unlock its followers; the Guardian's top two scorers are protected.")
            claim_options = {}
            for creature in eligible_creatures:
                creature_name = creature["name"]
                following = rosters_by_team[creature_name]
                protected_indices = set()
                if creature_name == "The Guardian":
                    protected_indices = {
                        index for index, _ in sorted(
                            ((index, row) for index, row in enumerate(following) if not row.get("stolen")),
                            key=lambda indexed: _scored_first(indexed[1]),
                            reverse=True,
                        )[:2]
                    }
                for index, row in enumerate(following):
                    if row.get("stolen") or index in protected_indices or not row.get("player"):
                        continue
                    option_key = (creature_name, str(row.get("player_id") or row["player"]))
                    claim_options[option_key] = row
            choices = sorted(
                claim_options,
                key=lambda option: _scored_first(claim_options[option]),
                reverse=True,
            )

            def claim_option_label(option: tuple[str, str]) -> str:
                creature_name, _ = option
                row = claim_options[option]
                score = row.get("score")
                score_label = f"{score:.2f} FPts" if isinstance(score, (int, float)) else "— FPts"
                return f'{score_label} · {row["player"]} ({row.get("position", "—")} · {row.get("nfl_team", "—")}) · {team_label(creature_name)}'

            with st.form(f"tribute_form:{active_vampire_name}:{scoreboard_week}"):
                chosen_follower = st.selectbox(
                    "Follower to steal",
                    choices,
                    format_func=claim_option_label,
                ) if choices else None
                claim_submitted = st.form_submit_button("Steal this follower", type="primary", disabled=not choices)
            if claim_submitted and chosen_follower is not None:
                try:
                    creature_name = chosen_follower[0]
                    follower_name = str(claim_options[chosen_follower]["player"])
                    send_tribute_to_discord(active_vampire_name, scoreboard_week, creature_name, follower_name)
                    st.session_state[tribute_key] = follower_name
                    st.rerun()
                except Exception as exc:
                    st.error(f"Could not send this tribute to Discord, so nothing was recorded: {exc}")

with realm_summary_tab:
    realm_week = st.selectbox("Summary week", list(range(1, SEASON_WEEKS + 1)), index=active_week - 1, format_func=week_label, key="realm_summary_week")

    def new_realm_state() -> dict:
        return {
            "remaining": {creature["name"]: creature["lives"] for creature in CREATURES},
            "hydra_hit": False,
            "hunter_bonus": 0.0,
            "weeks": {},
            "settled": {},
            "tier_two_remaining": {creature["name"]: creature["lives"] for creature in TIER_TWO_CREATURES},
            "cerberus_streak": 0,
            "tier_two_weeks": {},
            "dracula_remaining": 3,
            "tier_three_weeks": {},
            # Season points: each fallen life banks a share of the Vampire's score.
            "streak_scores": {"The Hydra": [], "The Cerberus": []},
            "ledger": [],
            "weekly_points": {},
            "weekly_score": {},
            "stage_by_week": {},
        }

    def bank_life(state: dict, week: int, tier: int, creature_name: str, weeks_scores: list[tuple[int, float]]) -> None:
        """Bank one fallen life: its tier's share of every week it took to take it."""
        rate = SCORE_RATES[tier]
        basis = sum(float(score or 0.0) for _, score in weeks_scores)
        points = rate * basis
        state["ledger"].append({
            "week": week, "tier": tier, "creature": creature_name,
            "weeks": [w for w, _ in weeks_scores], "basis": basis, "rate": rate, "points": points,
        })
        state["weekly_points"][week] = state["weekly_points"].get(week, 0.0) + points

    def streak_life(state: dict, creature_name: str, outcome: str, week: int, score: float) -> list | None:
        """Hydra and Cerberus fall only to a streak; when they do, every streak week counts."""
        streak = state["streak_scores"][creature_name]
        if outcome == "hit":
            streak.append((week, score))
            return None
        state["streak_scores"][creature_name] = []
        return streak + [(week, score)] if outcome == "lost" else None

    realm_states = {name: new_realm_state() for name in vampire_sheet_teams}
    realm_snapshot = None
    selected_world_rosters = None
    week_final_by_week = {}
    prior_weeks_verified = True
    for battle_week in range(1, active_week + 1):
        if battle_week == scoreboard_week:
            weekly_games = week_games
        else:
            try:
                weekly_games = nfl_week_games(nfl_season, battle_week)
            except Exception:
                weekly_games = None
        week_is_final = games_are_final(weekly_games or []) and prior_weeks_verified
        week_final_by_week[battle_week] = week_is_final
        weekly_world_rosters = vampire_world_rosters(battle_week)
        if battle_week == realm_week:
            selected_world_rosters = weekly_world_rosters
        weekly_creatures, _ = fantrax_roster_for_week(battle_week)
        weekly_creatures = enrich_roster_rows(weekly_creatures)
        weekly_creatures, _ = add_fantrax_player_scores(weekly_creatures, battle_week)
        for world_name, state in realm_states.items():
            world_roster = weekly_world_rosters.get(world_name, [])
            world_roster, _ = add_fantrax_player_scores(world_roster, battle_week)
            creature_roster = mark_stolen_creature_followers(weekly_creatures, battle_week, world_name)
            in_tier_three = battle_week in tier_three_weeks_for(world_name)
            in_tier_two = not in_tier_three and battle_week in tier_two_weeks_for(world_name)

            if in_tier_three:
                if state["dracula_remaining"] <= 0:
                    # Dracula has fallen: any followers at all, and every point counts.
                    state["stage_by_week"][battle_week] = 4
                    vampire_lineup = best_ball_lineup(world_roster)
                    if lineup_is_playable(vampire_lineup, battle_week):
                        vampire_score = sum(float(row.get("score") or 0.0) for row in vampire_lineup)
                        state["weekly_score"][battle_week] = vampire_score
                        if week_is_final:
                            points = FREE_HUNT_RATE * vampire_score
                            state["ledger"].append({
                                "week": battle_week, "tier": 4, "creature": "Free hunt", "weeks": [battle_week],
                                "basis": vampire_score, "rate": FREE_HUNT_RATE, "points": points,
                            })
                            state["weekly_points"][battle_week] = points
                    continue
                state["stage_by_week"][battle_week] = 3
                dracula_roster = [row for row in creature_roster if row.get("team") == "Dracula"]
                battle = calculate_tier_three_battle(
                    battle_week, world_roster, dracula_roster, state["dracula_remaining"]
                )
                if battle is not None:
                    state["tier_three_weeks"][battle_week] = battle
                    state["weekly_score"][battle_week] = battle["scores"].get("The Vampire")
                    if week_is_final:
                        if battle["outcome"] == "lost":
                            bank_life(state, battle_week, 3, "Dracula", [(battle_week, battle["scores"].get("The Vampire"))])
                        state["dracula_remaining"] = battle["remaining"]
                continue

            if in_tier_two:
                state["stage_by_week"][battle_week] = 2
                projected_world_roster = add_weekly_projections(world_roster, battle_week)
                tier_two_rosters = {
                    creature["name"]: [row for row in creature_roster if row.get("team") == creature["name"]]
                    for creature in TIER_TWO_CREATURES
                }
                lives_before_battle = dict(state["tier_two_remaining"])
                battle = calculate_tier_two_battle(
                    battle_week,
                    projected_world_roster,
                    tier_two_rosters,
                    lives_before_battle,
                    state["cerberus_streak"],
                    stolen_followers_before(battle_week, world_name),
                )
                if battle is not None:
                    state["tier_two_weeks"][battle_week] = battle
                    vampire_score = battle["scores"].get("The Vampire")
                    state["weekly_score"][battle_week] = vampire_score
                    if week_is_final:
                        for creature in TIER_TWO_CREATURES:
                            name = creature["name"]
                            if lives_before_battle.get(name, 0) <= 0:
                                continue
                            outcome = battle["outcomes"].get(name, "survived")
                            if name == "The Cerberus":
                                streak = streak_life(state, name, outcome, battle_week, vampire_score)
                                if streak:
                                    bank_life(state, battle_week, 2, name, streak)
                            elif outcome == "lost":
                                bank_life(state, battle_week, 2, name, [(battle_week, vampire_score)])
                        state["tier_two_remaining"] = battle["remaining"]
                        state["cerberus_streak"] = battle["cerberus_streak"]
                elif week_is_final:
                    state["cerberus_streak"] = 0
                    state["streak_scores"]["The Cerberus"] = []
                continue

            state["stage_by_week"][battle_week] = 1
            lives_before_battle = dict(state["remaining"])
            battle = calculate_realm_battle(
                battle_week, world_name, world_roster, creature_roster,
                state["remaining"], state["hydra_hit"], state["hunter_bonus"],
            )
            if battle is not None:
                tier_one_rosters = {world_name: world_roster}
                tier_one_rosters.update({
                    creature["name"]: [row for row in creature_roster if row.get("team") == creature["name"]]
                    for creature in CREATURES
                })
                settled_matchups = {
                    creature["name"]: matchup_is_settled(
                        world_roster,
                        tier_one_rosters[creature["name"]],
                        weekly_games,
                        creature["name"],
                        tier_one_rosters,
                    )
                    for creature in CREATURES
                }
                state["settled"][battle_week] = settled_matchups
                finalized_names = {
                    creature["name"]
                    for creature in CREATURES
                    if week_is_final or settled_matchups.get(creature["name"], False)
                }
                vampire_score = battle["scores"].get(world_name)
                state["weekly_score"][battle_week] = vampire_score
                # A settled matchup means neither side can add points, so the
                # Vampire's score is final for that creature and its life can bank.
                for creature in CREATURES:
                    name = creature["name"]
                    if name not in finalized_names or lives_before_battle.get(name, 0) <= 0:
                        continue
                    outcome = battle["outcomes"].get(name, "survived")
                    if name == "The Hydra":
                        streak = streak_life(state, name, outcome, battle_week, vampire_score)
                        if streak:
                            bank_life(state, battle_week, 1, name, streak)
                    elif outcome == "lost":
                        bank_life(state, battle_week, 1, name, [(battle_week, vampire_score)])
                for creature_name in finalized_names:
                    state["remaining"][creature_name] = battle["remaining"][creature_name]
                if "The Hydra" in finalized_names:
                    state["hydra_hit"] = battle["hydra_hit"]
                if "The Hunter" in finalized_names:
                    state["hunter_bonus"] = battle["hunter_bonus"]
                state["weeks"][battle_week] = battle
            elif week_is_final:
                state["hydra_hit"] = False
                state["streak_scores"]["The Hydra"] = []
        prior_weeks_verified = week_is_final
        if battle_week == realm_week:
            realm_snapshot = copy.deepcopy(realm_states)
    view_states = realm_snapshot or realm_states
    if selected_world_rosters is None:
        selected_world_rosters = vampire_world_rosters(realm_week)
    selected_week_final = week_final_by_week.get(realm_week, False)

    # ---- Standings as of the selected week --------------------------------
    # Nobody sees what waits beyond the tier their own realm has reached.
    # (Reaching Dracula reveals the free hunt beyond him too.)
    viewer_reach = 4 if tier_three_unlocked else 2 if tier_two_unlocked else 1
    STAGE_LABELS = {1: "Tier I · The First Wave", 2: "Tier II · The Second Wave", 3: "Tier III · Dracula", 4: "Dracula slain"}
    STAGE_SHORT = {1: "Tier I", 2: "Tier II", 3: "Dracula", 4: "Dracula slain"}

    def points_through(state: dict, week: int) -> float:
        return sum(points for w, points in state["weekly_points"].items() if w <= week)

    def stage_at(state: dict, week: int) -> int:
        return max([stage for w, stage in state["stage_by_week"].items() if w <= week] or [1])

    def tier_points_through(state: dict, week: int) -> dict[int, float]:
        parts = {1: 0.0, 2: 0.0, 3: 0.0, 4: 0.0}
        for entry in state["ledger"]:
            if entry["week"] <= week:
                parts[entry["tier"]] += entry["points"]
        return parts

    def standings(week: int) -> list[str]:
        return sorted(
            vampire_sheet_teams,
            key=lambda name: (points_through(realm_states[name], week), stage_at(realm_states[name], week)),
            reverse=True,
        )

    order_now = standings(realm_week)
    order_before = standings(realm_week - 1) if realm_week > 1 else order_now
    leader_points = max((points_through(realm_states[name], realm_week) for name in order_now), default=0.0) or 1.0
    viewer_rank = order_now.index(active_vampire_name) + 1 if active_vampire_name in order_now else None
    viewer_points = points_through(realm_states.get(active_vampire_name, new_realm_state()), realm_week)
    viewer_stage = stage_at(realm_states.get(active_vampire_name, new_realm_state()), realm_week)
    week_points_viewer = realm_states.get(active_vampire_name, new_realm_state())["weekly_points"].get(realm_week, 0.0)

    status_note = "Final" if selected_week_final else ("Live · lives bank as each matchup settles" if realm_week == active_week else "In progress")
    st.markdown(
        f"<div class='summary-hero'>"
        f"<div><span class='summary-kicker'>The Hunt · Season standings · {week_label(realm_week)}</span>"
        f"<div class='summary-hero-title'>Realm Summary</div>"
        f"<p>Every fallen life banks a share of that week's score. The deeper the tier, the bigger the share — and once Dracula falls, every point you score is yours.</p></div>"
        f"<div class='summary-hero-stats'>"
        f"<div><span>Your rank</span><strong>{'#' + str(viewer_rank) if viewer_rank else '—'}<small> of {len(order_now)}</small></strong></div>"
        f"<div><span>Season points</span><strong>{viewer_points:,.1f}</strong></div>"
        f"<div><span>Banked Week {realm_week}</span><strong>+{week_points_viewer:,.1f}</strong></div>"
        f"<div><span>Your hunt</span><strong class='stage-text'>{STAGE_SHORT[viewer_stage]}</strong></div>"
        f"</div></div>",
        unsafe_allow_html=True,
    )

    # ---- Overall scoreboard -------------------------------------------------
    def lives_progress(state: dict, reach: int) -> str:
        tier_one_taken = sum(c["lives"] for c in CREATURES) - sum(state["remaining"].values())
        parts = [f"Tier I {tier_one_taken}/{sum(c['lives'] for c in CREATURES)}"]
        if reach >= 2 and stage_at(state, realm_week) >= 2:
            taken = sum(c["lives"] for c in TIER_TWO_CREATURES) - sum(state["tier_two_remaining"].values())
            parts.append(f"Tier II {taken}/{sum(c['lives'] for c in TIER_TWO_CREATURES)}")
        if reach >= 3 and stage_at(state, realm_week) >= 3:
            parts.append(f"Dracula {3 - int(state['dracula_remaining'])}/3")
        return " · ".join(parts)

    board_rows = []
    for rank, world_name in enumerate(order_now, start=1):
        full_state = realm_states[world_name]
        state_then = view_states[world_name]
        total = points_through(full_state, realm_week)
        stage = stage_at(full_state, realm_week)
        hidden = stage > viewer_reach and world_name != active_vampire_name
        parts = tier_points_through(full_state, realm_week)
        if hidden:
            # Points from tiers the viewer hasn't reached show as one sealed block.
            sealed = sum(value for tier, value in parts.items() if tier > viewer_reach)
            parts = {tier: (value if tier <= viewer_reach else 0.0) for tier, value in parts.items()}
            parts["sealed"] = sealed
        segments = "".join(
            f"<span class='seg seg-{tier}' style='width:{100 * value / leader_points:.2f}%' title='{label}: {value:,.1f}'></span>"
            for tier, label in ((1, "Tier I"), (2, "Tier II"), (3, "Dracula"), (4, "Free hunt"), ("sealed", "Beyond your reach"))
            for value in [parts.get(tier, 0.0)]
            if value > 0
        )
        moved = order_before.index(world_name) - (rank - 1) if world_name in order_before else 0
        move_html = (
            f"<span class='move up'>▲{moved}</span>" if moved > 0
            else f"<span class='move down'>▼{-moved}</span>" if moved < 0
            else "<span class='move same'>–</span>"
        )
        stage_html = (
            "<span class='stage-chip sealed'>🔒 Beyond your reach</span>" if hidden
            else f"<span class='stage-chip stage-{stage}'>{STAGE_SHORT[stage]}</span>"
        )
        this_week = full_state["weekly_points"].get(realm_week, 0.0)
        gap = "Leader" if rank == 1 else f"{points_through(realm_states[order_now[0]], realm_week) - total:,.1f} back"
        row_classes = " ".join(filter(None, [
            "active" if world_name == active_vampire_name else "",
            "champion" if stage == 4 and not hidden else "",
        ]))
        board_rows.append(
            f"<div class='board-row {row_classes}'>"
            f"<div class='board-rank'>{rank}{move_html}</div>"
            f"<div class='board-team'><strong>🧛 {escape(team_label(world_name))}</strong>"
            f"<small>{'You · ' if world_name == active_vampire_name else ''}{escape(lives_progress(state_then, viewer_reach if hidden else 3))}</small>"
            f"<div class='board-bar'>{segments}</div></div>"
            f"<div class='board-stage'>{stage_html}</div>"
            f"<div class='board-week'><span>Week {realm_week}</span>+{this_week:,.1f}</div>"
            f"<div class='board-total'>{total:,.1f}<small>{gap}</small></div>"
            "</div>"
        )
    legend_items = [("1", "Tier I"), ("2", "Tier II")]
    if viewer_reach >= 3:
        legend_items += [("3", "Dracula"), ("4", "Free hunt")]
    else:
        legend_items += [("sealed", "Beyond your reach")]
    legend = "".join(f"<span><i class='seg seg-{key}'></i>{label}</span>" for key, label in legend_items)
    st.markdown(
        "<div class='overall-board'>"
        f"<div class='board-head'><div class='summary-title'>Overall Scoreboard</div><span>{status_note}</span></div>"
        f"<div class='board-legend'>{legend}</div>"
        f"{''.join(board_rows)}"
        "</div>",
        unsafe_allow_html=True,
    )

    # ---- How points are earned ----------------------------------------------
    viewer_week_score = realm_states.get(active_vampire_name, new_realm_state())["weekly_score"].get(realm_week)
    example = viewer_week_score if isinstance(viewer_week_score, (int, float)) and viewer_week_score > 0 else None
    rate_cards = [
        ("Tier I life", "4%", "of that week's score", 1),
        ("Tier II life", "20%", "of that week's score", 2),
        ("Dracula life", "67%", "of that week's score", 3),
        ("After Dracula", "100%", "every week, any followers", 4),
    ]
    cards_html = ""
    for title, rate, detail, tier in rate_cards:
        if tier >= 3 and viewer_reach < 3:
            cards_html += "<div class='rate-card sealed'><span>🔒 Deeper tiers</span><strong>?</strong><small>Reach them to find out</small></div>"
            break
        worth = f"<em>= {example * (SCORE_RATES.get(tier, FREE_HUNT_RATE)):,.1f} at your Week {realm_week} score</em>" if example else ""
        cards_html += f"<div class='rate-card rate-{tier}'><span>{title}</span><strong>{rate}</strong><small>{detail}</small>{worth}</div>"
    st.markdown(
        "<div class='rates-wrap'><div class='rates-head'><div class='summary-title'>How points are earned</div>"
        "<p>Only fallen lives score; a week with no kill banks nothing. The Hydra and Cerberus fall only to a streak, so their lives bank the share of <b>every</b> week of that streak.</p></div>"
        f"<div class='rate-cards'>{cards_html}</div></div>",
        unsafe_allow_html=True,
    )

    # ---- This week across the realms -----------------------------------------
    week_cards = []
    for world_name in order_now:
        state = realm_states[world_name]
        stage = stage_at(state, realm_week)
        hidden = stage > viewer_reach and world_name != active_vampire_name
        entries = [entry for entry in state["ledger"] if entry["week"] == realm_week]
        lives_fallen = [entry for entry in entries if entry["tier"] in (1, 2, 3)]
        score = state["weekly_score"].get(realm_week)
        roster_count = len(selected_world_rosters.get(world_name, []))
        score_text = f"{score:,.2f}" if isinstance(score, (int, float)) else ("No lineup" if roster_count == 0 else "Awaiting lineup")
        stolen = next((str(row.get(world_name, "")).strip() for row in vampire_sheet_rows if str(row.get("Week", "")) == str(realm_week) and str(row.get("Slot", "")).strip().lower() == "stolen"), "") if selected_week_final else ""
        if hidden:
            kills_html = "<li class='sealed'>🔒 Hunting beyond your reach</li>"
        elif lives_fallen:
            kills_html = "".join(
                f"<li><b>{escape(team_label(entry['creature']))}</b> · {entry['rate'] * 100:.0f}%"
                f"{' × ' + str(len(entry['weeks'])) + ' weeks' if len(entry['weeks']) > 1 else ''}"
                f"<span>+{entry['points']:,.1f}</span></li>"
                for entry in lives_fallen
            )
        elif any(entry["tier"] == 4 for entry in entries):
            kills_html = "<li><b>Free hunt</b> · 100%<span>+" + f"{entries[0]['points']:,.1f}" + "</span></li>"
        else:
            kills_html = "<li class='none'>No life has fallen yet this week</li>" if not selected_week_final else "<li class='none'>No kill · nothing banked</li>"
        week_cards.append(
            f"<div class='week-card {'active' if world_name == active_vampire_name else ''}'>"
            f"<div class='week-card-head'><strong>🧛 {escape(team_label(world_name))}</strong>"
            f"<span>{'🔒' if hidden else STAGE_SHORT[stage]}</span></div>"
            f"<div class='week-card-score'><div><small>Week {realm_week} score</small>{score_text}</div>"
            f"<div><small>Banked</small>+{state['weekly_points'].get(realm_week, 0.0):,.1f}</div></div>"
            f"<ul>{kills_html}</ul>"
            f"<div class='week-card-foot'>Player stolen · <b>{escape(stolen or '—')}</b></div>"
            "</div>"
        )
    st.markdown(
        f"<div class='section-head'><div class='summary-title'>Week {realm_week} across the realms</div><span>{status_note}</span></div>"
        f"<div class='week-cards'>{''.join(week_cards)}</div>",
        unsafe_allow_html=True,
    )

    # ---- Season race chart ------------------------------------------------------
    import altair as alt
    import pandas as pd

    completed = [week for week in range(1, active_week + 1)]
    race_rows = []
    for world_name in vampire_sheet_teams:
        running = 0.0
        for week in completed:
            running += realm_states[world_name]["weekly_points"].get(week, 0.0)
            race_rows.append({"Week": week, "Vampire": team_label(world_name), "Season points": round(running, 1)})
    if race_rows:
        race = pd.DataFrame(race_rows)
        series_colors = ["#338ced", "#e76624", "#00a888", "#d28e05", "#e24d8b", "#0aac23", "#9887ef", "#eb6263"]
        domain = [team_label(name) for name in vampire_sheet_teams]
        color = alt.Color("Vampire:N", scale=alt.Scale(domain=domain, range=series_colors[: len(domain)]),
                          legend=alt.Legend(orient="top", title=None, labelColor="#cbbfba"))
        hover = alt.selection_point(fields=["Week"], nearest=True, on="pointerover", empty=False)
        base = alt.Chart(race).encode(
            x=alt.X("Week:Q", scale=alt.Scale(domain=[1, max(completed)]), axis=alt.Axis(tickMinStep=1, format="d", labelColor="#998e8b", titleColor="#998e8b", gridColor="#241d21")),
            y=alt.Y("Season points:Q", axis=alt.Axis(labelColor="#998e8b", titleColor="#998e8b", gridColor="#241d21")),
            color=color,
        )
        lines = base.mark_line(strokeWidth=2.2, interpolate="monotone")
        points = base.mark_circle(size=70).encode(
            opacity=alt.condition(hover, alt.value(1), alt.value(0)),
            tooltip=["Vampire:N", "Week:Q", alt.Tooltip("Season points:Q", format=",.1f")],
        ).add_params(hover)
        rule = alt.Chart(pd.DataFrame({"Week": [realm_week]})).mark_rule(color="#cf4058", strokeDash=[4, 4]).encode(x="Week:Q")
        chart = (lines + points + rule).properties(height=280, background="transparent").configure_view(strokeWidth=0)
        st.markdown("<div class='section-head'><div class='summary-title'>The season race</div><span>Season points after each week</span></div>", unsafe_allow_html=True)
        st.altair_chart(chart, use_container_width=True)

    # ---- Your points ledger -----------------------------------------------------
    viewer_ledger = [
        entry for entry in realm_states.get(active_vampire_name, new_realm_state())["ledger"] if entry["week"] <= realm_week
    ]
    with st.expander(f"Your points ledger · {len(viewer_ledger)} entries through Week {realm_week}", expanded=False):
        if viewer_ledger:
            st.dataframe(
                [
                    {
                        "Week": entry["week"],
                        "Tier": STAGE_SHORT[entry["tier"]] if entry["tier"] < 4 else "Free hunt",
                        "Life": team_label(entry["creature"]) if entry["tier"] < 4 else "—",
                        "Weeks counted": ", ".join(str(week) for week in entry["weeks"]),
                        "Score basis": round(entry["basis"], 2),
                        "Share": f"{entry['rate'] * 100:.0f}%",
                        "Points": round(entry["points"], 2),
                    }
                    for entry in sorted(viewer_ledger, key=lambda entry: (entry["week"], entry["tier"]), reverse=True)
                ],
                hide_index=True,
                width="stretch",
            )
        else:
            st.caption("No life has fallen yet.")

    # ---- The battlefields --------------------------------------------------------
    st.markdown(f"<div class='section-head'><div class='summary-title'>The battlefields · Week {realm_week}</div><span>Lives remaining after this week</span></div>", unsafe_allow_html=True)
    st.caption("Life diamonds update when that Vampire and creature are both out of players, even if other NFL games remain. Juggernaut waits until all twelve scores and bonuses are locked.")
    header_cells = "".join(f"<th><img src='{creature['logo']}' alt='' /><span>{escape(team_label(creature['name']))}</span></th>" for creature in CREATURES)
    body_rows = []
    tier_one_realms = [
        name for name in vampire_sheet_teams
        if realm_states[name]["stage_by_week"].get(realm_week, 1) == 1
    ]
    for world_name in tier_one_realms:
        state = view_states[world_name]
        tier_one_victorious = all(
            state["remaining"].get(creature["name"], creature["lives"]) == 0
            for creature in CREATURES
        )
        battle = state["weeks"].get(realm_week)
        score = battle["scores"].get(world_name) if battle else None
        cells = ""
        for creature in CREATURES:
            starting = creature["lives"]
            remaining = state["remaining"][creature["name"]]
            matchup_settled = selected_week_final or state["settled"].get(realm_week, {}).get(creature["name"], False)
            outcome = battle["outcomes"].get(creature["name"], "pending") if battle and matchup_settled else "pending"
            result_text, result_class = {
                "lost": ("BEAT", "beat"),
                "hit": ("HIT", "hit"),
                "survived": ("SAFE", "safe"),
                "pending": ("—", "pending"),
            }[outcome]
            if outcome == "lost" and remaining == 0:
                result_text, result_class = "DEFEATED", "beat"
            if battle and not matchup_settled:
                result_text, result_class = "LIVE", "live"
            cells += f"<td class='life-diamonds' title='Week {realm_week}: {result_text.lower()} · {remaining} of {starting} lives remaining'>{life_diamonds(starting, remaining)}<small class='{result_class}'>{result_text}</small></td>"
        roster_count = len(selected_world_rosters.get(world_name, []))
        score_text = f"{score:.2f}" if isinstance(score, (int, float)) else ("No lineup" if roster_count == 0 else "Lineup incomplete" if roster_count < 20 else "Scheduled")
        if score == 0:
            score_text += "<small>No FPts yet</small>"
        elif isinstance(score, (int, float)) and not selected_week_final:
            score_text += "<small>Live score</small>"
        if tier_one_victorious:
            score_text = "<span class='victory-label'>Victorious</span>"
        row_classes = " ".join(filter(None, [
            "active" if world_name == active_vampire_name else "",
            "victorious" if tier_one_victorious else "",
        ]))
        body_rows.append(f"<tr class='{row_classes}'><th>🧛 {escape(team_label(world_name))}<small>{'You' if world_name == active_vampire_name else 'Universe'}</small></th><td class='realm-score'>{score_text}</td>{cells}</tr>")
    if not tier_one_realms:
        st.markdown(f"<div class='tier-label'>{STAGE_LABELS[1]}</div><div class='tier-cleared'>Every realm has cleared the First Wave.</div>", unsafe_allow_html=True)
    else:
        st.markdown(f"<div class='tier-label'>{STAGE_LABELS[1]}</div><div class='realm-cross-wrap'><table class='realm-cross'><thead><tr><th>Vampire</th><th>Week {realm_week}</th>{header_cells}</tr></thead><tbody>{''.join(body_rows)}</tbody></table></div>", unsafe_allow_html=True)

    # A tier's table appears only once the viewer's own realm has reached that
    # tier, so nobody sees what waits beyond the stage they're still fighting.
    tier_two_realms = [name for name in vampire_sheet_teams if realm_week in tier_two_weeks_for(name)] if tier_two_unlocked else []
    if tier_two_realms:
        tier_two_headers = "".join(
            f"<th><img src='{creature['logo']}' alt='' /><span>{escape(team_label(creature['name']))}</span></th>"
            for creature in TIER_TWO_CREATURES
        )
        tier_two_rows = []
        for world_name in tier_two_realms:
            state = view_states[world_name]
            tier_two_battle = state["tier_two_weeks"].get(realm_week)
            creature_cells = ""
            for creature in TIER_TWO_CREATURES:
                remaining = state["tier_two_remaining"].get(creature["name"], creature["lives"])
                outcome = tier_two_battle["outcomes"].get(creature["name"], "pending") if tier_two_battle and selected_week_final else "pending"
                result_text, result_class = {
                    "lost": ("BEAT", "beat"),
                    "hit": ("HIT", "hit"),
                    "survived": ("SAFE", "safe"),
                    "pending": ("LIVE", "live") if tier_two_battle else ("SCHEDULED", "pending"),
                }[outcome]
                if outcome == "lost" and remaining == 0:
                    result_text = "DEFEATED"
                creature_cells += (
                    f"<td class='life-diamonds' title='{remaining} of {creature['lives']} lives remaining'>"
                    f"{life_diamonds(creature['lives'], remaining)}<small class='{result_class}'>{result_text}</small></td>"
                )
            vampire_score = tier_two_battle["scores"].get("The Vampire") if tier_two_battle else None
            score_text = f"{vampire_score:.2f}" if isinstance(vampire_score, (int, float)) else "Awaiting lineup"
            tier_two_rows.append(
                f"<tr class='{'active' if world_name == active_vampire_name else ''}'><th>🧛 {escape(team_label(world_name))}"
                f"<small>{'You' if world_name == active_vampire_name else 'Universe'}</small></th>"
                f"<td class='realm-score'>{score_text}</td>{creature_cells}</tr>"
            )
        st.markdown(
            f"<div class='tier-label'>{STAGE_LABELS[2]}</div>"
            f"<div class='realm-cross-wrap'><table class='realm-cross compact'><thead><tr><th>Vampire</th>"
            f"<th>Week {realm_week}</th>{tier_two_headers}</tr></thead><tbody>{''.join(tier_two_rows)}</tbody></table></div>",
            unsafe_allow_html=True,
        )

    tier_three_realms = [name for name in vampire_sheet_teams if realm_week in tier_three_weeks_for(name)] if tier_three_unlocked else []
    if tier_three_realms:
        tier_three_headers = "".join(
            f"<th><img src='{creature['logo']}' alt='' /><span>{escape(team_label(creature['name']))}</span></th>"
            for creature in TIER_THREE_CREATURES
        )
        tier_three_rows = []
        for world_name in tier_three_realms:
            state = view_states[world_name]
            tier_three_battle = state["tier_three_weeks"].get(realm_week)
            remaining = int(state["dracula_remaining"])
            dracula = TIER_THREE_CREATURES[0]
            outcome = tier_three_battle["outcome"] if tier_three_battle and selected_week_final else "pending"
            result_text, result_class = {
                "lost": ("BEAT", "beat"),
                "survived": ("SAFE", "safe"),
                "pending": ("LIVE", "live") if tier_three_battle else ("SCHEDULED", "pending"),
            }[outcome]
            if remaining == 0 and (outcome == "lost" or tier_three_battle is None):
                # The killing blow, or a later free-hunt week after he fell.
                result_text, result_class = "DEFEATED", "beat"
            creature_cells = (
                f"<td class='life-diamonds' title='{remaining} of {dracula['lives']} lives remaining'>"
                f"{life_diamonds(dracula['lives'], remaining)}<small class='{result_class}'>{result_text}</small></td>"
            )
            vampire_score = tier_three_battle["scores"].get("The Vampire") if tier_three_battle else state["weekly_score"].get(realm_week)
            score_text = f"{vampire_score:.2f}" if isinstance(vampire_score, (int, float)) else "Awaiting lineup"
            tier_three_rows.append(
                f"<tr class='{'active' if world_name == active_vampire_name else ''}'><th>🧛 {escape(team_label(world_name))}"
                f"<small>{'You' if world_name == active_vampire_name else 'Universe'}</small></th>"
                f"<td class='realm-score'>{score_text}</td>{creature_cells}</tr>"
            )
        st.markdown(
            f"<div class='tier-label'>{STAGE_LABELS[3]}</div>"
            f"<div class='realm-cross-wrap'><table class='realm-cross compact'><thead><tr><th>Vampire</th>"
            f"<th>Week {realm_week}</th>{tier_three_headers}</tr></thead><tbody>{''.join(tier_three_rows)}</tbody></table></div>",
            unsafe_allow_html=True,
        )

with available_tab:
    available_week = active_week
    # The pool excludes only the followers of the creatures in this realm's
    # current tier; tribute stolen in earlier tiers carries over (🩸).
    available_stage_three = available_week in active_tier_three_weeks
    available_stage_two = not available_stage_three and available_week in active_tier_two_weeks
    available_creatures = (
        TIER_THREE_CREATURES if available_stage_three
        else TIER_TWO_CREATURES if available_stage_two
        else CREATURES
    )
    # Dracula is dead: every follower in the NFL is fair game until the season ends.
    available_free_hunt = (
        available_stage_three
        and creature_lives_entering_week("Dracula", available_week, active_vampire_name) <= 0
    )
    if available_free_hunt:
        available_creatures = []
    available_roster_size = next(
        (creature["roster_size"] for creature in available_creatures if creature.get("roster_size")),
        20,
    )
    if available_free_hunt:
        available_blurb = (
            f"Dracula has fallen to {escape(active_vampire_label)}, so there are no restrictions left: choose any follower in the NFL. "
            "Every point you score counts in full."
        )
    elif available_stage_three:
        available_blurb = (
            f"Tier III pool for {escape(active_vampire_label)}: any follower who is not sworn to Dracula's 50-player court. "
            "Stage I and Stage II rosters no longer matter, and every follower you have stolen stays available, listed by this week's ranking and marked 🩸."
        )
    elif available_stage_two:
        available_blurb = (
            f"Stage II pool for {escape(active_vampire_label)}: followers who are not on the Siren, Cerberus, or Werewolf rosters. "
            "Stage I rosters no longer matter, and every follower you have stolen stays available, listed by this week's ranking and marked 🩸."
        )
    else:
        available_blurb = (
            "Choose your followers: a complete 20-follower roster from the highest-ranked followers who are not owned by any of the eleven creatures. "
            "Current Vampire followers remain available to owners entering a new version of the hunt."
        )
    st.markdown(
        f'''<div class="available-intro">
            <div><h2>Choose Your Followers</h2>
            <p>{available_blurb}</p></div>
            <div class="available-week">{week_label(available_week)} · Recommendations</div>
        </div>''',
        unsafe_allow_html=True,
    )

    available_rosters, _ = fantrax_roster_for_week(available_week)
    available_rosters = mark_stolen_creature_followers(available_rosters, available_week)
    opponent_rows = [row for row in available_rosters if row.get("team") != active_vampire_name]
    creature_roster_members = {creature["name"]: set() for creature in available_creatures}
    for row in opponent_rows:
        team_name = row.get("team")
        if team_name in creature_roster_members:
            follower_id = str(row.get("player_id") or player_match_key(row.get("player", "")))
            if follower_id:
                creature_roster_members[team_name].add(follower_id)
    changed_rosters = [
        f"{team_label(name)} ({len(members)} followers)"
        for name, members in creature_roster_members.items()
        if members and len(members) != available_roster_size
    ]
    if changed_rosters:
        st.warning(
            "Creature roster alert: " + ", ".join(changed_rosters)
            + f". Each creature should have {available_roster_size} followers; check these rosters before choosing your lineup.",
            icon="⚠️",
        )
    missing_rosters = [team_label(name) for name, members in creature_roster_members.items() if not members]
    if missing_rosters:
        st.warning(
            "Could not verify the roster for " + ", ".join(missing_rosters)
            + ". Recommendations may include followers who are already taken.",
            icon="⚠️",
        )
    creature_names_in_stage = set(creature_roster_members)
    # Tribute claimed in any earlier week is the owner's to use, even if a
    # creature in this tier also rosters that follower.
    stolen_claims = {player_match_key(name): week for name, week in claimed_followers_for_owner(active_vampire_name)}
    still_owned_opponents = [
        row for row in opponent_rows
        if row.get("team") in creature_names_in_stage and not row.get("stolen")
        and player_match_key(row.get("player", "")) not in stolen_claims
    ]
    opponent_ids = {str(row.get("player_id", "")) for row in still_owned_opponents}
    opponent_names = {player_match_key(row.get("player", "")) for row in still_owned_opponents}
    opponent_dst_teams = {
        nfl_team_match_key(row.get("nfl_team", ""))
        for row in still_owned_opponents if row.get("position") == "DST"
    }
    # FantasyPros posts a new week's rankings position by position (QB/K/DST
    # often days before RB/WR/TE), so each position uses the latest week that
    # has rankings for it. The lineup page is never left with an empty position.
    # In the playoffs keep looking back to Week 16, in case a round is never ranked.
    oldest_rankings_week = min(max(1, available_week - 2), 16)
    player_pool = []
    fallback_weeks: dict[str, int] = {}
    rankings_by_week: dict[int, list[dict]] = {}
    for position in ("QB", "RB", "WR", "TE", "K", "DST"):
        for rankings_week in range(available_week, oldest_rankings_week - 1, -1):
            if rankings_week not in rankings_by_week:
                try:
                    rankings_by_week[rankings_week] = fantasypros_weekly_rankings(rankings_week)
                except Exception:
                    rankings_by_week[rankings_week] = []
            position_rows = [row for row in rankings_by_week[rankings_week] if row.get("position") == position]
            if position_rows:
                player_pool.extend(position_rows)
                if rankings_week != available_week:
                    fallback_weeks[position] = rankings_week
                break
    if player_pool and fallback_weeks:
        fallback_text = ", ".join(f"{position} (Week {week})" for position, week in fallback_weeks.items())
        st.caption(f"Week {available_week} rankings are not fully posted yet; ordering uses the latest published week for {fallback_text}.")
    player_pool = [
        row for row in player_pool
        if str(row.get("player_id", "")) not in opponent_ids
        and player_match_key(row.get("player", "")) not in opponent_names
        and not (row.get("position") == "DST" and nfl_team_match_key(row.get("nfl_team", "")) in opponent_dst_teams)
    ]
    player_pool = complete_defense_recommendations(player_pool, opponent_dst_teams)
    stolen_defenses = {defense_match_key(name) for name, _ in claimed_followers_for_owner(active_vampire_name)}
    # Stolen followers sit at their normal ranking, marked 🩸. One who is hurt
    # or on bye has no ranking this week, so isn't recommended.
    player_pool = [
        {**row, "carried_over": True}
        if player_match_key(row.get("player", "")) in stolen_claims
        or (row.get("position") == "DST" and defense_match_key(row.get("player", "")) in stolen_defenses)
        else row
        for row in player_pool
    ]
    if is_playoff_week(available_week):
        try:
            playing = {team_code(team) for game in nfl_week_games(nfl_season, available_week) for team in game["teams"]}
        except Exception:
            playing = set()
        if playing:
            player_pool = [row for row in player_pool if team_code(row.get("nfl_team", "")) in playing]
        else:
            st.caption("This round's matchups aren't set yet, so the list may include followers whose teams won't play.")
    pool_settings = {
        "QB": (8, 2, "#b94a5e"),
        "TE": (8, 2, "#349b8d"),
        "RB": (20, 6, "#d2783d"),
        "WR": (20, 6, "#8b70d1"),
        "K": (10, 2, "#c89b43"),
        "DST": (10, 2, "#4d88b7"),
    }

    if not player_pool:
        st.info("Recommendations are temporarily unavailable. Refresh the page in a moment.")
    else:
        position_options = {}
        position_lookup = {}
        for position, (player_count, _, _) in pool_settings.items():
            rows = sorted(
                [row for row in player_pool if row.get("position") == position],
                key=lambda row: int(row.get("rank", 9999)),
            )[:player_count]
            position_options[position] = [
                f'''{"🩸 " if row.get("carried_over") else ""}{row.get("player", "—")} — {row.get("nfl_team", "FA")}''' for row in rows
            ]
            position_lookup[position] = dict(zip(position_options[position], rows))

        selected_by_position = {}
        other_by_position = {}
        with st.form("new_vampire_lineup"):
            existing_owner = st.selectbox(
                "Existing owner",
                vampire_sheet_teams,
                index=vampire_sheet_teams.index(active_vampire_name) if active_vampire_name in vampire_sheet_teams else 0,
                key="submission_vampire_team_name",
            )
            new_owner_name = st.text_input(
                "New owner name (if you aren't listed above)",
                max_chars=40,
                placeholder="Enter your name to join the hunt",
                help="A name entered here will be used for this lineup instead of the existing-owner selection.",
            )
            for left_position, right_position in (("QB", "TE"), ("RB", "WR"), ("K", "DST")):
                pair_columns = st.columns(2)
                for column, position in zip(pair_columns, (left_position, right_position)):
                    player_count, select_count, accent = pool_settings[position]
                    rows = [position_lookup[position][option] for option in position_options[position]]
                    table_rows = "".join(
                        f'''<div class="pool-row">
                            <div class="pool-rank">{rank:02d}</div>
                            <div class="pool-player">{"🩸 " if row.get("carried_over") else ""}{escape(str(row.get("player") or "—"))}</div>
                            <div class="pool-team">{escape(str(row.get("nfl_team") or "FA"))}</div>
                        </div>'''
                        for rank, row in enumerate(rows, 1)
                    )
                    with column:
                        pool_html = (
                            f'<div class="pool-section" style="--pool-accent:{accent}">'
                            f'<div class="pool-heading"><strong>{position}</strong>'
                            f'<span>Select {select_count} followers · Top {player_count}</span></div>'
                            '<div class="pool-row header"><div>#</div><div>Follower</div><div>NFL</div></div>'
                            f'{table_rows}'
                            '</div>'
                        )
                        st.markdown(
                            pool_html,
                            unsafe_allow_html=True,
                        )
                        selected_by_position[position] = st.multiselect(
                            f"Select {select_count} {position}",
                            position_options[position],
                            max_selections=select_count,
                            key=f"available_{position.lower()}_selections",
                            placeholder=f"Choose up to {select_count}",
                        )
                        other_by_position[position] = st.text_input(
                            f"Other {position}",
                            key=f"available_{position.lower()}_other",
                            placeholder="Type another follower; separate multiple names with commas",
                        )
            submitted = st.form_submit_button("Submit Lineup", type="primary", width="stretch")

        if submitted:
            team_name = new_owner_name.strip() or existing_owner
            lineup = {}
            errors = []
            for position, (_, required, _) in pool_settings.items():
                selected_players = [
                    {
                        "player": position_lookup[position][option].get("player"),
                        "nfl_team": position_lookup[position][option].get("nfl_team"),
                    }
                    for option in selected_by_position[position]
                ]
                other_players = [
                    {"player": name.strip(), "nfl_team": "Other"}
                    for name in other_by_position[position].split(",")
                    if name.strip()
                ]
                lineup[position] = [*selected_players, *other_players]
                chosen_count = len(lineup[position])
                # Late in the playoffs a position can run out of followers, so a
                # short lineup is allowed there; an empty slot scores 0.
                if chosen_count > required or (chosen_count < required and not is_playoff_week(available_week)):
                    errors.append(f"{position}: select {required} total")
            if not any(lineup.values()):
                errors.append("choose at least one follower")
            if errors:
                st.error("Lineup incomplete — " + " · ".join(errors))
            else:
                submission = {
                    "team_name": team_name.strip(),
                    "week": available_week,
                    "lineup": lineup,
                }
                st.session_state["submitted_vampire_lineup"] = submission
                try:
                    send_lineup_to_discord(submission)
                except Exception as exc:
                    st.error(f"The lineup is complete, but Discord could not receive it: {exc}")
                else:
                    st.success(f"{team_name.strip()} is ready for the hunt. The {sum(map(len, lineup.values()))}-follower roster was sent to Discord.")

        saved_submission = st.session_state.get("submitted_vampire_lineup")
        if saved_submission and saved_submission.get("week") == available_week:
            st.markdown(
                f'''<div class="roster-header"><div><div class="section-kicker">Submitted roster</div>
                <h3>{escape(str(saved_submission.get("team_name") or "Your Vampire"))}</h3></div>
                <div class="data-status live">{week_label(available_week)} · {sum(map(len, saved_submission['lineup'].values()))} followers</div></div>''',
                unsafe_allow_html=True,
            )
            submitted_rows = []
            for position in ("QB", "RB", "WR", "TE", "K", "DST"):
                for player in saved_submission.get("lineup", {}).get(position, []):
                    submitted_rows.append(
                        {
                            "Position": position,
                            "Player": player.get("player", "—"),
                            "NFL": player.get("nfl_team", "Other"),
                        }
                    )
            st.dataframe(submitted_rows, hide_index=True, width="stretch")

with about_tab:
    st.header("About The Vampire Hunt")
    st.write("A quick reference for the league rules, roster settings, weekly lineup process, and scoring.")

    st.subheader("How the league works")
    st.markdown(
        """
        - The hunt pits The Vampire against 11 creatures.
        - The season runs for 22 scoring weeks: 18 in the regular season, then the Wild Card, Divisional, Conference and Super Bowl rounds.
        - Creature rosters lock after Week 18. In the playoffs only followers whose NFL teams are still playing can score, and an empty slot in The Vampire's lineup scores 0.
        - Each week, teams are compared by their fantasy football score.
        - When The Vampire outscores an opponent, that opponent loses one life.
        - After a successful hunt, The Vampire may steal one follower from that opponent's roster.
        - The Vampire may set a different starting lineup every week. Other teams use their standard roster and best-ball scoring.
        - Season points come only from fallen lives. Each life banks a share of The Vampire's score for the week it fell: 4% in Tier I and 20% in Tier II, with a bigger share waiting deeper in the hunt.
        - The Hydra and Cerberus fall only to a winning streak, so their lives bank that share of every week of the streak. A broken streak banks nothing.
        - A week without a kill banks nothing. Finish the hunt early and the weeks that remain become your biggest-scoring weeks.
        """
    )

    st.subheader("Roster settings")
    st.markdown(
        """
        **All teams**

        - 2 QB
        - 6 RB
        - 6 WR
        - 2 TE
        - 2 DST
        - 2 K

        **Weekly best-ball starters shown on the Scoreboard**

        QB, RB, RB, WR, WR, TE, FLX, DST, K, plus a Bonus slot when a team has a weekly league bonus.

        Best ball takes the highest-scoring eligible followers at each position first, then fills the flex with the best remaining eligible follower.
        """
    )

    st.subheader("Team abilities")
    abilities = [
        {
            "Team": team["name"],
            "Starting lives": team["lives"],
            "Ability": team["ability"],
            "Rule": team["rule"],
        }
        for team in ALL_TEAMS
    ]
    st.dataframe(
        abilities,
        hide_index=True,
        use_container_width=True,
    )

    st.subheader("Scoring")
    scoring_rows = [
        ("Off", "Fumbles Lost", "FL", -2),
        ("Off", "Fumbles Recovered for Touchdowns - Offense", "FRTD", 6),
        ("Off", "Interceptions Thrown", "Int", -2),
        ("Off", "Kickoff Return Yards", "KRY", 0.04),
        ("Off", "Kickoff Punt Return Touchdown Yards", "RPTY", 6),
        ("Off", "Passing Touchdowns", "TD", 6),
        ("Off", "Passing Yards", "YDS", 0.04),
        ("Off", "Punt Return Yards", "PRY", 0.05),
        ("Off", "Receiving Touchdowns", "TD", 6),
        ("Off", "Receiving Yards", "YDS", 0.1),
        ("Off", "Receptions", "REC", 1),
        ("Off", "Rushing Touchdowns", "TD", 6),
        ("Off", "Rushing Yards", "YDS", 0.1),
        ("Off", "Sack Yards Lost", "SkY", -0.1),
        ("Off", "Two Point Conversion Passes", "2Pa", 2.08),
        ("Off", "Two Point Conversion Receptions", "2Rc", 3.2),
        ("Off", "Two Point Conversion Rushes", "2Ru", 2.2),
        ("Kick", "Extra Points Made", "XP", 1.06),
        ("Kick", "Extra Points Missed", "XPM", -0.55),
        ("Kick", "Field Goal Yards - Sum of all in game", "FGYd", 0.1),
        ("Kick", "Field Goals Missed", "FGM", -1.25),
        ("DST", "Blocked Kicks", "BK", 2),
        ("DST", "Extra/2Pt Point Attempts Returned for 2Pt", "XPB2P", 2),
        ("DST", "Points Allowed by the Defense", "PA-Def", -0.25),
        ("DST", "Sacks", "Sk", 2),
        ("DST", "Safeties by the Defense", "Sft", 2),
        ("DST", "Takeaways", "TA", 2),
        ("DST", "Total Yards Allowed", "YdA", -0.01),
        ("DST", "Touchdowns - Defense/Special Teams", "TDDST", 6),
    ]
    scoring_rows = [
        {"Group": group, "Category": category, "Stat key": stat_key, "Points": points}
        for group, category, stat_key, points in scoring_rows
    ]
    st.dataframe(
        scoring_rows,
        hide_index=True,
        use_container_width=True,
    )
