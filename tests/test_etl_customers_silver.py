"""Tests for the customers ETL: personal data is masked before anything is written. No Postgres or lake needed."""
import hashlib
import io

import duckdb
import pyarrow.parquet as pq
import pytest

from etl_customers_silver import assert_no_pii, mask_customers, to_parquet

SALT = "test-salt"


@pytest.fixture
def con():
    """A tiny in-memory stand-in for the Postgres customers table, with one customer updated twice."""
    con = duckdb.connect()
    con.sql("""
        CREATE TABLE customers AS SELECT * FROM (VALUES
            (1, 'Aisha', 'Appadoo', '  Aisha.Appadoo1@Example.MU ', '+230 5000001', '1 Royal Road, Curepipe',
             ' Curepipe ', 'Plaines Wilhems', 'Gold', TIMESTAMPTZ '2026-01-01 00:00:00+00'),
            (1, 'Aisha', 'Appadoo', 'aisha.appadoo1@example.mu', '+230 5000001', '9 La Paix Street, Moka',
             'Moka', 'Moka', 'Gold', TIMESTAMPTZ '2026-06-01 00:00:00+00'),
            (2, 'Ravi', 'Chung', 'ravi.chung2@example.mu', '+230 5000002', '5 Avenue Victoria, Flacq',
             'Flacq', 'Flacq', 'Bronze', TIMESTAMPTZ '2026-03-01 00:00:00+00')
        ) AS t(customer_id, first_name, last_name, email, phone, address, town, district, loyalty_tier, updated_at)
    """)
    return con


def test_personal_data_never_leaves(con):
    table = mask_customers(con, "customers", SALT)

    assert table.column_names == ["customer_id", "email_hash", "town", "district", "loyalty_tier", "updated_at"]


def test_hash_matches_the_dbt_formula(con):
    rows = {r["customer_id"]: r for r in mask_customers(con, "customers", SALT).to_pylist()}

    expected = hashlib.sha256((SALT + "aisha.appadoo1@example.mu").encode()).hexdigest()
    assert rows[1]["email_hash"] == expected


def test_one_row_per_customer_keeps_the_newest(con):
    rows = mask_customers(con, "customers", SALT).to_pylist()

    assert [r["customer_id"] for r in rows] == [1, 2]
    assert rows[0]["town"] == "Moka"


def test_a_pii_column_stops_everything():
    with pytest.raises(SystemExit):
        assert_no_pii(["customer_id", "Email"])


def test_parquet_keeps_every_row(con):
    table = mask_customers(con, "customers", SALT)

    assert pq.read_table(io.BytesIO(to_parquet(table))).num_rows == 2