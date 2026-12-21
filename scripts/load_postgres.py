"""Create the store tables in Postgres and copy the Olist CSV files into them.

Run from the project folder: python scripts/load_postgres.py
Needs DATABASE_URL_OWNER in .env.
"""
import csv
import os
from pathlib import Path

import psycopg
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"

# table name -> CSV file. Parents come before the tables that point to them.
FILES = {
    "customers": "olist_customers_dataset.csv",
    "sellers": "olist_sellers_dataset.csv",
    "category_translation": "product_category_name_translation.csv",
    "products": "olist_products_dataset.csv",
    "orders": "olist_orders_dataset.csv",
    "order_items": "olist_order_items_dataset.csv",
    "order_payments": "olist_order_payments_dataset.csv",
    "order_reviews": "olist_order_reviews_dataset.csv",
}

# Only these columns are loaded. Review comments and product sizes are left out.
COLUMNS = {
    "customers": ["customer_id", "customer_unique_id", "customer_zip_code_prefix",
                  "customer_city", "customer_state"],
    "sellers": ["seller_id", "seller_zip_code_prefix", "seller_city", "seller_state"],
    "category_translation": ["product_category_name", "product_category_name_english"],
    "products": ["product_id", "product_category_name", "product_photos_qty",
                 "product_weight_g"],
    "orders": ["order_id", "customer_id", "order_status", "order_purchase_timestamp",
               "order_approved_at", "order_delivered_carrier_date",
               "order_delivered_customer_date", "order_estimated_delivery_date"],
    "order_items": ["order_id", "order_item_id", "product_id", "seller_id",
                    "shipping_limit_date", "price", "freight_value"],
    "order_payments": ["order_id", "payment_sequential", "payment_type",
                       "payment_installments", "payment_value"],
    "order_reviews": ["review_id", "order_id", "review_score", "review_creation_date",
                      "review_answer_timestamp"],
}


def read_rows(table: str):
    """Yield the wanted columns of each CSV row. An empty value becomes NULL."""
    with open(DATA_DIR / FILES[table], encoding="utf-8-sig", newline="") as file:
        for row in csv.DictReader(file):
            yield [row[column] or None for column in COLUMNS[table]]


def main() -> None:
    load_dotenv(ROOT / ".env")
    url = os.getenv("DATABASE_URL_OWNER")
    if not url:
        raise SystemExit("Add DATABASE_URL_OWNER to the .env file first.")

    # One transaction: if anything fails, the database is left as it was.
    with psycopg.connect(url) as connection, connection.cursor() as cursor:
        cursor.execute((ROOT / "scripts" / "schema.sql").read_text(encoding="utf-8"))
        for table in FILES:
            columns = ", ".join(COLUMNS[table])
            # COPY sends all rows in one stream, far faster than one INSERT per row.
            with cursor.copy(f"COPY store.{table} ({columns}) FROM STDIN") as copy:
                for row in read_rows(table):
                    copy.write_row(row)
            cursor.execute(f"SELECT COUNT(*) FROM store.{table}")
            print(f"{table}: {cursor.fetchone()[0]:,} rows")


if __name__ == "__main__":
    main()
