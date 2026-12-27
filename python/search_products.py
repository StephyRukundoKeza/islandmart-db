"""Semantic search over products: embed a question and return the closest product descriptions from pgvector."""
import sys

from sqlalchemy import text

from common import engine
from embed_products import MODEL_NAME, to_vector_literal

SEARCH_SQL = """
SELECT
    product_id,
    title,
    1 - (embedding <=> CAST(:query AS vector)) AS similarity
FROM product_embeddings
WHERE model_name = :model_name
ORDER BY embedding <=> CAST(:query AS vector)
LIMIT :k
"""


def search(conn, query_vector, model_name, k=5):
    params = {"query": to_vector_literal(query_vector), "model_name": model_name, "k": k}
    return conn.execute(text(SEARCH_SQL), params).fetchall()


def main():
    from sentence_transformers import SentenceTransformer

    question = " ".join(sys.argv[1:]) or "something to make my eyelashes longer"
    model = SentenceTransformer(MODEL_NAME)
    with engine.connect() as conn:
        results = search(conn, model.encode(question), MODEL_NAME)
    print(f"Question: {question}\n")
    for product_id, title, similarity in results:
        print(f"{similarity:.2f}  {title}  (product {product_id})")


if __name__ == "__main__":
    main()