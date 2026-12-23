"""Settings in one place, read from the .env file."""
import os
from pathlib import Path

from dotenv import load_dotenv
from streamlit import secrets

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env", override=True)
# On Streamlit Community Cloud the settings are "secrets" instead of a .env file.
# Loading them sets each one as an environment variable. Without a secrets file
# this does nothing.
secrets.load_if_toml_exists()

GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")
EMBEDDING_MODEL = "gemini-embedding-2"
EMBEDDING_SIZE = 768  # pgvector indexes allow at most 2000

# Two database users, created by scripts/setup_roles.py.
DATABASE_URL_AGENT = os.getenv("DATABASE_URL_AGENT", "")  # reads the store only
DATABASE_URL_APP = os.getenv("DATABASE_URL_APP", "")  # the app's own tables

# The data is old, so "today" is a fixed date inside it.
TODAY = "2018-08-31"

# Retrieved tables, definitions and examples. Off only to measure their effect.
USE_CONTEXT = os.getenv("USE_CONTEXT", "true").lower() == "true"
# Lessons from corrections. ADMIN_PASSWORD lets you save one for everyone.
USE_LESSONS = os.getenv("USE_LESSONS", "true").lower() == "true"
ADMIN_PASSWORD = os.getenv("ADMIN_PASSWORD", "")

# Input filter and number check. The SQL checker and read-only user are always on.
USE_GUARDRAILS = os.getenv("USE_GUARDRAILS", "true").lower() == "true"
DAILY_CAP = int(os.getenv("DAILY_CAP", "40"))  # public questions per day

MAX_ROWS = 200
QUERY_TIMEOUT_SECONDS = 5
MAX_QUESTION_LENGTH = 300
