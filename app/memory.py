"""Lessons saved from corrections.

An admin's correction is stored for everyone. A visitor's correction only lasts
for their own session, so a stranger cannot change other people's answers.
"""
import hmac

import psycopg

from app.config import ADMIN_PASSWORD, DATABASE_URL_APP
from app.rag import embed_documents, to_vector

SAVE = """
INSERT INTO app.documents (kind, name, content, embedding)
VALUES ('lesson', %(name)s, %(content)s, %(vector)s::vector)
ON CONFLICT (kind, name) DO UPDATE SET content = EXCLUDED.content, embedding = EXCLUDED.embedding
"""


def lesson_text(question: str, note: str) -> str:
    return f'When asked "{question}": {note.strip()}'


def is_admin(password: str) -> bool:
    # compare_digest takes the same time however many letters match.
    return bool(ADMIN_PASSWORD) and hmac.compare_digest(password.encode(), ADMIN_PASSWORD.encode())


def save_lesson(question: str, note: str) -> None:
    """Store a lesson. It is found later by how similar the new question is to this one."""
    vector = to_vector(embed_documents([(question, question)])[0])
    with psycopg.connect(DATABASE_URL_APP, connect_timeout=15, prepare_threshold=None) as connection:
        with connection.transaction():
            connection.execute("SET LOCAL search_path TO app, public")
            connection.execute(SAVE, {"name": question, "content": lesson_text(question, note), "vector": vector})
