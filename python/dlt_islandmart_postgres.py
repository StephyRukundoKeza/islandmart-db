"""dlt pipeline: IslandMart's Postgres app database -> DuckDB raw_islandmart (ELT, raw and uncleaned)."""

import os
import argparse
import logging
from pathlib import Path

import dlt
from dlt.sources.sql_database import sql_table
from dotenv import load_dotenv

load_dotenv()
PG_URL = (
    f"postgresql+psycopg://{os.getenv('POSTGRES_USER')}:{os.getenv('POSTGRES_PASSWORD')}"
    f"@{os.getenv('DB_HOST')}:{os.getenv('DB_PORT')}/{os.getenv('POSTGRES_DB')}"
)
DUCKDB_PATH = os.getenv("DUCKDB_PATH", "warehouse/islandmart.duckdb")


@dlt.source(name="islandmart")
def islandmart_source(include_customers=False):
    # Small table with a known id conflict: reload it fully each run, clean it in dbt
    products = sql_table(credentials=PG_URL, table="products")
    products.apply_hints(write_disposition="replace")

    # Sales are never edited: only new sale_ids, appended
    sales = sql_table(credentials=PG_URL, table="sales", incremental=dlt.sources.incremental("sale_id"))
    sales.apply_hints(write_disposition="append")

    # Orders change status over days: only rows updated since the last run, merged on order_id
    orders = sql_table(credentials=PG_URL, table="orders", incremental=dlt.sources.incremental("updated_at"))
    orders.apply_hints(primary_key="order_id", write_disposition="merge")

    # Stock changes all day: only changed rows, merged on the store + product pair
    inventory = sql_table(credentials=PG_URL, table="inventory", incremental=dlt.sources.incremental("updated_at"))
    inventory.apply_hints(primary_key=["store_id", "product_id"], write_disposition="merge")

    resources = [products, sales, orders, inventory]

    # Customers hold personal data: never loaded raw. etl_customers_silver.py masks them before they land.
    # Kept as an option only for rebuilding v1 locally.
    if include_customers:
        customers = sql_table(
            credentials=PG_URL, table="customers", incremental=dlt.sources.incremental("updated_at")
        )
        customers.apply_hints(primary_key="customer_id", write_disposition="merge")
        resources.append(customers)

    return resources


if __name__ == "__main__":
       parser = argparse.ArgumentParser(description=__doc__)
       parser.add_argument(
           "--refresh", action="store_true",
           help="Drop the raw tables and bookmarks, then reload everything from Postgres",
       )
       parser.add_argument(
           "--destination", choices=["duckdb", "lake"], default="duckdb",
           help="duckdb = local warehouse file, lake = Parquet files in Azure storage (Azurite or ADLS Gen2)",
       )

       args = parser.parse_args()

       Path("logs").mkdir(exist_ok=True)
       logging.basicConfig(
           level=logging.INFO,
           format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
           handlers=[logging.FileHandler("logs/pipeline.log"), logging.StreamHandler()],
       )
       logger = logging.getLogger("islandmart_postgres")

       if args.destination == "lake":
           destination = dlt.destinations.filesystem()
           pipeline_name = "islandmart_postgres_lake"
           file_format = "parquet"
       else:
           Path(DUCKDB_PATH).parent.mkdir(parents=True, exist_ok=True)
           destination = dlt.destinations.duckdb(DUCKDB_PATH)
           pipeline_name = "islandmart_postgres"
           file_format = None

       pipeline = dlt.pipeline(
           pipeline_name=pipeline_name,
           destination=destination,
           dataset_name="raw_islandmart",
       )

       logger.info("Starting load to %s (refresh=%s)", args.destination, args.refresh)
       try:
           load_info = pipeline.run(
               islandmart_source(),
               loader_file_format=file_format,
               refresh="drop_sources" if args.refresh else None,
           )
       except Exception:
           logger.exception("Load failed")
           raise
       logger.info(load_info)

       normalize = pipeline.last_trace.last_normalize_info
       logger.info("Rows loaded per table: %s", normalize.row_counts if normalize else {})