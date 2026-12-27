"""Embed product descriptions with a local model and store them in Postgres (pgvector) for semantic search."""
import os
from datetime import datetime, timezone

import duckdb
from sqlalchemy import text

from common import engine

DUCKDB_PATH = os.getenv("DUCKDB_PATH", "warehouse/islandmart.duckdb")
MODEL_NAME = "all-MiniLM-L6-v2"
EARLIEST = datetime(1900, 1, 1, tzinfo=timezone.utc)

CREATE_TABLE = """
CREATE TABLE IF NOT EXISTS product_embeddings (
    product_id   integer primary key,
    title        text not null,
    description  text not null,
    updated_at   timestamptz not null,
    model_name   text not null,
    embedding    vector(384) not null,
    embedded_at  timestamptz not null default now()
)
"""

WATERMARK_SQL = """
SELECT max(updated_at) AS watermark FROM product_embeddings WHERE model_name = :model_name
"""

CHANGED_PRODUCTS_SQL = """
SELECT product_id, title, description, updated_at
FROM main.stg_dummyjson__products
WHERE updated_at >= ?
"""

UPSERT_SQL = """
INSERT INTO product_embeddings (product_id, title, description, updated_at, model_name, embedding)
VALUES (:product_id, :title, :description, :updated_at, :model_name, CAST(:embedding AS vector))
ON CONFLICT (product_id) DO UPDATE SET
    title       = excluded.title,
    description = excluded.description,
    updated_at  = excluded.updated_at,
    model_name  = excluded.model_name,
    embedding   = excluded.embedding,
    embedded_at = now()
"""


def ensure_table(conn):
    conn.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
    conn.execute(text(CREATE_TABLE))


def get_watermark(conn, model_name):
    return conn.execute(text(WATERMARK_SQL), {"model_name": model_name}).scalar()


def read_changed_products(duckdb_path, since):
    with duckdb.connect(duckdb_path, read_only=True) as con:
        return con.execute(CHANGED_PRODUCTS_SQL, [since]).fetchall()


def to_text(title, description):
    return f"{title}. {description}"


def to_vector_literal(vector):
    return "[" + ",".join(str(float(x)) for x in vector) + "]"


def embed_and_upsert(conn, products, embed, model_name):
    """Embed (product_id, title, description, updated_at) rows and upsert them; returns how many."""
    if not products:
        return 0
    vectors = embed([to_text(title, description) for _, title, description, _ in products])
    rows = [
        {
            "product_id": product_id,
            "title": title,
            "description": description,
            "updated_at": updated_at,
            "model_name": model_name,
            "embedding": to_vector_literal(vector),
        }
        for (product_id, title, description, updated_at), vector in zip(products, vectors)
    ]
    conn.execute(text(UPSERT_SQL), rows)
    return len(rows)


def main():
    from sentence_transformers import SentenceTransformer

    model = SentenceTransformer(MODEL_NAME)
    with engine.begin() as conn:
        ensure_table(conn)
        watermark = get_watermark(conn, MODEL_NAME)
        products = read_changed_products(DUCKDB_PATH, watermark or EARLIEST)
        count = embed_and_upsert(conn, products, model.encode, MODEL_NAME)
    print(f"Watermark was {watermark}. Embedded {count} new or changed products with {MODEL_NAME}.")


if __name__ == "__main__":
    main()