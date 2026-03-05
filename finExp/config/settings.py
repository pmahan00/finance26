from pathlib import Path

# Project paths
PROJECT_ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = PROJECT_ROOT / "data"
DATA_INPUT_DIR = DATA_DIR / "input" / "wallstreet"
DATA_OUTPUT_DIR = DATA_DIR / "output"
DATA_SOURCE_DIR = DATA_DIR / "source"
PROMPTS_DIR = PROJECT_ROOT / "prompts"

# Ensure directories exist
DATA_INPUT_DIR.mkdir(parents=True, exist_ok=True)
DATA_OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
DATA_SOURCE_DIR.mkdir(parents=True, exist_ok=True)

# Scraper settings
BASE_URL = (
    "https://www.wallstreet-online.de/diskussion/937146-{}/"
    "deutsche-small-caps-basisinvestments-eines-langfristdepots"
)

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/120.0.0.0 Safari/537.36"
    )
}

MAX_PAGES = 20
DEFAULT_POLITE_SLEEP = 0.2

# Portfolio
PORTFOLIO_CSV = DATA_SOURCE_DIR / "portfolio.csv"

# Dividend goal defaults
DEFAULT_GOAL_MONTHS_SHORT = 3
DEFAULT_GOAL_MONTHS_LONG = 12
DEFAULT_EXPECTED_ANNUAL_RETURN = 0.05

### 
CONGRESS_URL  = "https://www.quiverquant.com/congresstrading/"