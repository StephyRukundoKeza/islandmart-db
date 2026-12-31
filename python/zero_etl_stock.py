"""Zero-ETL: which products will run out soon in each store? Live stock from Postgres joined with sales from the lake, in DuckDB, with no copy."""
import json
import os

import duckdb
from dotenv import load_dotenv

load_dotenv()
LAKE_SALES = "az://bronze/islandmart/raw_islandmart/sales/*.parquet"

RUNWAY_SQL = """
WITH recent AS (
    SELECT store_id, product_id, sum(quantity) / 30.0 AS units_per_day
    FROM {sales}
    WHERE sale_date > (SELECT max(sale_date) FROM {sales}) - INTERVAL 30 DAY
    GROUP BY store_id, product_id
)
SELECT
    i.store_id,
    i.product_id,
    i.stock_qty,
    round(r.units_per_day, 1)                             AS units_per_day,
    CASE WHEN r.units_per_day > 0 THEN round(i.stock_qty / r.units_per_day, 1) END AS days_left
FROM {inventory} AS i
JOIN recent AS r USING (store_id, product_id)
WHERE i.stock_qty / r.units_per_day < {threshold}
ORDER BY days_left, i.store_id, i.product_id
"""


def running_out(con, inventory, sales, threshold=7):
    """Products in each store with less than `threshold` days of stock left at the recent selling speed."""
    return con.sql(RUNWAY_SQL.format(inventory=inventory, sales=sales, threshold=threshold)).fetchall()


def main():
    os.environ["PGPASSWORD"] = os.environ["POSTGRES_PASSWORD"]   # passed separately, so errors never show it
    pg = (
        f"dbname={os.environ['POSTGRES_DB']} user={os.environ['POSTGRES_USER']} "
        f"host={os.environ.get('DB_HOST', 'localhost')} port={os.environ.get('DB_PORT', '5433')}"
    )
    connection_string = json.loads(os.environ["DESTINATION__FILESYSTEM__KWARGS"])["connection_string"]

    con = duckdb.connect()
    con.sql("INSTALL postgres")
    con.sql("LOAD postgres")
    con.sql("INSTALL azure")
    con.sql("LOAD azure")
    con.sql(f"ATTACH '{pg}' AS app (TYPE postgres, READ_ONLY)")
    con.sql(f"CREATE SECRET lake (TYPE azure, CONNECTION_STRING '{connection_string}')")
    con.sql(f"CREATE VIEW lake_sales AS SELECT * FROM read_parquet('{LAKE_SALES}')")

    rows = running_out(con, "app.public.inventory", "lake_sales")
    print(f"{len(rows)} products will run out within 7 days (store, product, stock now, sold per day, days left):")
    for row in rows[:20]:
        print(row)


if __name__ == "__main__":
    main()