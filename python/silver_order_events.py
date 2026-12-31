"""Order events, bronze -> silver: remove duplicate events, fix types, drop unknown stages, and write one Parquet file per day to the lake's silver layer."""
import io
import json
import os

import duckdb
import pyarrow.parquet as pq
from dotenv import load_dotenv

load_dotenv()
BRONZE = "az://bronze/islandmart/order_events/*/*.parquet"
SILVER_CONTAINER = "silver"
SILVER_PREFIX = "islandmart/order_events"
STAGES = ("ordered", "packed", "shipped", "out_for_delivery", "delivered")

CLEAN_SQL = """
SELECT
    CAST(event_id AS VARCHAR)        AS event_id,
    CAST(order_id AS BIGINT)         AS order_id,
    CAST(store_id AS INTEGER)        AS store_id,
    CAST(stage AS VARCHAR)           AS stage,
    CAST(event_time AS TIMESTAMPTZ)  AS event_time,
    CAST(timezone('UTC', CAST(event_time AS TIMESTAMPTZ)) AS DATE) AS event_date
FROM {source}
WHERE stage IN {stages}
QUALIFY row_number() OVER (PARTITION BY event_id ORDER BY event_time) = 1
ORDER BY event_time
"""


def clean_events(con, source):
    """One row per event_id, proper types, known stages only."""
    return con.sql(CLEAN_SQL.format(source=source, stages=STAGES)).to_arrow_table()


def split_by_day(table):
    """{day: rows of that day}, so each day becomes its own file."""
    days = {}
    for day in sorted(set(table.column("event_date").to_pylist())):
        mask = [d == day for d in table.column("event_date").to_pylist()]
        days[day.isoformat()] = table.filter(mask)
    return days


def to_parquet(table):
    buffer = io.BytesIO()
    pq.write_table(table, buffer)
    return buffer.getvalue()


def main():
    from azure.storage.blob import BlobServiceClient

    connection_string = json.loads(os.environ["DESTINATION__FILESYSTEM__KWARGS"])["connection_string"]
    con = duckdb.connect()
    con.sql("INSTALL azure")
    con.sql("LOAD azure")
    con.sql(f"CREATE SECRET lake (TYPE azure, CONNECTION_STRING '{connection_string}')")

    raw = con.sql(f"SELECT count(*) FROM read_parquet('{BRONZE}')").fetchone()[0]
    con.sql(f"CREATE VIEW bronze_events AS SELECT * FROM read_parquet('{BRONZE}')")
    table = clean_events(con, "bronze_events")

    container = BlobServiceClient.from_connection_string(connection_string).get_container_client(SILVER_CONTAINER)
    for day, rows in split_by_day(table).items():
        container.upload_blob(f"{SILVER_PREFIX}/event_date={day}/events.parquet", to_parquet(rows), overwrite=True)
    print(f"Bronze rows: {raw}. Silver events after removing duplicates and unknown stages: {table.num_rows}")


if __name__ == "__main__":
    main()