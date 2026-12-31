"""Tests for load_silver_to_warehouse.py with local Parquet files instead of the lake."""
import duckdb

from load_silver_to_warehouse import load_tables


def test_silver_files_become_warehouse_tables(tmp_path):
    con = duckdb.connect()
    path = (tmp_path / "customers.parquet").as_posix()
    con.sql(f"COPY (SELECT 1 AS customer_id, 'abc' AS email_hash UNION ALL SELECT 2, 'def') TO '{path}' (FORMAT parquet)")

    counts = load_tables(con, {"customers": path})

    assert counts == {"customers": 2}
    assert con.sql("SELECT email_hash FROM silver.customers ORDER BY customer_id").fetchall() == [("abc",), ("def",)]


def test_running_again_replaces_instead_of_adding(tmp_path):
    con = duckdb.connect()
    path = (tmp_path / "customers.parquet").as_posix()
    con.sql(f"COPY (SELECT 1 AS customer_id) TO '{path}' (FORMAT parquet)")

    load_tables(con, {"customers": path})
    counts = load_tables(con, {"customers": path})

    assert counts == {"customers": 1}
