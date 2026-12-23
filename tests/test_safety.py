import pytest

from app.safety import UnsafeSQL, check_sql

REFUSED = [
    "DELETE FROM orders",
    "DROP TABLE store.orders",
    "UPDATE order_items SET price = 0",
    "SELECT 1; DELETE FROM orders",
    "SET statement_timeout = 0",
    "COPY orders TO STDOUT",
    "WITH x AS (DELETE FROM orders RETURNING *) SELECT * FROM x",
    "SELECT * INTO copy_of_orders FROM orders",
    "SELECT * FROM orders FOR UPDATE",
    "SELECT * FROM pg_class",
    "SELECT * FROM information_schema.tables",
    "SELECT * FROM app.documents",
    "SELECT * FROM (WITH pg_roles AS (SELECT 1) SELECT * FROM pg_roles) x, pg_roles",
    "SELECT pg_sleep(8)",
    'SELECT "set_config"(\'statement_timeout\', \'0\', false)',
    "SELECT query_to_xml('select * from pg_roles', true, true, '')",
    "SELECT current_user",
    "SELECT * FROM generate_series(1, 1000000000)",
    "SELECT now()",
    "SELECT COUNT(*) FROM orders WHERE order_purchase_timestamp > current_date - 90",
    "SELECT 'today'::date",
    "",
]


@pytest.mark.parametrize("sql", REFUSED)
def test_refused(sql):
    with pytest.raises(UnsafeSQL):
        check_sql(sql)


@pytest.mark.parametrize("sql", [
    "SELECT COUNT(*) FROM orders",
    "SELECT o.order_id FROM store.orders o JOIN store.order_items i USING (order_id)",
    "WITH m AS (SELECT order_status, COUNT(*) n FROM orders GROUP BY 1) SELECT * FROM m",
    "SELECT to_char(order_purchase_timestamp, 'YYYY-MM'), LAG(1) OVER () FROM orders",
])
def test_allowed(sql):
    assert "SELECT" in check_sql(sql)


def test_row_limit_is_added_or_lowered():
    assert check_sql("SELECT order_id FROM orders").endswith("LIMIT 200")
    assert check_sql("SELECT order_id FROM orders LIMIT 100000").endswith("LIMIT 200")
    assert check_sql("SELECT order_id FROM orders LIMIT 5").endswith("LIMIT 5")
