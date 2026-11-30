from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / "data"
RAW_DIR = DATA_DIR / "raw"
PROCESSED_DIR = DATA_DIR / "processed"

ESPN_SITE = "https://site.api.espn.com/apis/site/v2/sports/basketball/nba"
ESPN_CORE = "https://sports.core.api.espn.com/v2/sports/basketball/leagues/nba"

# ESPN labels a season by the year it ends: 2027 is 2026-27.
CURRENT_SEASON = 2027
FIRST_SEASON = 2026
REGULAR, PLAYOFFS = 2, 3
BASELINE_GAMES = 10
REGULATION_MINUTES = 48
