"""Settings in one place, read from the .env file."""
import os
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env", override=True)

DATA_DIR = ROOT / "data"
DB_PATH = DATA_DIR / "rootcause.db"

GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")

# The data is old, so "today" is a fixed date inside it.
TODAY = "2018-08-31"

MAX_ROWS = 200
QUERY_TIMEOUT_SECONDS = 5
MAX_QUESTION_LENGTH = 300
