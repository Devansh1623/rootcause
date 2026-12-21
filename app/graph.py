"""The agent as a LangGraph state graph.

A graph has nodes (steps), edges (what runs next) and a state (what the steps
share). Each node reads the state and returns only the parts it changes.
"""
from operator import add
from typing import Annotated, Literal, TypedDict

import pandas as pd
from langchain_core.messages import HumanMessage, SystemMessage
from langgraph.graph import END, START, StateGraph
from pydantic import BaseModel, Field

from app.db import run_query
from app.llm import get_model, question_to_sql

PLANNER_INSTRUCTIONS = """You plan the work for a data analyst of an online store.
The store database has orders, order items, products, categories, customers,
sellers, payments and review scores.

Decide what kind of message this is:
- data: it asks for figures, lists or comparisons from the store database.
- why: it asks for the reason behind a change, such as why sales dropped.
- off_topic: anything else, including requests to change or delete data.
"""


class Plan(BaseModel):
    kind: Literal["data", "why", "off_topic"]
    plan: str = Field(description="One short sentence: what to fetch")


class State(TypedDict, total=False):
    question: str
    kind: str
    plan: str
    sql: str
    rows: pd.DataFrame
    error: str
    answer: str
    steps: Annotated[list[str], add]  # add: new steps are appended, not replaced


def planner(state: State) -> State:
    model = get_model().with_structured_output(Plan)
    plan = model.invoke([SystemMessage(PLANNER_INSTRUCTIONS), HumanMessage(state["question"])])
    update = {"kind": plan.kind, "plan": plan.plan, "steps": [f"Plan: {plan.plan} ({plan.kind})"]}
    if plan.kind == "off_topic":
        update["answer"] = "I can only answer questions about the store data, and I never change it."
    elif plan.kind == "why":
        update["answer"] = "Root-cause questions are not supported yet."
    return update


def query(state: State) -> State:
    sql = question_to_sql(state["question"])
    if sql == "CANNOT_ANSWER":
        return {"answer": "I can't answer that from the store data.", "steps": ["No query possible"]}
    try:
        safe_sql, rows = run_query(sql)
    except Exception as error:
        return {"sql": sql, "error": str(error), "steps": ["The query failed"]}
    return {"sql": safe_sql, "rows": rows, "steps": [f"Ran the query: {len(rows)} rows"]}


def after_planner(state: State) -> str:
    return "query" if state["kind"] == "data" else END


def build_graph():
    graph = StateGraph(State)
    graph.add_node("planner", planner)
    graph.add_node("query", query)
    graph.add_edge(START, "planner")
    graph.add_conditional_edges("planner", after_planner, ["query", END])
    graph.add_edge("query", END)
    return graph.compile()
