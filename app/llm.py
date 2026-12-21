"""The language model, and the instructions for writing SQL."""
from functools import lru_cache

from langchain_core.messages import HumanMessage, SystemMessage
from langchain_google_genai import ChatGoogleGenerativeAI

from app.config import GEMINI_API_KEY, GEMINI_MODEL, TODAY
from app.context import build_context

INSTRUCTIONS = f"""You write PostgreSQL queries for an online store.

Rules:
- Write exactly one SELECT query and nothing else.
- Use only the tables and columns described below, and follow the business definitions.
- Today is {TODAY}. Work out "last month" and similar from that date.
- When the question names several periods, return one row for each period.
- If the question cannot be answered from these tables, reply with exactly: CANNOT_ANSWER
"""


@lru_cache
def get_model() -> ChatGoogleGenerativeAI:
    # No temperature: this model uses fixed sampling and ignores it.
    return ChatGoogleGenerativeAI(
        model=GEMINI_MODEL, google_api_key=GEMINI_API_KEY, max_retries=3, timeout=60
    )


def question_to_sql(question: str) -> str:
    system = INSTRUCTIONS + "\n" + build_context(question)
    reply = get_model().invoke([SystemMessage(system), HumanMessage(question)])
    return clean_sql(reply.text)


def clean_sql(text: str) -> str:
    """Models often wrap SQL in ``` fences. Remove them."""
    text = text.strip()
    if text.startswith("```"):
        text = text.strip("`").strip()
        if text.lower().startswith(("sql", "postgresql")):
            text = text.split("\n", 1)[-1]
    return text.strip()
