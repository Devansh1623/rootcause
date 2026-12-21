"""Check model-written SQL before it gets near the database."""
import sqlglot
from sqlglot import exp
from sqlglot.errors import SqlglotError

from app.config import MAX_ROWS, TODAY

ALLOWED_TABLES = {
    "customers", "sellers", "category_translation", "products",
    "orders", "order_items", "order_payments", "order_reviews",
}

# sqlglot recognises the usual SQL functions (SUM, ROUND, DATE_TRUNC ...).
# Anything it does not know is refused unless listed here. That covers
# dangerous ones such as pg_sleep, set_config and query_to_xml.
ALLOWED_OTHER_FUNCTIONS = {"age"}

# The data is from 2016 to 2018, so the real date would give wrong answers.
REAL_CLOCK = (exp.CurrentDate, exp.CurrentTimestamp, exp.CurrentTime, exp.Localtime, exp.Localtimestamp)
REAL_CLOCK_WORDS = {"now", "today", "yesterday", "tomorrow"}  # Postgres reads these as dates

# Recognised functions that would reveal details of the server.
BLOCKED_FUNCTIONS = (exp.CurrentUser, exp.SessionUser, exp.CurrentSchema, exp.CurrentVersion)

WRITES = (exp.Insert, exp.Update, exp.Delete, exp.Merge, exp.Create, exp.Drop, exp.Into, exp.Lock)


class UnsafeSQL(ValueError):
    """Raised when a query is not allowed to run."""


def check_sql(sql: str) -> str:
    """Return a safe version of the query, or raise UnsafeSQL."""
    try:
        statements = [s for s in sqlglot.parse(sql, read="postgres") if s is not None]
    except SqlglotError as error:
        raise UnsafeSQL(f"Could not read the SQL: {error}") from error

    if len(statements) != 1:
        raise UnsafeSQL("Exactly one statement is allowed.")

    query = statements[0]
    # exp.Query covers SELECT, UNION, INTERSECT and EXCEPT. Everything else
    # (DELETE, UPDATE, DROP, SET, COPY ...) is refused.
    if not isinstance(query, exp.Query):
        raise UnsafeSQL("Only SELECT queries are allowed.")
    if query.find(*WRITES):
        raise UnsafeSQL("The query must not change or lock any data.")

    _check_tables(query)
    _check_functions(query)
    _check_clock(query)

    # Add a row limit, or lower one that is too high.
    limit = query.args.get("limit")
    value = limit.expression if limit else None
    if not (isinstance(value, exp.Literal) and value.is_int and int(value.this) <= MAX_ROWS):
        query = query.limit(MAX_ROWS)

    # The database runs this rebuilt text, so it runs exactly what was checked.
    return query.sql(dialect="postgres", pretty=True, comments=False)


def _check_tables(query: exp.Query) -> None:
    # Names defined by WITH are temporary tables made by the query itself.
    cte_names = {cte.alias_or_name.lower() for cte in query.find_all(exp.CTE)}
    for table in query.find_all(exp.Table):
        name, schema = table.name.lower(), table.db.lower()
        is_store_table = schema in ("", "store") and name in ALLOWED_TABLES
        # A WITH name starting pg_ could be used to reach Postgres's own tables.
        is_cte = not schema and name in cte_names and not name.startswith("pg_")
        if table.catalog or not (is_store_table or is_cte):
            raise UnsafeSQL(f"Table not allowed: {table.sql(dialect='postgres')}")


def _check_functions(query: exp.Query) -> None:
    for function in query.find_all(exp.Func):
        if isinstance(function, BLOCKED_FUNCTIONS):
            raise UnsafeSQL(f"Function not allowed: {function.sql(dialect='postgres')}")
        if isinstance(function, exp.Anonymous) and function.name.lower() not in ALLOWED_OTHER_FUNCTIONS:
            raise UnsafeSQL(f"Function not allowed: {function.name}")


def _check_clock(query: exp.Query) -> None:
    uses_clock = query.find(*REAL_CLOCK) is not None
    uses_clock |= any(
        literal.is_string and literal.this.strip().lower() in REAL_CLOCK_WORDS
        for literal in query.find_all(exp.Literal)
    )
    # age(x) with one argument counts from the real date.
    uses_clock |= any(
        function.name.lower() == "age" and len(function.expressions) != 2
        for function in query.find_all(exp.Anonymous)
    )
    if uses_clock:
        raise UnsafeSQL(f"Do not use the real date or time. Today is '{TODAY}': write that date.")
