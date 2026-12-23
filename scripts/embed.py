"""Embed the files in knowledge/ (and its documents) and store them with pgvector.

Run after setup_roles.py, and again whenever knowledge/ changes:
    python scripts/embed.py
"""
import os
import sys
from pathlib import Path

import psycopg
import yaml

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.config import DATABASE_URL_APP, EMBEDDING_SIZE  # noqa: E402  (also loads .env)
from app.documents import all_chunks  # noqa: E402
from app.rag import embed_documents, to_vector  # noqa: E402

TABLE = f"""
CREATE TABLE IF NOT EXISTS app.documents (
    id        bigserial PRIMARY KEY,
    kind      text NOT NULL,          -- table, definition, example, document or lesson
    name      text NOT NULL,
    content   text NOT NULL,          -- what the model is shown
    embedding vector({EMBEDDING_SIZE}) NOT NULL,
    UNIQUE (kind, name)
);
-- HNSW is an index for finding near vectors. vector_cosine_ops means
-- "near" is measured by the angle between them.
CREATE INDEX IF NOT EXISTS idx_documents_embedding
    ON app.documents USING hnsw (embedding vector_cosine_ops);
"""


def load(name: str) -> list[dict]:
    return yaml.safe_load((ROOT / "knowledge" / f"{name}.yaml").read_text(encoding="utf-8"))


def collect() -> list[tuple[str, str, str, str]]:
    """Every entry as (kind, name, text to search by, content to show)."""
    entries = []
    for kind, file in (("table", "tables"), ("definition", "definitions")):
        for item in load(file):
            entries.append((kind, item["name"], item["text"].strip(), item["text"].strip()))
    for item in load("examples"):
        content = f"Question: {item['question']}\nSQL:\n{item['sql'].strip()}"
        # An example is found by its question, not by its SQL.
        entries.append(("example", item["question"], item["question"], content))
    for source, text in all_chunks():
        entries.append(("document", source, text, text))
    return entries


def main() -> None:
    owner_url = os.getenv("DATABASE_URL_OWNER")
    if not (owner_url and DATABASE_URL_APP):
        raise SystemExit("Set DATABASE_URL_OWNER and DATABASE_URL_APP in .env first.")

    # Only the database owner may add an extension.
    with psycopg.connect(owner_url) as connection:
        connection.execute("CREATE EXTENSION IF NOT EXISTS vector")

    entries = collect()
    vectors = embed_documents([(name, text) for _, name, text, _ in entries])

    with psycopg.connect(DATABASE_URL_APP, prepare_threshold=None) as connection:
        connection.execute("SET search_path TO app, public")
        connection.execute(TABLE)
        # Delete and insert in one transaction, so search never sees a half-filled table.
        connection.execute("DELETE FROM app.documents WHERE kind IN ('table', 'definition', 'example', 'document')")
        for (kind, name, _, content), vector in zip(entries, vectors):
            connection.execute(
                "INSERT INTO app.documents (kind, name, content, embedding) VALUES (%s, %s, %s, %s::vector)",
                (kind, name, content, to_vector(vector)),
            )
        for kind, count in connection.execute(
                "SELECT kind, COUNT(*) FROM app.documents GROUP BY kind ORDER BY kind"):
            print(f"{kind}: {count}")


if __name__ == "__main__":
    main()
