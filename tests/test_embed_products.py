"""Tests for embed_products.py with a fake embedder and a tiny DuckDB file: no model, no Postgres needed."""
from datetime import datetime, timezone

import duckdb
import pytest

from embed_products import embed_and_upsert, read_changed_products, to_text, to_vector_literal


def fake_embed(texts):
    """Stands in for the model: one short, predictable vector per text."""
    return [[float(len(t)), 0.5, -1.0] for t in texts]


class FakeConnection:
    """Records what would be sent to Postgres instead of sending it."""

    def __init__(self):
        self.calls = []

    def execute(self, statement, rows):
        self.calls.append(rows)


def test_to_text_joins_title_and_description():
    assert to_text("Mascara", "Longer lashes.") == "Mascara. Longer lashes."


def test_to_vector_literal_is_pgvector_text():
    assert to_vector_literal([1, 0.5, -2]) == "[1.0,0.5,-2.0]"


def test_embed_and_upsert_builds_one_row_per_product():
    when = datetime(2026, 5, 1, tzinfo=timezone.utc)
    products = [(1, "Mascara", "Longer lashes.", when), (2, "Tea", "Vanilla tea.", when)]
    conn = FakeConnection()

    count = embed_and_upsert(conn, products, fake_embed, "test-model")

    assert count == 2
    rows = conn.calls[0]
    assert [r["product_id"] for r in rows] == [1, 2]
    assert rows[0]["model_name"] == "test-model"
    assert rows[0]["embedding"] == to_vector_literal(fake_embed(["Mascara. Longer lashes."])[0])


def test_nothing_changed_means_nothing_sent():
    conn = FakeConnection()

    assert embed_and_upsert(conn, [], fake_embed, "test-model") == 0
    assert conn.calls == []


@pytest.fixture
def staging_db(tmp_path):
    """A tiny warehouse with three products updated on different days."""
    path = tmp_path / "warehouse.duckdb"
    con = duckdb.connect(str(path))
    con.sql("""
        CREATE TABLE main.stg_dummyjson__products AS
        SELECT * FROM (VALUES
            (1, 'Old', 'Updated in January.', TIMESTAMPTZ '2026-01-01 00:00:00+00'),
            (2, 'Edge', 'Updated exactly at the watermark.', TIMESTAMPTZ '2026-06-01 00:00:00+00'),
            (3, 'New', 'Updated in July.', TIMESTAMPTZ '2026-07-01 00:00:00+00')
        ) AS t(product_id, title, description, updated_at)
    """)
    con.close()
    return str(path)


def test_reads_only_products_at_or_after_the_watermark(staging_db):
    watermark = datetime(2026, 6, 1, tzinfo=timezone.utc)

    products = read_changed_products(staging_db, watermark)

    assert sorted(p[0] for p in products) == [2, 3]