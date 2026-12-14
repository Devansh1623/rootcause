"""Check model-written SQL before it gets near the database."""
import sqlglot
from sqlglot import exp
from sqlglot.errors import SqlglotError

from app.config import MAX_ROWS

ALLOWED_TABLES = {"orders", "order_items", "products"}


class UnsafeSQL(ValueError):
    """Raised when a query is not allowed to run."""


def check_sql(sql: str) -> str:
    """Return a safe version of the query, or raise UnsafeSQL."""
    try:
        statements = [s for s in sqlglot.parse(sql, read="sqlite") if s is not None]
    except SqlglotError as error:
        raise UnsafeSQL(f"Could not read the SQL: {error}") from error

    if len(statements) != 1:
        raise UnsafeSQL("Exactly one statement is allowed.")

    query = statements[0]
    # exp.Query covers SELECT, UNION, INTERSECT and EXCEPT. Everything else
    # (DELETE, UPDATE, DROP, PRAGMA, ATTACH ...) is refused.
    if not isinstance(query, exp.Query):
        raise UnsafeSQL("Only SELECT queries are allowed.")
    if query.find(exp.Insert, exp.Update, exp.Delete, exp.Create, exp.Drop, exp.Into):
        raise UnsafeSQL("The query must not change any data.")

    # Names defined by WITH are temporary tables made by the query itself.
    cte_names = {cte.alias_or_name.lower() for cte in query.find_all(exp.CTE)}
    for table in query.find_all(exp.Table):
        name = table.name.lower()
        if name.startswith(("sqlite_", "pragma_")) or name not in ALLOWED_TABLES | cte_names:
            raise UnsafeSQL(f"Table not allowed: {name or table.sql()}")

    # Add a row limit, or lower one that is too high.
    limit = query.args.get("limit")
    value = limit.expression if limit else None
    if not (isinstance(value, exp.Literal) and value.is_int and int(value.this) <= MAX_ROWS):
        query = query.limit(MAX_ROWS)

    return query.sql(dialect="sqlite", pretty=True)  # pretty: one clause per line
