"""Checks on what goes in and what comes out.

The SQL checker (safety.py) and the read-only database user are separate and
always on. These are the checks around them.
"""
import numbers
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


# ---------- output ----------

# A number, with an optional %, "million" or "k" after it. "1st" and the digits
# inside names are left alone.
NUMBER = re.compile(
    r"(?<![\w.])(\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?)"
    r"(?!\d|st\b|nd\b|rd\b|th\b)"
    r"(?:\s*(%)|\s*(thousand|million|billion)\b|([kKmM])\b)?"
)
SCALE = {"thousand": 1e3, "million": 1e6, "billion": 1e9, "k": 1e3, "m": 1e6}


def _numbers_in(text: str) -> list[float]:
    return [float(match[0].replace(",", "")) for match in NUMBER.findall(text)]


def unsupported_numbers(explanation: str, texts: list[str], rows: pd.DataFrame | None = None) -> list[str]:
    """Figures in the explanation that are not in the results, the facts or the question.

    A rounded figure counts: "R$ 770,003" matches 770002.81.
    """
    known = [number for text in texts for number in _numbers_in(text)]
    if rows is not None:
        known.append(len(rows))
        for value in rows.to_numpy().ravel():
            if isinstance(value, str):
                known.extend(_numbers_in(value))
            elif pd.notna(value) and isinstance(value, numbers.Number):
                known.append(abs(float(value)))

    missing = []
    text = re.sub(r"\bID-\d+\b|\[[\d, ]+\]", "", explanation)  # ID labels and citation marks
    for match in NUMBER.finditer(text):
        figure, percent, word, letter = match.groups()
        scale = SCALE.get((word or letter or "").lower(), 1)
        value = float(figure.replace(",", "")) * scale
        # Half of the last digit shown: 28.5 may stand for 28.45 to 28.55.
        decimals = len(figure.split(".")[1]) if "." in figure else 0
        tolerance = 0.5 * 10 ** -decimals * scale + 1e-9
        candidates = known + [number * 100 for number in known] if percent else known
        if not any(abs(candidate - value) <= tolerance for candidate in candidates):
            missing.append(match.group().strip())
    return missing
