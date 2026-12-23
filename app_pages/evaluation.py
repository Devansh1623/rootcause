"""Accuracy page: what the evaluation runs measured."""
import json

import pandas as pd
import streamlit as st
import yaml

from app.config import ROOT

NAMES = {
    "no_context": "Table descriptions only",
    "context": "With definitions and examples",
    "lessons": "With corrections too",
}

st.title("Accuracy")
st.caption("30 questions with hand-written correct queries. An answer counts when its result "
           "table matches the correct one.")

results_file = ROOT / "evaluation" / "results.json"
if not results_file.exists():
    st.info("No evaluation has been run yet. See the README.")
    st.stop()

results = json.loads(results_file.read_text(encoding="utf-8"))
questions = yaml.safe_load((ROOT / "evaluation" / "questions.yaml").read_text(encoding="utf-8"))
runs = [name for name in NAMES if results.get(name)]

with st.container(horizontal=True):
    for name in runs:
        records = results[name].values()
        score = f"{sum(r['correct'] for r in records)} of {len(records)}"
        st.metric(NAMES[name], score, border=True)
for name in runs:
    if len(results[name]) < len(questions):
        st.caption(f"{NAMES[name]}: run not finished.")

table = pd.DataFrame([
    {"Question": q["question"],
     **{NAMES[name]: results[name].get(q["id"], {}).get("correct") for name in runs}}
    for q in questions
])
st.dataframe(table, hide_index=True, alt="Which questions each setting answered correctly")

st.subheader("The SQL it wrote")
chosen = st.selectbox("Question", [q["question"] for q in questions])
key = next(q["id"] for q in questions if q["question"] == chosen)
for name in runs:
    record = results[name].get(key)
    if record:
        st.caption(f"{NAMES[name]}: {'correct' if record['correct'] else 'wrong'}, "
                   f"{record['model']}, {record['run_on']}")
        if record["sql"]:
            st.code(record["sql"], language="sql")
        else:
            st.markdown(record["answer"].replace("$", "\\$"))
