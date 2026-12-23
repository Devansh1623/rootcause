"""Create the app's own tables (daily counter and question log).

Run once after setup_roles.py: python scripts/setup_app.py
"""
import sys
from pathlib import Path

import psycopg

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.config import DATABASE_URL_APP  # noqa: E402  (also loads .env)

TABLES = """
CREATE TABLE IF NOT EXISTS app.usage (
    day       date PRIMARY KEY,
    questions integer NOT NULL
);
CREATE TABLE IF NOT EXISTS app.query_log (
    id        bigserial PRIMARY KEY,
    asked_at  timestamptz NOT NULL DEFAULT now(),
    question  text NOT NULL,     -- IDs are hidden before it is stored
    kind      text,
    answered  boolean NOT NULL,
    seconds   real NOT NULL
);
"""


def main() -> None:
    if not DATABASE_URL_APP:
        raise SystemExit("Set DATABASE_URL_APP in .env first (scripts/setup_roles.py).")
    with psycopg.connect(DATABASE_URL_APP) as connection:
        connection.execute(TABLES)
    print("app.usage and app.query_log are ready.")


if __name__ == "__main__":
    main()
