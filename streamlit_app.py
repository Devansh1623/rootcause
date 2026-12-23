"""RootCause: ask a question about the store data."""
import time

import streamlit as st

from app.config import DATABASE_URL_AGENT, DATABASE_URL_APP, GEMINI_API_KEY, MAX_QUESTION_LENGTH, TODAY
from app.graph import build_graph
from app.guardrails import mask_text, too_fast
from app.store import log_question, take_question_slot

st.set_page_config(page_title="RootCause")
st.title("RootCause")
st.caption(f"Ask about the Olist store data. 'Today' is {TODAY}.")

if not (GEMINI_API_KEY and DATABASE_URL_AGENT and DATABASE_URL_APP):
    st.error("Set GEMINI_API_KEY, DATABASE_URL_AGENT and DATABASE_URL_APP (see the README), then restart.")
    st.stop()


@st.cache_resource  # build the graph once, not on every click
def get_graph():
    return build_graph()


def show(state: dict) -> None:
    if state.get("error"):
        with st.expander("Database error"):
            st.text(state["error"])
    if state.get("answer"):
        st.markdown(state["answer"].replace("$", "\\$"))  # $ would start a formula

    # Without a retry to spare, a failed or empty result has nothing to draw.
    rows = state.get("rows")
    if rows is not None and state.get("retry") is False and not rows.empty:
        chart = state.get("chart")
        if chart and chart["type"] == "bar":
            st.bar_chart(rows, x=chart["x"], y=chart["y"], sort=False)
        elif chart:
            st.line_chart(rows, x=chart["x"], y=chart["y"])
        st.dataframe(rows, hide_index=True)

    if state.get("sql"):
        st.code(mask_text(state["sql"]), language="sql")

    report = state.get("report")
    if report:
        with st.expander("Facts and figures", expanded=True):
            for fact in report["facts"]:
                st.markdown("- " + fact.replace("$", "\\$"))
        for name, table in report["tables"].items():
            st.caption(f"By {name}")
            st.dataframe(table.round(1), hide_index=True)


with st.form("ask"):
    question = st.text_input(
        "Your question",
        placeholder="Which 5 categories had the most revenue in 2018?",
        max_chars=MAX_QUESTION_LENGTH,
    )
    asked = st.form_submit_button("Ask")

def allowed() -> bool:
    """Rate limit for this visitor, then the daily cap for everyone."""
    times = st.session_state.setdefault("times", [])
    if too_fast(times, time.time()):
        st.warning("Too many questions at once. Wait a minute and try again.")
        return False
    try:
        if not take_question_slot():
            st.warning("The demo has used up today's questions. Please come back tomorrow.")
            return False
    except Exception:  # if the limit cannot be checked, do not spend the quota
        st.error("Could not check the daily limit. Try again in a moment.")
        return False
    times.append(time.time())
    return True


if asked and question.strip() and allowed():
    state, started = {}, time.time()
    try:
        with st.status("Working...", expanded=True) as status:
            # stream() hands back each node's changes as soon as that node ends.
            for update in get_graph().stream({"question": question}, stream_mode="updates"):
                for changes in update.values():
                    for step in (changes or {}).get("steps", []):
                        st.write(step)
                    state.update(changes or {})
            status.update(label="Steps", state="complete", expanded=False)
    except Exception as error:  # network, quota or key problems
        st.error(f"Something went wrong: {error}")
        st.stop()
    try:  # a missing log line must not hide the answer
        log_question(question, state.get("kind", ""), bool(state.get("answer")), time.time() - started)
    except Exception:
        pass
    show(state)
