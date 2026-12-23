"""Embeddings: turn text into vectors so we can search by meaning."""
import sys

import psycopg
from google import genai
from google.genai import types

from app.config import DATABASE_URL_APP, EMBEDDING_MODEL, EMBEDDING_SIZE, GEMINI_API_KEY


def _embed(texts: list[str]) -> list[list[float]]:
    client = genai.Client(api_key=GEMINI_API_KEY)
    # Each text needs its own Content object. Given a plain list of strings,
    # this model returns one combined embedding.
    contents = [types.Content(parts=[types.Part(text=text)]) for text in texts]
    result = client.models.embed_content(
        model=EMBEDDING_MODEL,
        contents=contents,
        config=types.EmbedContentConfig(output_dimensionality=EMBEDDING_SIZE),
    )
    if len(result.embeddings) != len(texts):
        raise RuntimeError("Expected one embedding per text.")
    return [embedding.values for embedding in result.embeddings]


# The model is told whether a text is something stored or a search for it.
def embed_documents(documents: list[tuple[str, str]]) -> list[list[float]]:
    """documents is a list of (title, text)."""
    return _embed([f"title: {title} | text: {text}" for title, text in documents])


def embed_query(question: str) -> list[float]:
    return _embed([f"task: search result | query: {question}"])[0]


def to_vector(values: list[float]) -> str:
    """pgvector reads a vector written as '[0.1,0.2,...]'."""
    return "[" + ",".join(str(value) for value in values) + "]"


# <=> is pgvector's cosine distance: 0 means same direction, so smallest is closest.
SEARCH = """
SELECT name, content, 1 - (embedding <=> %(vector)s::vector) AS similarity
FROM app.documents
WHERE kind = %(kind)s
ORDER BY embedding <=> %(vector)s::vector
LIMIT %(limit)s
"""

HOW_MANY = {"table": 4, "definition": 4, "example": 2, "lesson": 3, "document": 3}


def search(question: str) -> dict[str, list[tuple[str, str, float]]]:
    """The closest tables, definitions and examples, as (name, content, similarity)."""
    vector = to_vector(embed_query(question))  # one embedding, used for all three
    found = {}
    with psycopg.connect(DATABASE_URL_APP, connect_timeout=15, prepare_threshold=None) as connection:
        with connection.transaction():
            connection.execute("SET LOCAL search_path TO app, public")
            for kind, limit in HOW_MANY.items():
                parameters = {"vector": vector, "kind": kind, "limit": limit}
                found[kind] = connection.execute(SEARCH, parameters).fetchall()
    return found


if __name__ == "__main__":
    # Try it: python -m app.rag "Which state has the most repeat buyers?"
    for kind, rows in search(" ".join(sys.argv[1:])).items():
        for name, _, similarity in rows:
            print(f"{kind:10} {similarity:.3f}  {name}")
