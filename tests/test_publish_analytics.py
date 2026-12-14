"""Tests for publish_analytics.py: analysts must only ever get approved tables, and never a column that looks like PII."""

import duckdb
import pytest

from publish_analytics import publish


@pytest.fixture
def pipeline_db(tmp_path):
    """A tiny pipeline warehouse: one safe table and one raw table with real emails."""
    path = tmp_path / "pipeline.duckdb"
    con = duckdb.connect(str(path))
    con.sql("CREATE TABLE dim_customer AS SELECT 1 AS customer_id, 'a3f9' AS email_hash")
    con.sql("CREATE TABLE raw_customers AS SELECT 1 AS customer_id, 'kezia@example.com' AS email")
    con.close()
    return path


def test_publishes_only_approved_tables(pipeline_db, tmp_path):
    analytics = tmp_path / "analytics.duckdb"
    publish(pipeline_db, analytics, ["dim_customer"])
    tables = duckdb.connect(str(analytics), read_only=True).sql("SHOW TABLES").fetchall()
    assert tables == [("dim_customer",)]


def test_refuses_to_publish_a_pii_column(pipeline_db, tmp_path):
    analytics = tmp_path / "analytics.duckdb"
    with pytest.raises(SystemExit):
        publish(pipeline_db, analytics, ["dim_customer", "raw_customers"])
    assert not analytics.exists()