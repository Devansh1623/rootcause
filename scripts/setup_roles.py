"""Create the two database users the app will log in as.

agent_ro  may only read the store tables. Model-written SQL runs as this user.
app_rw    may write to the app's own tables, and cannot touch the store tables.

Run once after loading: python scripts/setup_roles.py
It makes a random password for each user and saves the connection strings in .env.
"""
import os
import secrets
from pathlib import Path
from urllib.parse import quote, urlsplit, urlunsplit

import psycopg
from dotenv import load_dotenv, set_key
from psycopg import sql

ROOT = Path(__file__).resolve().parent.parent
ENV_FILE = ROOT / ".env"

GRANTS = """
CREATE SCHEMA IF NOT EXISTS app;

GRANT USAGE ON SCHEMA store TO agent_ro;
GRANT SELECT ON ALL TABLES IN SCHEMA store TO agent_ro;
ALTER ROLE agent_ro SET statement_timeout = '5s';
ALTER ROLE agent_ro SET search_path = store;

GRANT USAGE, CREATE ON SCHEMA app TO app_rw;
ALTER ROLE app_rw SET search_path = app, public;
"""


def create_role(cursor, name: str, password: str) -> None:
    """Create the user, or give an existing one the new password."""
    cursor.execute("SELECT 1 FROM pg_roles WHERE rolname = %s", (name,))
    command = "ALTER ROLE {} LOGIN PASSWORD {}" if cursor.fetchone() else "CREATE ROLE {} LOGIN PASSWORD {}"
    cursor.execute(sql.SQL(command).format(sql.Identifier(name), sql.Literal(password)))


def url_for(owner_url: str, name: str, password: str) -> str:
    """The owner's connection string with a different user and password."""
    parts = urlsplit(owner_url)
    host = parts.netloc.rsplit("@", 1)[-1]
    return urlunsplit(parts._replace(netloc=f"{name}:{quote(password, safe='')}@{host}"))


def main() -> None:
    load_dotenv(ENV_FILE)
    owner_url = os.getenv("DATABASE_URL_OWNER")
    if not owner_url:
        raise SystemExit("Add DATABASE_URL_OWNER to the .env file first.")

    # The ending guarantees an upper case letter, a number and a symbol.
    passwords = {name: secrets.token_urlsafe(24) + "-Aa1" for name in ("agent_ro", "app_rw")}

    with psycopg.connect(owner_url) as connection, connection.cursor() as cursor:
        for name, password in passwords.items():
            create_role(cursor, name, password)
        cursor.execute(GRANTS)
        # By default every user may create temporary tables. Take that away.
        cursor.execute(sql.SQL("REVOKE TEMPORARY ON DATABASE {} FROM PUBLIC").format(
            sql.Identifier(connection.info.dbname)))

    set_key(ENV_FILE, "DATABASE_URL_AGENT", url_for(owner_url, "agent_ro", passwords["agent_ro"]))
    set_key(ENV_FILE, "DATABASE_URL_APP", url_for(owner_url, "app_rw", passwords["app_rw"]))
    print("Created agent_ro and app_rw. Their connection strings are saved in .env.")


if __name__ == "__main__":
    main()
