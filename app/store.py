"""The app's own records, written as app_rw. It cannot touch the store tables."""
import psycopg

from app.config import DAILY_CAP, DATABASE_URL_APP
from app.guardrails import mask_text


def _connect() -> psycopg.Connection:
    return psycopg.connect(DATABASE_URL_APP, connect_timeout=15, prepare_threshold=None)


def take_question_slot() -> bool:
    """Count one question for today. False means the daily cap is used up."""
    # One statement, so two visitors at the same moment cannot both take the last slot.
    sql = """
    INSERT INTO app.usage AS u (day, questions) VALUES (CURRENT_DATE, 1)
    ON CONFLICT (day) DO UPDATE SET questions = u.questions + 1
    WHERE u.questions < %(cap)s
    RETURNING questions
    """
    with _connect() as connection:
        return connection.execute(sql, {"cap": DAILY_CAP}).fetchone() is not None


def log_question(question: str, kind: str, answered: bool, seconds: float) -> None:
    with _connect() as connection:
        connection.execute(
            "INSERT INTO app.query_log (question, kind, answered, seconds) VALUES (%s, %s, %s, %s)",
            (mask_text(question), kind, answered, seconds),
        )
