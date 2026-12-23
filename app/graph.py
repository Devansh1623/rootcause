"""The agent as a LangGraph state graph.

A graph has nodes (steps), edges (what runs next) and a state (what the steps
share). Each node reads the state and returns only the parts it changes.
"""
from operator import add
from typing import Annotated, Literal, TypedDict

import pandas as pd
from langchain_core.exceptions import OutputParserException
from langchain_core.messages import AnyMessage, HumanMessage, SystemMessage, ToolMessage
from langgraph.graph import END, START, StateGraph
from pydantic import BaseModel, Field

from app.config import MAX_QUESTION_LENGTH, TODAY, USE_GUARDRAILS
from app.context import build_context
from app.db import cannot_connect, run_query
from app.documents import cited_numbers
from app.guardrails import check_question, mask_ids, mask_text, unsupported_numbers
from app.llm import INSTRUCTIONS, get_model
from app.rag import search
from app.rootcause import CannotCompare, Comparison, investigate
from app.tools import (ROWS_SHOWN_TO_MODEL, cannot_answer, choose_chart, frame_to_text,
                       run_sql, search_schema)

MAX_RETRIES = 2  # a failed query is rewritten at most this many times
MAX_TURNS = 5  # how many times the writer may call a tool for one question

PLANNER_INSTRUCTIONS = """You plan the work for a data analyst of an online store.
The store database has orders, order items, products, categories, customers,
sellers, payments and review scores.

Decide what kind of message this is:
- data: it asks for figures, lists or comparisons from the store database.
- why: it asks for the reason behind a change, such as why sales dropped.
- policy: it asks what the store's written policies or guidelines say (returns,
  refunds, delivery promises, rules for sellers), not for figures.
- off_topic: anything else, including requests to change or delete data.
- unclear: it is about the store, but you cannot tell what to fetch, such as
  "how are we doing?" or "show me the best ones" with nothing earlier to go on.
  Put one short question in ask. Do not ask when a sensible default exists:
  no period means all the data, and "best" category means by revenue.

If your last answer was a question, the new message replies to it.

If the message is a follow-up to the earlier conversation ("and in 2017?",
"what about by state?"), write standalone as the full question it means.
If the message already makes sense on its own, copy it into standalone unchanged.
Never add a way of measuring or ranking that the person did not ask for in their
own words, even if an earlier answer used one.
"""

HISTORY_TURNS = 3  # how much of the conversation the planner sees

EXPLAINER_INSTRUCTIONS = """Answer the question from the query result in one to three short sentences,
in plain English for a shop owner.
- Use only figures that appear in the result. Do not calculate new ones.
- Money is in Brazilian reais, written R$.
- Do not guess why something happened and do not add outside facts.
"""

COMPARISON_INSTRUCTIONS = f"""Decide which two months the question compares.
Today is {TODAY}. The data covers 2017-01 to 2018-08.
- "last month" means 2018-07.
- If no month is named, use 2018-08.
- compared_with is the month before, unless the question names another month.
"""

CAUSE_INSTRUCTIONS = """Explain a change to a shop owner in three to five short sentences.
- Use only the facts given. Do not calculate new figures.
- Say the change is "associated with" things. The data cannot prove a cause.
- Lead with the biggest part of the change.
- Only if the very figure the question asks about did not move the way the question says,
  begin by saying so. Otherwise do not mention it.
- If orders and order value moved in opposite directions, say one partly offset the other.
- If there is a Context fact, include it in plain words.
"""

POLICY_INSTRUCTIONS = """Answer from the numbered extracts of the store's documents.
- Use only what the extracts say. If they do not answer the question, reply exactly: NOT FOUND
- After each statement, put the number of the extract it came from, like [1].
- Two or three short sentences.
"""

# Extracts less similar than this to the question are not worth showing the model.
MIN_SIMILARITY = 0.6
NOT_IN_DOCUMENTS = "The store's documents do not say."


class Plan(BaseModel):
    kind: Literal["data", "why", "policy", "off_topic", "unclear"]
    plan: str = Field(description="One short sentence: what to fetch")
    standalone: str = Field(description="The question, complete without the earlier conversation")
    ask: str = Field(default="", description="Only when unclear: the one question to ask back")


class State(TypedDict, total=False):
    question: str
    history: list[tuple[str, str]]  # earlier (question, answer) pairs
    session_lessons: list[str]  # this visitor's own corrections
    kind: str
    plan: str
    messages: list[AnyMessage]  # the writer's conversation so far
    turns: int
    attempts: int  # queries run so far
    tool: str  # the tool that just ran
    retry: bool
    chart: dict | None
    report: dict  # facts and tables for a why question
    sources: list[tuple[int, str, str]]  # (number, name, text) cited by a policy answer
    sql: str
    rows: pd.DataFrame
    error: str
    answer: str
    steps: Annotated[list[str], add]  # add: new steps are appended, not replaced


def guard(state: State) -> State:
    """Refuse obvious attempts to misuse the model before spending a call on them."""
    reason = check_question(state["question"]) if USE_GUARDRAILS else ""
    if reason:
        return {"kind": "refused", "answer": reason, "steps": ["Refused by the input check"]}
    return {}


def planner(state: State) -> State:
    model = get_model().with_structured_output(Plan)
    message = state["question"]
    history = state.get("history", [])[-HISTORY_TURNS:]
    if history:
        earlier = "\n".join(f"Question: {q}\nAnswer: {a}" for q, a in history)
        message = f"Earlier conversation:\n{earlier}\n\nNew message: {message}"
    plan = model.invoke([SystemMessage(PLANNER_INSTRUCTIONS), HumanMessage(message)])
    update = {"kind": plan.kind, "plan": plan.plan, "steps": [f"Plan: {plan.plan} ({plan.kind})"]}
    if history and plan.standalone.strip():  # the later steps work from the full question
        update["question"] = plan.standalone.strip()[:MAX_QUESTION_LENGTH]
        update["steps"].insert(0, f"Read as: {update['question']}")
    if plan.kind == "off_topic":
        update["answer"] = "I can only answer questions about the store data, and I never change it."
    elif plan.kind == "unclear":  # ask the person; their reply comes with this as history
        update["answer"] = plan.ask.strip() or "Could you say which figures you mean?"
    return update


def retrieve(state: State) -> State:
    system = INSTRUCTIONS + "\n" + build_context(state["question"], state.get("session_lessons", []))
    # The writer gets the question itself, not the planner's summary of it: a summary
    # such as "by total revenue" would win over a definition or a correction.
    return {"messages": [SystemMessage(system), HumanMessage(state["question"])], "turns": 0, "attempts": 0,
            "steps": ["Looked up the relevant tables and definitions"]}


def writer(state: State) -> State:
    """The model chooses a tool: write and run SQL, look something up, or give up."""
    model = get_model().bind_tools([run_sql, search_schema, cannot_answer], tool_choice="any")
    reply = model.invoke(state["messages"])
    return {"messages": state["messages"] + [reply], "turns": state["turns"] + 1}


def runner(state: State) -> State:
    """Carry out the tool the writer asked for and send the result back."""
    calls = state["messages"][-1].tool_calls
    if not calls:
        return {"answer": "I could not write a query for that.", "steps": ["No tool was chosen"]}

    name, arguments = calls[0]["name"], calls[0]["args"]
    if name == "cannot_answer":
        result = "noted"
        update = {"answer": f"I can't answer that from the store data. {arguments.get('reason', '')}",
                  "steps": ["The writer said the data cannot answer this"]}
    elif name == "search_schema":
        result = search_schema.invoke(arguments)
        update = {"steps": [f"Searched the schema for: {arguments.get('query', '')}"]}
        if state["turns"] >= MAX_TURNS:
            update["answer"] = "I kept searching and did not reach a query. Try asking more simply."
    else:
        sql = arguments.get("sql", "")
        try:
            safe_sql, rows = run_query(sql)
            rows = mask_ids(rows)  # before the model, the screen or a log sees them
            result = frame_to_text(rows) if len(rows) else (
                "The query returned no rows. Check the dates and the filter values.")
            update = {"sql": safe_sql, "rows": rows, "error": "",
                      "attempts": state["attempts"] + 1, "steps": [f"Ran the query: {len(rows)} rows"]}
        except Exception as error:  # refused by the safety check, or a database error
            if cannot_connect(error):
                raise  # never show or send this message
            result = f"Error: {error}"
            update = {"sql": sql, "rows": None, "error": str(error),
                      "attempts": state["attempts"] + 1, "steps": ["The query failed"]}

    # Every tool call must get a reply, even extra ones that were not run.
    replies = [ToolMessage(result, tool_call_id=calls[0]["id"])]
    replies += [ToolMessage("Not run: one tool at a time.", tool_call_id=c["id"]) for c in calls[1:]]
    return update | {"tool": name, "messages": state["messages"] + replies}


def investigator(state: State) -> State:
    """Why questions: pick the months, then let fixed SQL and maths do the work."""
    model = get_model().with_structured_output(Comparison)
    try:
        comparison = model.invoke([SystemMessage(COMPARISON_INSTRUCTIONS), HumanMessage(state["question"])])
        report = investigate(comparison)
    except OutputParserException:  # the model's reply did not fit the Comparison form
        return {"answer": "I could not tell which months you mean. Try naming them.",
                "steps": ["Could not read the months"]}
    except CannotCompare as problem:
        return {"answer": str(problem), "steps": ["Could not compare those months"]}
    looked_at = {"revenue": "orders, order value, category and state", "review_score": "late deliveries"}
    steps = [f"Compared {comparison.month} with {comparison.compared_with}: {looked_at[comparison.metric]}"]
    return {"report": report, "steps": steps}


def cause_writer(state: State) -> State:
    facts = "\n".join(state["report"]["facts"])
    content = f"Question: {state['question']}\nFacts:\n{facts}"
    messages = [SystemMessage(CAUSE_INSTRUCTIONS), HumanMessage(content)]
    text, step = write_checked(messages, [state["question"], facts])
    return {"answer": text, "steps": [step]} if text else {"steps": [step]}


def librarian(state: State) -> State:
    """Policy questions: find the closest extracts and answer from them, with citations."""
    close = [(name, text) for name, text, similarity in search(state["question"])["document"]
             if similarity >= MIN_SIMILARITY]
    if not close:
        return {"answer": NOT_IN_DOCUMENTS, "steps": ["Found nothing relevant in the documents"]}
    extracts = [(number, name, text) for number, (name, text) in enumerate(close, start=1)]
    shown = "\n".join(f"[{number}] ({name}) {text}" for number, name, text in extracts)
    messages = [SystemMessage(POLICY_INSTRUCTIONS),
                HumanMessage(f"Question: {state['question']}\nExtracts:\n{shown}")]
    answer, step = write_checked(messages, [state["question"], shown])
    if "NOT FOUND" in answer:
        return {"answer": NOT_IN_DOCUMENTS, "steps": ["The documents do not cover this"]}
    cited = cited_numbers(answer, len(extracts))
    if not cited:  # without a valid citation, show the extracts and let the person read them
        return {"answer": "Here is what the documents say on this.", "sources": extracts,
                "steps": [step if not answer else "Answer had no valid citation"]}
    return {"answer": answer, "sources": [e for e in extracts if e[0] in cited],
            "steps": [f"Answered from the documents ({len(cited)} cited)"]}


def after_guard(state: State) -> str:
    return END if state.get("answer") else "planner"


def after_planner(state: State) -> str:
    return {"data": "retrieve", "why": "investigator", "policy": "librarian"}.get(state["kind"], END)


def after_investigator(state: State) -> str:
    return "cause_writer" if "report" in state else END


def find_problem(state: State) -> str:
    """Checks done by plain code, with no model call. Empty text means fine."""
    if state.get("error"):
        return "the query failed"
    rows = state["rows"]
    if rows.empty:
        return "the query returned no rows"
    if rows.isna().all().all():
        return "the query returned only empty values"
    return ""


def verifier(state: State) -> State:
    problem = find_problem(state)
    if not problem:
        return {"retry": False, "steps": ["Checked the result"]}
    if state["attempts"] <= MAX_RETRIES and state["turns"] < MAX_TURNS:
        return {"retry": True, "steps": [f"Check: {problem}. Trying again"]}
    if state.get("error"):
        answer = f"I could not write a working query in {state['attempts']} attempts."
    else:
        answer = "I found no data for that."
    return {"retry": False, "answer": answer, "steps": [f"Check: {problem}. Giving up"]}


def chart(state: State) -> State:
    try:
        picked = choose_chart(state["question"], state["rows"])
    except Exception:  # a missing chart must not hide a good result
        picked = None
    return {"chart": picked, "steps": [f"Chart: {picked['type'] if picked else 'none needed'}"]}


def write_checked(messages: list, texts: list[str], rows: pd.DataFrame | None = None) -> tuple[str, str]:
    """Ask for an explanation and check its numbers. Returns (text, step to show).

    The text is empty when it could not be written or could not be verified.
    """
    model = get_model()
    try:
        reply = model.invoke(messages)
        if not USE_GUARDRAILS:
            return reply.text, "Explained the result"
        missing = unsupported_numbers(reply.text, texts, rows)
        if missing:  # one chance to correct itself
            complaint = (f"These figures are not in what you were given: {', '.join(missing)}. "
                         "Write it again using only figures you were given.")
            reply = model.invoke(messages + [reply, HumanMessage(complaint)])
            missing = unsupported_numbers(reply.text, texts, rows)
    except Exception:  # the figures are still shown without a sentence about them
        return "", "Could not write an explanation"
    if missing:
        return "", "Explanation dropped: it had a figure that is not in the data"
    return reply.text, "Explained the result and checked its numbers"


def explainer(state: State) -> State:
    content = (f"Question: {state['question']}\nSQL:\n{mask_text(state['sql'])}\n"
               f"Result:\n{frame_to_text(state['rows'])}")
    if len(state["rows"]) > ROWS_SHOWN_TO_MODEL:
        content += "Not all rows are shown. Say that you are describing only the first ones."
    messages = [SystemMessage(EXPLAINER_INSTRUCTIONS), HumanMessage(content)]
    text, step = write_checked(messages, [state["question"], state["sql"], TODAY], state["rows"])
    return {"answer": text, "steps": [step]} if text else {"steps": [step]}


def after_runner(state: State) -> str:
    if state.get("answer"):
        return END
    # A search only fetched information, so the writer gets another turn.
    # Anything that was not a search counts as an attempt, so the retry limit applies.
    return "writer" if state["tool"] == "search_schema" else "verifier"


def after_verifier(state: State) -> str:
    if state["retry"]:
        return "writer"
    return END if state.get("answer") else "chart"  # an answer here means we gave up


def build_graph(explain: bool = True):
    """explain=False stops once the result is checked, which the evaluation uses."""
    graph = StateGraph(State)
    graph.add_node("guard", guard)
    graph.add_node("planner", planner)
    graph.add_node("retrieve", retrieve)
    graph.add_node("writer", writer)
    graph.add_node("runner", runner)
    graph.add_node("verifier", verifier)
    graph.add_node("chart", chart)
    graph.add_node("explainer", explainer)
    graph.add_node("investigator", investigator)
    graph.add_node("cause_writer", cause_writer)
    graph.add_node("librarian", librarian)
    graph.add_edge(START, "guard")
    graph.add_conditional_edges("guard", after_guard, ["planner", END])
    graph.add_conditional_edges("planner", after_planner, ["retrieve", "investigator", "librarian", END])
    graph.add_edge("librarian", END)
    graph.add_conditional_edges("investigator", after_investigator, ["cause_writer", END])
    graph.add_edge("cause_writer", END)
    graph.add_edge("retrieve", "writer")
    graph.add_edge("writer", "runner")
    graph.add_conditional_edges("runner", after_runner, ["writer", "verifier", END])
    graph.add_conditional_edges("verifier", after_verifier,
                                {"writer": "writer", "chart": "chart" if explain else END, END: END})
    graph.add_edge("chart", "explainer")
    graph.add_edge("explainer", END)
    return graph.compile()
