"""Tests for order events bronze -> silver and the Zero-ETL stock query, with tiny in-memory tables."""
import duckdb
import pytest

from silver_order_events import clean_events, split_by_day
from zero_etl_stock import running_out


@pytest.fixture
def con():
    con = duckdb.connect()
    con.sql("""
        CREATE TABLE bronze_events AS SELECT * FROM (VALUES
            ('e1', '501', '3', 'packed',  '2026-12-29T23:59:00+00:00'),
            ('e1', '501', '3', 'packed',  '2026-12-29T23:59:00+00:00'),
            ('e2', '501', '3', 'shipped', '2026-12-30T08:00:00+00:00'),
            ('e3', '502', '1', 'teleported', '2026-12-30T09:00:00+00:00')
        ) AS t(event_id, order_id, store_id, stage, event_time)
    """)
    con.sql("""
        CREATE TABLE inventory AS SELECT * FROM (VALUES (1, 10, 5), (1, 11, 500), (2, 10, 0))
        AS t(store_id, product_id, stock_qty)
    """)
    con.sql("""
        CREATE TABLE sales AS SELECT store_id, product_id, DATE '2026-10-31' - (i % 30)::INT AS sale_date, 2 AS quantity
        FROM (VALUES (1, 10), (1, 11), (2, 10)) AS p(store_id, product_id), range(60) AS r(i)
    """)
    return con


def test_duplicate_events_are_kept_once(con):
    ids = clean_events(con, "bronze_events").column("event_id").to_pylist()

    assert ids == ["e1", "e2"]


def test_unknown_stages_are_dropped(con):
    assert "teleported" not in clean_events(con, "bronze_events").column("stage").to_pylist()


def test_types_are_fixed(con):
    table = clean_events(con, "bronze_events")

    assert str(table.schema.field("order_id").type) == "int64"
    assert str(table.schema.field("event_time").type).startswith("timestamp")


def test_one_file_per_day(con):
    assert sorted(split_by_day(clean_events(con, "bronze_events"))) == ["2026-12-29", "2026-12-30"]


def test_products_about_to_run_out(con):
    rows = running_out(con, "inventory", "sales")

    assert [(r[0], r[1]) for r in rows] == [(2, 10), (1, 10)]
    assert rows[0][4] == 0.0