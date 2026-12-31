"""Check the silver customers: no personal data, and each customer has the same email hash as the history in dbt's customer snapshot."""
import json
import os

import duckdb
from dotenv import load_dotenv

load_dotenv()
SILVER = "az://silver/islandmart/customers/customers.parquet"


def main():
    con = duckdb.connect()
    con.sql("INSTALL azure")
    con.sql("LOAD azure")
    connection_string = json.loads(os.environ["DESTINATION__FILESYSTEM__KWARGS"])["connection_string"]
    con.sql(f"CREATE SECRET lake (TYPE azure, CONNECTION_STRING '{connection_string}')")
    con.sql("ATTACH 'warehouse/islandmart.duckdb' AS islandmart (READ_ONLY)")

    print("Silver columns:", [row[0] for row in con.sql(f"DESCRIBE SELECT * FROM read_parquet('{SILVER}')").fetchall()])
    print(con.sql(f"""
        SELECT
            count(*)                                        AS customers,
            count(*) FILTER (WHERE s.email_hash = d.email_hash) AS same_hash_as_v1,
            count(*) FILTER (WHERE s.email_hash <> d.email_hash) AS different_hash
        FROM read_parquet('{SILVER}') AS s
        JOIN islandmart.main.customers_snapshot AS d USING (customer_id)
        WHERE d.dbt_valid_to IS NULL
    """))
    rows, customers = con.sql("SELECT count(*), count(DISTINCT customer_id) FROM islandmart.main.customers_snapshot").fetchone()
    print(f"Snapshot: {rows} rows for {customers} customers")
    raw_left = con.sql(
        "SELECT count(*) FROM information_schema.tables "
        "WHERE table_catalog = 'islandmart' AND table_name = 'customers' AND table_schema LIKE 'raw_%'"
    ).fetchone()[0]
    print(f"Raw customer tables still in the warehouse: {raw_left}")


if __name__ == "__main__":
    main()
