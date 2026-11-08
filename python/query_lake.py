"""Query IslandMart's bronze Parquet files straight from Azure storage (Azurite or ADLS Gen2) with DuckDB."""

import json
import os

import duckdb
from dotenv import load_dotenv

load_dotenv()

LAKE = "az://bronze/islandmart/raw_islandmart"


def connection_string():
    kwargs = os.getenv("DESTINATION__FILESYSTEM__KWARGS")
    if kwargs:
        return json.loads(kwargs)["connection_string"]
    name = os.environ["DESTINATION__FILESYSTEM__CREDENTIALS__AZURE_STORAGE_ACCOUNT_NAME"]
    key = os.environ["DESTINATION__FILESYSTEM__CREDENTIALS__AZURE_STORAGE_ACCOUNT_KEY"]
    return f"DefaultEndpointsProtocol=https;AccountName={name};AccountKey={key};EndpointSuffix=core.windows.net"


def main():
    con = duckdb.connect()
    con.sql("INSTALL azure; LOAD azure;")
    con.sql(f"CREATE SECRET lake (TYPE azure, CONNECTION_STRING '{connection_string()}')")

    print("Rows per table in bronze:")
    for table in ["products", "customers", "sales"]:
        rows = con.sql(f"SELECT count(*) FROM read_parquet('{LAKE}/{table}/*.parquet')").fetchone()[0]
        print(f"  {table}: {rows}")

    print("\nCustomer rows vs unique customers (append keeps every version):")
    con.sql(f"""
        SELECT count(*) AS rows, count(DISTINCT customer_id) AS unique_customers
        FROM read_parquet('{LAKE}/customers/*.parquet')
    """).show()

    print("Monthly revenue, read straight from the lake:")
    con.sql(f"""
        SELECT date_trunc('month', sale_date) AS month,
               round(sum(quantity * unit_price), 2) AS revenue_mur
        FROM read_parquet('{LAKE}/sales/*.parquet')
        GROUP BY month
        ORDER BY month
    """).show()


if __name__ == "__main__":
    main()