"""Add keys and indexes, and show how one query's plan changes.

Run after load_postgres.py: python scripts/add_keys.py
"""
import os
from pathlib import Path

import psycopg
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent

# Orders placed on one day: a small slice of the table, where an index helps.
QUERY = """
SELECT COUNT(*) FROM store.orders
WHERE order_purchase_timestamp >= '2017-11-24'
  AND order_purchase_timestamp < '2017-11-25'
"""


def show_plan(cursor, title: str) -> None:
    print(f"\n--- {title} ---")
    cursor.execute("EXPLAIN ANALYZE " + QUERY)
    for (line,) in cursor.fetchall():
        print(line)


def main() -> None:
    load_dotenv(ROOT / ".env")
    url = os.getenv("DATABASE_URL_OWNER")
    if not url:
        raise SystemExit("Add DATABASE_URL_OWNER to the .env file first.")

    with psycopg.connect(url) as connection, connection.cursor() as cursor:
        show_plan(cursor, "before indexes")
        cursor.execute((ROOT / "scripts" / "keys_and_indexes.sql").read_text(encoding="utf-8"))
        show_plan(cursor, "after indexes")


if __name__ == "__main__":
    main()
