"""RootCause prototype: ask a question, see the SQL and the result."""
import streamlit as st

from app.config import DB_PATH, GEMINI_API_KEY, MAX_QUESTION_LENGTH, TODAY
from app.db import run_query
from app.llm import question_to_sql
from app.safety import UnsafeSQL

st.set_page_config(page_title="RootCause")
st.title("RootCause")
st.caption(f"Ask about the Olist store data. 'Today' is {TODAY}.")

if not DB_PATH.exists():
    st.error("No database yet. Run: python scripts/load_sqlite.py")
    st.stop()
if not GEMINI_API_KEY:
    st.error("Add GEMINI_API_KEY to the .env file, then stop and start the app again.")
    st.stop()

with st.form("ask"):
    question = st.text_input(
        "Your question",
        placeholder="Which 5 categories had the most revenue in 2018?",
        max_chars=MAX_QUESTION_LENGTH,
    )
    asked = st.form_submit_button("Ask")

if asked and question.strip():
    try:
        with st.spinner("Writing SQL..."):
            sql = question_to_sql(question)
    except Exception as error:  # network, quota or key problems
        st.error(f"The model call failed: {error}")
        st.stop()

    if sql == "CANNOT_ANSWER":
        st.warning("I can't answer that from the store data.")
        st.stop()

    try:
        safe_sql, result = run_query(sql)
    except UnsafeSQL as error:
        st.error(f"Refused: {error}")
        st.code(sql, language="sql")
        st.stop()
    except Exception as error:  # the SQL was safe but did not work
        st.error(f"The query failed: {error}")
        st.code(sql, language="sql")
        st.stop()

    st.code(safe_sql, language="sql")
    st.dataframe(result, hide_index=True)
