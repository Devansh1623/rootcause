"""Measure how often the agent gets the same result as a hand-written query.

    python -m evaluation.run no_context    table descriptions only
    python -m evaluation.run context       plus retrieved definitions and examples
    python -m evaluation.run lessons       plus lessons saved from corrections
    python -m evaluation.run rescore       mark the saved SQL again, without the model

A result is saved after every question, so a run that stops on the daily quota
carries on from there next time. Delete evaluation/results.json to start again.
"""
import json
import sys
from datetime import date

import yaml
from langchain_core.rate_limiters import InMemoryRateLimiter

import app.context as context
from app.config import GEMINI_MODEL, ROOT
from app.db import run_query
from app.graph import build_graph
from app.llm import get_model
from evaluation.compare import results_match

HERE = ROOT / "evaluation"
RESULTS = HERE / "results.json"
SETTINGS = {
    "no_context": {"context": False, "lessons": False},
    "context": {"context": True, "lessons": False},
    "lessons": {"context": True, "lessons": True},
}
CALLS_PER_MINUTE = 12  # the free limit is 15


def quota_used_up(error: Exception) -> bool:
    return "429" in str(error) or "RESOURCE_EXHAUSTED" in str(error)


def expected_results(item: dict) -> list:
    golds = item["gold"] if isinstance(item["gold"], list) else [item["gold"]]
    return [run_query(sql)[1] for sql in golds]


def judge(item: dict, rows) -> bool:
    return rows is not None and any(
        results_match(gold, rows, item.get("ordered", False)) for gold in expected_results(item))


def rescore() -> None:
    """Run the saved SQL again and mark it again. No model calls.

    Use this after changing the scoring rule or a gold query. The first verdict
    is kept in the file, so a change to the marking stays visible.
    """
    questions = {q["id"]: q for q in yaml.safe_load((HERE / "questions.yaml").read_text(encoding="utf-8"))}
    results = json.loads(RESULTS.read_text(encoding="utf-8"))
    for setting, records in results.items():
        for key, record in records.items():
            rows = None
            if record["sql"] and not record["answer"]:
                try:
                    rows = run_query(record["sql"])[1]
                except Exception:  # the query was refused or failed the first time too
                    rows = None
            correct = bool(judge(questions[key], rows))
            record.setdefault("first_verdict", record["correct"])
            if correct != record["correct"]:
                print(f"{setting} {key}: now {'correct' if correct else 'WRONG'}")
            record["correct"] = correct
        first = sum(r["first_verdict"] for r in records.values())
        now = sum(r["correct"] for r in records.values())
        print(f"{setting}: {now} of {len(records)} correct (first marking: {first})")
    RESULTS.write_text(json.dumps(results, indent=1), encoding="utf-8")


def main(setting: str) -> None:
    context.USE_CONTEXT = SETTINGS[setting]["context"]
    context.USE_LESSONS = SETTINGS[setting]["lessons"]
    get_model().rate_limiter = InMemoryRateLimiter(requests_per_second=CALLS_PER_MINUTE / 60)
    graph = build_graph(explain=False)  # charts and explanations are not being measured

    questions = yaml.safe_load((HERE / "questions.yaml").read_text(encoding="utf-8"))
    results = json.loads(RESULTS.read_text(encoding="utf-8")) if RESULTS.exists() else {}
    done = results.setdefault(setting, {})

    for item in questions:
        if item["id"] in done:
            continue
        try:
            state = graph.invoke({"question": item["question"]})
        except Exception as error:
            if quota_used_up(error):
                print("The free quota is used up. Run this again later to carry on.")
                break
            print(f"{item['id']}: skipped, will be retried next run ({type(error).__name__})")
            continue
        rows = state.get("rows")
        correct = judge(item, rows)
        done[item["id"]] = {
            "correct": bool(correct), "sql": state.get("sql", ""),
            "answer": "" if rows is not None else state.get("answer", ""),
            "model": GEMINI_MODEL, "run_on": date.today().isoformat(),
        }
        RESULTS.write_text(json.dumps(results, indent=1), encoding="utf-8")
        print(f"{item['id']}: {'correct' if correct else 'WRONG'}", flush=True)

    print(f"{setting}: {sum(r['correct'] for r in done.values())} correct "
          f"out of {len(done)} run, {len(questions)} in total")


if __name__ == "__main__":
    if len(sys.argv) != 2 or sys.argv[1] not in [*SETTINGS, "rescore"]:
        raise SystemExit(f"Choose one of: {', '.join(SETTINGS)}, rescore")
    rescore() if sys.argv[1] == "rescore" else main(sys.argv[1])
