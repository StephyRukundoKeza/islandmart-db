"""Zero-ETL: query the live IslandMart Postgres and the lake's Parquet files together in DuckDB, with no copy pipeline."""

import os

import duckdb
from dotenv import load_dotenv

load_dotenv()
os.environ["PGPASSWORD"] = os.environ["POSTGRES_PASSWORD"]   # passed separately, so errors never show it
PG = (
    f"dbname={os.environ['POSTGRES_DB']} user={os.environ['POSTGRES_USER']} "
    f"host=localhost port={os.environ.get('DB_PORT', '5433')}"
)

con = duckdb.connect()
con.sql("INSTALL postgres")
con.sql("LOAD postgres")
con.sql(f"ATTACH '{PG}' AS app (TYPE postgres, READ_ONLY)")

con.sql("CREATE VIEW lake_orders AS SELECT * FROM read_parquet('data/export/fct_orders.parquet')")

print("LIVE app.public.products")
print(con.sql("DESCRIBE app.public.products"))
print("LAKE lake_orders")
print(con.sql("DESCRIBE lake_orders"))

print("Best sellers and their LIVE stock")
print(con.sql("""
    SELECT p.product_id,
           p.name,
           p.stock_qty,
           SUM(o.quantity) AS units_sold
    FROM app.public.products AS p
    JOIN lake_orders AS o
      ON o.product_key = p.product_id
    GROUP BY p.product_id, p.name, p.stock_qty
    ORDER BY units_sold DESC
    LIMIT 10
"""))