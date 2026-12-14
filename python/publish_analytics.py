"""Publish only approved, PII-free tables to a separate DuckDB file for analysts; raw tables with personal data stay in the pipeline's warehouse."""

from pathlib import Path

import duckdb

PIPELINE_DB = "warehouse/islandmart.duckdb"
ANALYTICS_DB = Path("warehouse/islandmart_analytics.duckdb")
APPROVED = ["dim_customer", "dim_product", "dim_store", "dim_date", "fct_orders"]
PII_COLUMNS = ["email", "phone", "first_name", "last_name"]


def publish(pipeline_db, analytics_db, approved, pii_columns=PII_COLUMNS):
    """Copy the approved tables to analytics_db; publish nothing if any copied column looks like PII."""
    analytics_db = Path(analytics_db)
    temp_db = analytics_db.with_suffix(".tmp.duckdb")
    temp_db.unlink(missing_ok=True)
    con = duckdb.connect(str(temp_db))
    con.sql(f"ATTACH '{pipeline_db}' AS pipeline (READ_ONLY)")
    for table in approved:
        con.sql(f"CREATE TABLE {table} AS SELECT * FROM pipeline.main.{table}")
    con.sql("DETACH pipeline")
    leaks = con.sql(
        "SELECT table_name, column_name FROM information_schema.columns WHERE column_name IN "
        + str(tuple(pii_columns))
    ).fetchall()
    con.close()

    if leaks:
        temp_db.unlink()
        raise SystemExit(f"PII found, nothing published: {leaks}")
    temp_db.replace(analytics_db)


if __name__ == "__main__":
    publish(PIPELINE_DB, ANALYTICS_DB, APPROVED)
    print(f"Published {len(APPROVED)} approved tables to {ANALYTICS_DB}; PII column check passed.")
