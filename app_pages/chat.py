"""Chat page: ask about the store data."""
import logging
import time

import streamlit as st

from app.config import DATABASE_URL_AGENT, DATABASE_URL_APP, GEMINI_API_KEY, MAX_QUESTION_LENGTH, TODAY
from app.graph import build_graph
from app.guardrails import check_question, mask_text, too_fast
from app.memory import is_admin, lesson_text, save_lesson
from app.store import log_question, take_question_slot

EXAMPLE_QUESTIONS = [
    "Show revenue by month in 2018",
    "Which 5 categories had the most revenue in 2018?",
    "Why did sales drop in December 2017?",
    "Why did review scores drop from January to March 2018?",
    "How long does a customer have to return an item?",
]

st.title("RootCause")
st.caption(f"Ask about the Olist store data. 'Today' is {TODAY}.")

if not (GEMINI_API_KEY and DATABASE_URL_AGENT and DATABASE_URL_APP):
    st.error("Set GEMINI_API_KEY, DATABASE_URL_AGENT and DATABASE_URL_APP (see the README), then restart.")
    st.stop()

# Streamlit reruns this file on every click, so the conversation lives in session_state.
turns = st.session_state.setdefault("turns", [])


@st.cache_resource  # build the graph once, not on every click
def get_graph():
    return build_graph()


def money_safe(text: str) -> str:
    return text.replace("$", "\\$")  # in markdown, $ would start a formula


def correction_form(question: str, key: int) -> None:
    """Let the person say what was wrong, so the next similar question goes better."""
    with st.expander("Was this wrong? Correct it"):
        with st.form(f"correct-{key}", clear_on_submit=True):
            note = st.text_input("What should it have done?", max_chars=MAX_QUESTION_LENGTH)
            password = st.text_input("Admin password (optional, saves it for everyone)", type="password")
            if not st.form_submit_button("Save correction"):
                return
        if check_question(note):  # a lesson goes into later prompts, so it is checked too
            st.warning("Write the correction as a short note about the data.")
            return
        tries = st.session_state.setdefault("password_tries", [])
        if password and not too_fast(tries, time.time()):
            tries.append(time.time())
            if is_admin(password):
                save_lesson(question, note)
                st.success("Saved. It will be used for similar questions.")
                return
            st.warning("Wrong password.")
        lessons = st.session_state.setdefault("lessons", [])
        lessons.append(lesson_text(question, note))
        st.info("Kept for your visit only.")


def show(state: dict) -> None:
    if state.get("steps"):
        with st.expander("Steps"):
            for step in state["steps"]:
                st.markdown(money_safe(step))
    if state.get("error"):
        with st.expander("Database error"):
            st.text(state["error"])
    if state.get("answer"):
        st.markdown(money_safe(state["answer"]))
    if state.get("sources"):
        with st.expander("Sources", expanded=True):
            for number, name, text in state["sources"]:
                st.markdown(f"**[{number}] {name}**")
                st.caption(money_safe(text))

    # A failed or empty result has nothing to draw.
    rows = state.get("rows")
    if rows is not None and state.get("retry") is False and not rows.empty:
        chart = state.get("chart")
        if chart and chart["type"] == "bar":
            st.bar_chart(rows, x=chart["x"], y=chart["y"], sort=False,
                         alt=f"{chart['y']} for each {chart['x']}")
        elif chart:
            st.line_chart(rows, x=chart["x"], y=chart["y"], alt=f"{chart['y']} over {chart['x']}")
        st.dataframe(rows, hide_index=True, alt="Query result")

    if state.get("sql"):
        with st.expander("SQL"):
            st.code(mask_text(state["sql"]), language="sql")

    report = state.get("report")
    if report:
        with st.expander("Facts and figures", expanded=True):
            for fact in report["facts"]:
                st.markdown("- " + money_safe(fact))
        for name, table in report["tables"].items():
            st.caption(f"By {name}")
            st.dataframe(table.round(2), hide_index=True, alt=f"Figures by {name}")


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


def answer(question: str) -> dict | None:
    """Run the graph for one question, showing each step as it finishes."""
    state, steps, started = {}, [], time.time()
    history = [(t["state"].get("question", t["question"]), t["state"].get("answer", "")) for t in turns]
    try:
        with st.status("Working...", expanded=True) as status:
            # stream() hands back each node's changes as soon as that node ends.
            start = {"question": question, "history": history,
                     "session_lessons": st.session_state.get("lessons", [])[-5:]}
            for update in get_graph().stream(start, stream_mode="updates"):
                for changes in update.values():
                    changes = changes or {}
                    for step in changes.get("steps", []):
                        steps.append(step)
                        st.markdown(money_safe(step))
                    state.update(changes)
            status.update(label="Done", state="complete", expanded=False)
    except Exception as error:  # network, quota or key problems
        logging.exception("A question failed")  # the detail stays in the server's log
        if "429" in str(error) or "RESOURCE_EXHAUSTED" in str(error):
            st.error("The free model quota is used up for now. Please try again later.")
        else:
            st.error("Something went wrong. Please try again in a moment.")
        return None
    state["steps"] = steps
    try:  # a missing log line must not hide the answer
        log_question(question, state.get("kind", ""), bool(state.get("answer")), time.time() - started)
    except Exception:
        pass
    return state


if turns and st.button("New conversation"):
    turns.clear()

for number, turn in enumerate(turns):
    with st.chat_message("user"):
        st.markdown(money_safe(turn["question"]))
    with st.chat_message("assistant"):
        show(turn["state"])
        if turn["state"].get("sql"):
            correction_form(turn["state"].get("question", turn["question"]), number)

# Before the first question, the empty box lists things to ask, in grey.
examples = "\n".join(f"•  {example}" for example in EXAMPLE_QUESTIONS)
question = st.chat_input(
    "Ask about the store data" if turns else f"Ask about the store data, for example:\n{examples}",
    max_chars=MAX_QUESTION_LENGTH,
    height="content" if turns else 150,
)
if question and question.strip():
    with st.chat_message("user"):
        st.markdown(money_safe(question))
    # A question the input check will refuse costs nothing, so it is not counted.
    if check_question(question) or allowed():
        with st.chat_message("assistant"):
            state = answer(question)
            if state is not None:
                turns.append({"question": question, "state": state})
                st.rerun()  # draw the new turn the same way as the earlier ones
