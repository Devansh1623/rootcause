"""RootCause: ask a question about the store data."""
import streamlit as st

from app.config import DATABASE_URL_AGENT, GEMINI_API_KEY, MAX_QUESTION_LENGTH, TODAY
from app.graph import build_graph
from app.tools import choose_chart

st.set_page_config(page_title="RootCause")
st.title("RootCause")
st.caption(f"Ask about the Olist store data. 'Today' is {TODAY}.")

if not (GEMINI_API_KEY and DATABASE_URL_AGENT):
    st.error("Set GEMINI_API_KEY and DATABASE_URL_AGENT in .env (see the README), then restart the app.")
    st.stop()


@st.cache_resource  # build the graph once, not on every click
def get_graph():
    return build_graph()


def show(question: str, state: dict) -> None:
    if state.get("error"):
        with st.expander("Database error"):
            st.text(state["error"])
    if state.get("answer"):
        st.markdown(state["answer"].replace("$", "\\$"))  # $ would start a formula

    rows = state.get("rows")
    if rows is not None and not state.get("answer"):  # an answer replaces the table
        try:
            chart = choose_chart(question, rows)
        except Exception:  # a missing chart should not hide a good result
            chart = None
        if chart and chart["type"] == "bar":
            st.bar_chart(rows, x=chart["x"], y=chart["y"], sort=False)
        elif chart:
            st.line_chart(rows, x=chart["x"], y=chart["y"])
        st.dataframe(rows, hide_index=True)

    if state.get("sql"):
        st.code(state["sql"], language="sql")


with st.form("ask"):
    question = st.text_input(
        "Your question",
        placeholder="Which 5 categories had the most revenue in 2018?",
        max_chars=MAX_QUESTION_LENGTH,
    )
    asked = st.form_submit_button("Ask")

if asked and question.strip():
    state = {}
    try:
        with st.status("Working...", expanded=True) as status:
            # stream() hands back each node's changes as soon as that node ends.
            for update in get_graph().stream({"question": question}, stream_mode="updates"):
                for changes in update.values():
                    for step in changes.get("steps", []):
                        st.write(step)
                    state.update(changes)
            status.update(label="Steps", state="complete", expanded=False)
    except Exception as error:  # network, quota or key problems
        st.error(f"Something went wrong: {error}")
        st.stop()
    show(question, state)
