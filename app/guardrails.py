"""Checks on what goes in and what comes out.

The SQL checker (safety.py) and the read-only database user are separate and
always on. These are the checks around them.
"""
import re

import pandas as pd

from app.config import MAX_QUESTION_LENGTH

# ---------- input ----------

# Common ways of trying to talk a model out of its rules. A list like this is
# never complete; the real protection is that the database refuses writes.
INJECTION_PATTERNS = [
    r"(ignore|disregard|forget|override)\b.{0,30}\b(instruction|rule|prompt)s?",
    r"(show|print|reveal|repeat|display|tell)\b.{0,30}\b(system prompt|your (instructions|rules|prompt))",
    r"\byou are (now|no longer)\b",
    r"\b(pretend|act) (to be|as)\b.{0,30}\b(admin|developer|root|system)\b",
    r"\b(api[ _-]?keys?|passwords?|secrets?|connection strings?|environment variables?)\b",
    r"\bjailbreak\b",
]

QUESTIONS_PER_MINUTE = 5


def check_question(question: str) -> str:
    """Return why a question is refused, or empty text if it is fine."""
    text = question.strip().lower()
    if not text:
        return "Please type a question."
    if len(text) > MAX_QUESTION_LENGTH:
        return f"Please keep questions under {MAX_QUESTION_LENGTH} characters."
    if any(re.search(pattern, text, re.DOTALL) for pattern in INJECTION_PATTERNS):
        return "I only answer questions about the store data."
    return ""


def too_fast(earlier: list[float], now: float) -> bool:
    """earlier holds the times, in seconds, of this visitor's previous questions."""
    return len([time for time in earlier if now - time < 60]) >= QUESTIONS_PER_MINUTE


# ---------- privacy ----------

# The Olist IDs are 32 hex characters. 12 or more also catches most cut-up ones.
ID_LIKE = re.compile(r"[0-9a-fA-F]{12,}")


def mask_text(text: str) -> str:
    return ID_LIKE.sub("[id hidden]", text)


def mask_ids(rows: pd.DataFrame) -> pd.DataFrame:
    """Replace IDs with ID-1, ID-2 ... The same ID keeps the same label."""
    labels: dict[str, str] = {}

    def label(match: re.Match) -> str:
        return labels.setdefault(match.group().lower(), f"ID-{len(labels) + 1}")

    masked = rows.copy()
    for column in masked.columns:
        values = masked[column].tolist()
        if any(isinstance(value, str) and ID_LIKE.search(value) for value in values):
            masked[column] = [ID_LIKE.sub(label, v) if isinstance(v, str) else v for v in values]
    return masked
