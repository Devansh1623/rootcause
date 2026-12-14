"""Build the local SQLite database from three Olist CSV files.

Run from the project folder: python scripts/load_sqlite.py
"""
import sqlite3
from pathlib import Path

import pandas as pd

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
DB_PATH = DATA_DIR / "rootcause.db"


def read(name: str) -> pd.DataFrame:
    return pd.read_csv(DATA_DIR / name, encoding="utf-8-sig")


def main() -> None:
    orders = read("olist_orders_dataset.csv")
    items = read("olist_order_items_dataset.csv")
    products = read("olist_products_dataset.csv")
    translation = read("product_category_name_translation.csv")

    # Category names are in Portuguese. A left join keeps products that have no
    # translation, and fillna keeps their original name (or "unknown").
    products = products.merge(translation, on="product_category_name", how="left")
    products["category"] = (
        products["product_category_name_english"]
        .fillna(products["product_category_name"])
        .fillna("unknown")
    )

    connection = sqlite3.connect(DB_PATH)
    tables = {
        "orders": orders,
        "order_items": items,
        "products": products[["product_id", "category"]],
    }
    for name, table in tables.items():
        table.to_sql(name, connection, if_exists="replace", index=False)
        print(f"{name}: {len(table):,} rows")

    connection.execute("CREATE INDEX idx_items_order ON order_items(order_id)")
    connection.execute("CREATE INDEX idx_orders_id ON orders(order_id)")
    connection.execute("CREATE INDEX idx_products_id ON products(product_id)")
    connection.commit()
    connection.close()


if __name__ == "__main__":
    main()
