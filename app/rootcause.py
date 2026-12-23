"""Work out what a change is associated with.

The model only says which two months to compare. The SQL is fixed and the
maths is plain Python, so every figure can be checked by hand.
"""
import calendar
from datetime import date, datetime, timedelta
from typing import Literal

import pandas as pd
from pydantic import BaseModel, Field

from app.db import run_query

FIRST_MONTH, LAST_MONTH = date(2017, 1, 1), date(2018, 8, 1)
MIN_ORDERS = 500  # below this a month is too small to compare
TOP = 3  # segments listed on each side

# Things the database cannot know.
KNOWN_EVENTS = {date(2017, 11, 1): "Context: November 2017 was unusually high because of Black Friday on 24 November."}


class Comparison(BaseModel):
    """What the model has to decide."""
    metric: Literal["revenue", "review_score"] = Field(
        description="revenue for sales, orders or money; review_score for reviews, ratings or satisfaction")
    month: str = Field(description="The month the question is about, as YYYY-MM")
    compared_with: str = Field(description="The month to compare it with, as YYYY-MM")


class CannotCompare(ValueError):
    """Raised when the months cannot be compared."""


def parse_month(text: str) -> date:
    """Turn 'YYYY-MM' into a date. Only real dates ever reach the SQL."""
    try:
        month = datetime.strptime(text.strip(), "%Y-%m").date()
    except ValueError as error:
        raise CannotCompare(f"'{text}' is not a month.") from error
    if not FIRST_MONTH <= month <= LAST_MONTH:
        raise CannotCompare("I only have full data from January 2017 to August 2018.")
    return month


def days_in(month: date) -> int:
    return calendar.monthrange(month.year, month.month)[1]


def next_month(month: date) -> date:
    return month + timedelta(days=days_in(month))


def label(month: date) -> str:
    return month.strftime("%B %Y")


# ---------- the maths (no database, so it can be unit tested) ----------

def split_change(orders_before, revenue_before, days_before,
                 orders_after, revenue_after, days_after) -> dict:
    """Split the change in revenue per day into two parts that add up exactly.

    revenue = orders x average order value, so
    change = (change in orders x old value) + (change in value x new orders)
    """
    n0, n1 = orders_before / days_before, orders_after / days_after
    a0, a1 = revenue_before / orders_before, revenue_after / orders_after
    return {
        "orders_per_day": (n0, n1),
        "order_value": (a0, a1),
        "revenue_per_day": (n0 * a0, n1 * a1),
        "change": n1 * a1 - n0 * a0,
        "from_orders": (n1 - n0) * a0,
        "from_order_value": (a1 - a0) * n1,
    }


def rank_segments(frame: pd.DataFrame, days_before: int, days_after: int) -> pd.DataFrame:
    """frame has columns segment, before, after (revenue in each month).

    excess = how much a segment changed beyond its fair share of the total
    change. A big region is not blamed just for being big. Excess adds to zero.
    """
    result = frame[["segment"]].copy()
    result["before_per_day"] = frame["before"] / days_before
    result["after_per_day"] = frame["after"] / days_after
    result["change"] = result["after_per_day"] - result["before_per_day"]
    share = result["before_per_day"] / result["before_per_day"].sum()
    result["excess"] = result["change"] - share * result["change"].sum()
    result["change_percent"] = 100 * result["change"] / result["before_per_day"].where(result["before_per_day"] > 0)
    return result.sort_values("excess").reset_index(drop=True)


def split_scores(late_share_before, late_before, on_time_before,
                 late_share_after, late_after, on_time_after) -> dict:
    """Split the change in average review score into two parts that add up exactly.

    average = late share x late score + (1 - late share) x on-time score
    """
    before = late_share_before * late_before + (1 - late_share_before) * on_time_before
    after = late_share_after * late_after + (1 - late_share_after) * on_time_after
    from_more_late = (late_share_after - late_share_before) * (late_before - on_time_before)
    return {"score": (before, after), "change": after - before,
            "from_more_late": from_more_late, "from_scores": after - before - from_more_late}


# ---------- the fixed queries ----------

def _in_month(month: date) -> str:
    return (f"o.order_purchase_timestamp >= '{month.isoformat()}' "
            f"AND o.order_purchase_timestamp < '{next_month(month).isoformat()}'")


SALES_FROM = "FROM orders o JOIN order_items oi ON oi.order_id = o.order_id"

SEGMENTS = {
    "category": (
        "COALESCE(ct.product_category_name_english, p.product_category_name, 'unknown')",
        "JOIN products p ON p.product_id = oi.product_id "
        "LEFT JOIN category_translation ct ON ct.product_category_name = p.product_category_name",
    ),
    "state": ("c.customer_state", "JOIN customers c ON c.customer_id = o.customer_id"),
}


def _query(select: str, joins: str, before: date, after: date, group: str = "") -> pd.DataFrame:
    sql = f"""SELECT {select}
{SALES_FROM} {joins}
WHERE o.order_status NOT IN ('canceled', 'unavailable')
  AND (({_in_month(before)}) OR ({_in_month(after)}))
{group}"""
    return run_query(sql)[1]  # the same safety check and read-only user as everything else


def fetch_totals(before: date, after: date) -> pd.Series:
    columns = []
    for name, month in (("before", before), ("after", after)):
        columns.append(f"COUNT(DISTINCT o.order_id) FILTER (WHERE {_in_month(month)}) AS orders_{name}")
        columns.append(f"SUM(oi.price) FILTER (WHERE {_in_month(month)}) AS revenue_{name}")
    return _query(", ".join(columns), "", before, after).iloc[0]


def fetch_segments(kind: str, before: date, after: date) -> pd.DataFrame:
    column, joins = SEGMENTS[kind]
    select = (f"{column} AS segment, "
              f"COALESCE(SUM(oi.price) FILTER (WHERE {_in_month(before)}), 0) AS before, "
              f"COALESCE(SUM(oi.price) FILTER (WHERE {_in_month(after)}), 0) AS after")
    return _query(select, joins, before, after, "GROUP BY 1")


def fetch_scores(before: date, after: date) -> pd.DataFrame:
    """Delivered orders that have a review, one review per order, split by late or on time."""
    sql = f"""WITH one_review AS (
  SELECT DISTINCT ON (order_id) order_id, review_score
  FROM order_reviews ORDER BY order_id, review_answer_timestamp DESC
)
SELECT CASE WHEN {_in_month(after)} THEN 'after' ELSE 'before' END AS period,
  CASE WHEN CAST(o.order_delivered_customer_date AS DATE) > CAST(o.order_estimated_delivery_date AS DATE)
       THEN 'late' ELSE 'on time' END AS timing,
  COUNT(*) AS orders, AVG(r.review_score) AS score
FROM orders o JOIN one_review r ON r.order_id = o.order_id
WHERE o.order_delivered_customer_date IS NOT NULL
  AND (({_in_month(before)}) OR ({_in_month(after)}))
GROUP BY 1, 2"""
    return run_query(sql)[1]


# ---------- the report ----------

def _money(value: float) -> str:
    return f"-R$ {abs(value):,.0f}" if value < 0 else f"R$ {value:,.0f}"


def _moved(before: float, after: float) -> str:
    return "rose" if after > before else "fell"


def revenue_report(month: date, earlier: date) -> dict:
    """Facts in plain sentences, plus the tables behind them."""
    totals = fetch_totals(earlier, month)
    if min(totals["orders_before"], totals["orders_after"]) < MIN_ORDERS:
        raise CannotCompare("One of those months has too few orders to compare.")

    days0, days1 = days_in(earlier), days_in(month)
    parts = split_change(totals["orders_before"], totals["revenue_before"], days0,
                         totals["orders_after"], totals["revenue_after"], days1)
    r0, r1 = parts["revenue_per_day"]
    n0, n1 = parts["orders_per_day"]
    a0, a1 = parts["order_value"]
    percent = 100 * parts["change"] / r0

    facts = [
        f"Comparing {label(month)} with {label(earlier)}, per day, so month length does not matter.",
        f"Total revenue was {_money(totals['revenue_after'])} against {_money(totals['revenue_before'])}.",
        f"Revenue per day {_moved(r0, r1)} from {_money(r0)} to {_money(r1)}, a change of {percent:.1f}%.",
        f"Orders per day {_moved(n0, n1)} from {n0:.1f} to {n1:.1f}. "
        f"On its own this changes revenue by {_money(parts['from_orders'])} a day.",
        f"Average order value {_moved(a0, a1)} from R$ {a0:.2f} to R$ {a1:.2f}. "
        f"On its own this changes revenue by {_money(parts['from_order_value'])} a day.",
        f"Together those two give the whole change of {_money(parts['change'])} a day.",
    ]

    tables = {}
    for kind in SEGMENTS:
        ranked = rank_segments(fetch_segments(kind, earlier, month), days0, days1)
        tables[kind] = ranked
        worst = ranked[ranked["excess"] < 0].head(TOP)
        best = ranked[ranked["excess"] > 0].tail(TOP).iloc[::-1]
        for heading, rows in ((f"did worse than the store overall", worst), ("did better than the store overall", best)):
            items = [f"{row.segment} ({row.change_percent:+.1f}%, {_money(row.excess)} a day beyond its share)"
                     for row in rows.itertuples()]
            if items:
                facts.append(f"By {kind}, these {heading}: " + "; ".join(items) + ".")

    facts += [note for when, note in KNOWN_EVENTS.items() if when in (month, earlier)]
    return {"facts": facts, "tables": tables}


def review_report(month: date, earlier: date) -> dict:
    rows = fetch_scores(earlier, month).set_index(["period", "timing"])
    totals = rows.groupby("period")["orders"].sum()
    if len(rows) < 4 or totals.min() < MIN_ORDERS:
        raise CannotCompare("One of those months has too few reviewed orders to compare.")

    share = {period: rows.loc[(period, "late"), "orders"] / totals[period] for period in ("before", "after")}
    score = rows["score"]
    parts = split_scores(share["before"], score["before", "late"], score["before", "on time"],
                         share["after"], score["after", "late"], score["after", "on time"])
    old, new = parts["score"]

    facts = [
        f"Comparing {label(month)} with {label(earlier)}, for delivered orders that have a review.",
        f"The average review score {_moved(old, new)} from {old:.2f} to {new:.2f}, a change of {parts['change']:+.2f}.",
        f"Late deliveries went from {100 * share['before']:.1f}% of those orders to {100 * share['after']:.1f}%.",
        f"In {label(month)}, late orders averaged {score['after', 'late']:.2f} "
        f"and on-time orders {score['after', 'on time']:.2f}.",
        f"The change in how many orders were late accounts for {parts['from_more_late']:+.2f} of the change.",
        f"Changes in scores among late orders and among on-time orders account for {parts['from_scores']:+.2f}.",
    ]
    table = rows.reset_index().sort_values(["period", "timing"], ascending=[False, True])  # before first
    table = table.replace({"period": {"before": label(earlier), "after": label(month)}})
    return {"facts": facts, "tables": {"delivery timing": table}}


def investigate(comparison: Comparison) -> dict:
    month, earlier = parse_month(comparison.month), parse_month(comparison.compared_with)
    if month == earlier:
        raise CannotCompare("Those are the same month.")
    report = review_report if comparison.metric == "review_score" else revenue_report
    return report(month, earlier)
