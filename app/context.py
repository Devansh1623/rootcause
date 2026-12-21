"""Decide what the model is told about the database for one question."""
import yaml

from app.config import ROOT, USE_CONTEXT
from app.rag import search

# Almost every question needs these two, so they are always included.
CORE_TABLES = ["orders", "order_items"]


def table_descriptions() -> dict[str, str]:
    entries = yaml.safe_load((ROOT / "knowledge" / "tables.yaml").read_text(encoding="utf-8"))
    return {entry["name"]: entry["text"].strip() for entry in entries}


def build_context(question: str) -> str:
    """Retrieval-augmented generation: fetch what is relevant, then ask."""
    tables = table_descriptions()

    # With context switched off the model gets the table list and nothing else,
    # so we can measure how much retrieval and definitions help.
    if not USE_CONTEXT:
        return "TABLES\n" + "\n".join(tables.values())

    found = search(question)
    names = CORE_TABLES + [name for name, _, _ in found["table"] if name not in CORE_TABLES]
    parts = ["TABLES"] + [tables[name] for name in names]
    parts += ["OTHER TABLES (ask for them if needed): " + ", ".join(t for t in tables if t not in names)]
    parts += ["BUSINESS DEFINITIONS"] + [content for _, content, _ in found["definition"]]
    parts += ["EXAMPLES"] + [content for _, content, _ in found["example"]]
    return "\n".join(parts)
