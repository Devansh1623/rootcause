"""Embeddings: turn text into vectors so we can search by meaning."""
from google import genai
from google.genai import types

from app.config import EMBEDDING_MODEL, EMBEDDING_SIZE, GEMINI_API_KEY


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
