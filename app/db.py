"""Run a checked query on a read-only connection."""
import sqlite3
import time

import pandas as pd

from app.config import DB_PATH, QUERY_TIMEOUT_SECONDS
from app.safety import check_sql


def connect_read_only() -> sqlite3.Connection:
    # mode=ro makes SQLite itself refuse every write, even if our check fails.
    return sqlite3.connect(f"{DB_PATH.as_uri()}?mode=ro", uri=True)


def run_query(sql: str) -> tuple[str, pd.DataFrame]:
    """Check the SQL, run it, and return the final SQL with its rows."""
    safe_sql = check_sql(sql)
    connection = connect_read_only()
    try:
        deadline = time.monotonic() + QUERY_TIMEOUT_SECONDS
        # SQLite calls this every few thousand steps. Returning True stops the query.
        connection.set_progress_handler(lambda: time.monotonic() > deadline, 10_000)
        return safe_sql, pd.read_sql_query(safe_sql, connection)
    finally:
        connection.close()
