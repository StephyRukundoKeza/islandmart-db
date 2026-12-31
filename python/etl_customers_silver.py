"""Pipeline 2 (ETL): read IslandMart customers from Postgres, mask their personal data in DuckDB, and write only clean rows to the lake's silver layer."""
import io
import json
import os

import duckdb
import pyarrow.parquet as pq
from dotenv import load_dotenv

load_dotenv()
PII_COLUMNS = {"email", "phone", "first_name", "last_name", "address"}
SILVER_CONTAINER = "silver"
SILVER_PATH = "islandmart/customers/customers.parquet"

MASK_SQL = """
SELECT
    customer_id,
    sha256(concat($salt, lower(trim(email)))) AS email_hash,
    trim(town)                                AS town,
    trim(district)                            AS district,
    trim(loyalty_tier)                        AS loyalty_tier,
    updated_at
FROM {source}
QUALIFY row_number() OVER (PARTITION BY customer_id ORDER BY updated_at DESC) = 1
ORDER BY customer_id
"""


def assert_no_pii(columns):
    """Refuse to continue if any output column is personal data."""
    leaked = PII_COLUMNS & {c.lower() for c in columns}
    if leaked:
        raise SystemExit(f"Personal data in the output, nothing written: {sorted(leaked)}")


def mask_customers(con, source, salt):
    """Customers with the email hashed (same formula as dbt's hash_pii), names, phone and address dropped, one row per customer."""
    table = con.execute(MASK_SQL.format(source=source), {"salt": salt}).to_arrow_table()
    assert_no_pii(table.column_names)
    return table


def to_parquet(table):
    buffer = io.BytesIO()
    pq.write_table(table, buffer)
    return buffer.getvalue()


def main():
    from azure.storage.blob import BlobServiceClient

    os.environ["PGPASSWORD"] = os.environ["POSTGRES_PASSWORD"]   # passed separately, so errors never show it
    pg = (
        f"dbname={os.environ['POSTGRES_DB']} user={os.environ['POSTGRES_USER']} "
        f"host={os.environ.get('DB_HOST', 'localhost')} port={os.environ.get('DB_PORT', '5433')}"
    )
    con = duckdb.connect()
    con.sql("INSTALL postgres")
    con.sql("LOAD postgres")
    con.sql(f"ATTACH '{pg}' AS app (TYPE postgres, READ_ONLY)")

    table = mask_customers(con, "app.public.customers", os.environ["PII_SALT"])

    connection_string = json.loads(os.environ["DESTINATION__FILESYSTEM__KWARGS"])["connection_string"]
    container = BlobServiceClient.from_connection_string(connection_string).get_container_client(SILVER_CONTAINER)
    container.upload_blob(SILVER_PATH, to_parquet(table), overwrite=True)
    print(f"Wrote {table.num_rows} masked customers to {SILVER_CONTAINER}/{SILVER_PATH} (columns: {table.column_names})")


if __name__ == "__main__":
    main()