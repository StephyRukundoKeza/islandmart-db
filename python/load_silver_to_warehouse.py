"""Load the lake's silver tables (masked customers, clean order events) into the warehouse's `silver` schema, so dbt can use them as sources."""
import json
import os

import duckdb
from dotenv import load_dotenv

load_dotenv()
WAREHOUSE = os.getenv("DUCKDB_PATH", "warehouse/islandmart.duckdb")
SILVER_TABLES = {
    "customers": "az://silver/islandmart/customers/*.parquet",
    "order_events": "az://silver/islandmart/order_events/*/*.parquet",
}


def load_tables(con, tables):
    """Replace each warehouse table with the current silver files; returns {table: rows}."""
    con.sql("CREATE SCHEMA IF NOT EXISTS silver")
    counts = {}
    for name, path in tables.items():
        con.sql(f"CREATE OR REPLACE TABLE silver.{name} AS SELECT * FROM read_parquet('{path}')")
        counts[name] = con.sql(f"SELECT count(*) FROM silver.{name}").fetchone()[0]
    return counts


def main():
    connection_string = json.loads(os.environ["DESTINATION__FILESYSTEM__KWARGS"])["connection_string"]
    con = duckdb.connect(WAREHOUSE)
    con.sql("INSTALL azure")
    con.sql("LOAD azure")
    con.sql(f"CREATE SECRET lake (TYPE azure, CONNECTION_STRING '{connection_string}')")
    for name, rows in load_tables(con, SILVER_TABLES).items():
        print(f"silver.{name}: {rows} rows")


if __name__ == "__main__":
    main()
