"""The tools the model can call. The docstrings are what the model reads."""
from typing import Literal

import pandas as pd
from langchain_core.messages import HumanMessage
from langchain_core.tools import tool
from pandas.api.types import is_numeric_dtype

from app.context import build_context
from app.llm import get_model

ROWS_SHOWN_TO_MODEL = 30


@tool
def search_schema(query: str) -> str:
    """Look up tables, columns and business definitions related to some words."""
    return build_context(query)


@tool
def run_sql(sql: str) -> str:
    """Run one PostgreSQL SELECT query on the store database and return its rows."""
    # Declared here so the model knows the tool. The agent's runner node does
    # the work, because it also needs to keep the table of results.
    raise NotImplementedError("run by the runner node")


@tool
def cannot_answer(reason: str) -> str:
    """Use this when the store database cannot answer the question."""
    return reason


@tool
def make_chart(chart_type: Literal["bar", "line", "none"], x: str = "", y: str = "") -> str:
    """Show the result as a chart. Use line for values over time, bar to compare
    groups, none when a chart would not help. x and y are column names."""
    return chart_type


def frame_to_text(frame: pd.DataFrame) -> str:
    """The result as text for the model. Long results are cut to save tokens."""
    text = frame.head(ROWS_SHOWN_TO_MODEL).to_csv(index=False)
    if len(frame) > ROWS_SHOWN_TO_MODEL:
        text += f"... {len(frame) - ROWS_SHOWN_TO_MODEL} more rows not shown\n"
    return text


def check_chart(frame: pd.DataFrame, chart_type: str, x: str, y: str) -> dict | None:
    """Only draw a chart the data can support: real columns and a numeric y."""
    if chart_type not in ("bar", "line") or x == y:
        return None
    if x not in frame.columns or y not in frame.columns or not is_numeric_dtype(frame[y]):
        return None
    return {"type": chart_type, "x": x, "y": y}


def choose_chart(question: str, frame: pd.DataFrame) -> dict | None:
    """Ask the model to call make_chart for this result."""
    # A single row or a result without numbers needs no chart, and no model call.
    if len(frame) < 2 or not any(is_numeric_dtype(frame[column]) for column in frame.columns):
        return None
    model = get_model().bind_tools([make_chart], tool_choice="make_chart")
    prompt = f"Question: {question}\nResult:\n{frame_to_text(frame)}"
    reply = model.invoke([HumanMessage(prompt)])
    if not reply.tool_calls:
        return None
    arguments = reply.tool_calls[0]["args"]
    return check_chart(frame, arguments.get("chart_type", ""), arguments.get("x", ""), arguments.get("y", ""))
