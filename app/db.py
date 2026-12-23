"""Run a checked query on Postgres as the read-only user."""
from decimal import Decimal

import pandas as pd
import psycopg

from app.config import DATABASE_URL_AGENT, QUERY_TIMEOUT_SECONDS
from app.safety import check_sql


def _plain(value):
    """Postgres numeric arrives as Decimal. Show whole numbers without ".0"."""
    if isinstance(value, Decimal):
        return int(value) if value == value.to_integral_value() else float(value)
    return value


def cannot_connect(error: Exception) -> bool:
    """True when the database was never reached. The message then names the server
    and user, and rewriting the SQL would not help."""
    return isinstance(error, psycopg.OperationalError) and error.sqlstate is None


def run_query(sql: str) -> tuple[str, pd.DataFrame]:
    """Check the SQL, run it, and return the final SQL with its rows."""
    safe_sql = check_sql(sql)
    # prepare_threshold=None: Neon's connection pooler shares server connections.
    with psycopg.connect(DATABASE_URL_AGENT, connect_timeout=15, prepare_threshold=None) as connection:
        with connection.transaction(), connection.cursor() as cursor:
            # These settings last only for this transaction.
            cursor.execute("SET TRANSACTION READ ONLY")
            cursor.execute(f"SET LOCAL statement_timeout = '{QUERY_TIMEOUT_SECONDS}s'")
            cursor.execute("SET LOCAL search_path TO store")
            cursor.execute(safe_sql)
            columns = [column.name for column in cursor.description]
            rows = [
                [_plain(value) for value in row]
                for row in cursor.fetchall()
            ]
    return safe_sql, pd.DataFrame(rows, columns=columns)
