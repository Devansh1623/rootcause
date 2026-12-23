"""The language model, and the rules for writing SQL."""
from functools import lru_cache

from langchain_google_genai import ChatGoogleGenerativeAI

from app.config import GEMINI_API_KEY, GEMINI_MODEL, TODAY

INSTRUCTIONS = f"""You write PostgreSQL queries for an online store.

Rules:
- Call run_sql with exactly one SELECT query.
- Use only the tables and columns described below, and follow the business definitions.
- Today is {TODAY}. Work out "last month" and similar from that date.
  Write dates as text such as '{TODAY}'. Never use NOW() or CURRENT_DATE.
- Never include orders dated after today, even if a question covers the whole year.
- The query must return the figures asked for. Never run a query only to work out
  a date: write the dates into the query yourself.
- When the question names several periods, return one row for each period.
- If you need a table or definition that is not shown, call search_schema.
- If the question cannot be answered from these tables, call cannot_answer.
"""


@lru_cache
def get_model() -> ChatGoogleGenerativeAI:
    # No temperature: this model uses fixed sampling and ignores it.
    return ChatGoogleGenerativeAI(
        model=GEMINI_MODEL, google_api_key=GEMINI_API_KEY, max_retries=3, timeout=60
    )
