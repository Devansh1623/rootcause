# RootCause

An AI data analyst for an online store's database. Ask a question in plain
English; it writes SQL, checks it, runs it on a read-only connection and shows
the result.

## Set up

Needs Python 3.11, the Olist CSV files in `data/`, a free
[Gemini API key](https://aistudio.google.com/apikey) and a free
[Neon](https://neon.com) Postgres project.

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
```

Put your API key in `GEMINI_API_KEY` and Neon's connection string in
`DATABASE_URL_OWNER`, then build the database:

```powershell
python scripts/load_postgres.py
python scripts/add_keys.py
python scripts/setup_roles.py
python scripts/embed.py
python scripts/setup_app.py
```

- `load_postgres.py` recreates the `store` schema from eight CSV files. The
  geolocation file and the review comments are left out.
- `add_keys.py` adds primary keys, foreign keys and indexes.
- `setup_roles.py` creates two users: `agent_ro`, which can only read the store
  and runs the model's SQL, and `app_rw`, which writes the app's own tables.
  Run it again after reloading the data.
- `embed.py` embeds the table descriptions, definitions and examples in
  `knowledge/` and stores the vectors in Postgres with pgvector.

To see what gets retrieved for a question:

```powershell
python -m app.rag "Do late parcels get worse ratings?"
```

Then start the app:

```powershell
streamlit run streamlit_app.py
```

## How a question is answered

A LangGraph state graph runs these steps:

planner -> retrieve -> writer <-> runner -> verifier -> chart -> explainer

The writer chooses a tool (`run_sql`, `search_schema` or `cannot_answer`), the
runner carries it out, and the verifier sends a failed or empty query back at
most twice.

Follow-up questions work too: the planner sees the last three exchanges and
rewrites "and in 2017?" into a full question. When a question is too vague to
answer, it asks one question back.

Under each answer you can write a correction. With the admin password it is
embedded and reused for similar questions from anyone; without it, it applies to
your own visit only.

## "Why" questions

For a question such as "why did sales drop in December 2017?" the model only
picks the two months. Fixed SQL and plain Python then:

- compare revenue per day, so a short month does not look like a drop;
- split the change exactly into order count and average order value;
- rank categories and states by how far each moved beyond its fair share, so a
  large state is not blamed just for being large.

For review scores it compares late and on-time deliveries, and splits the change
into "more orders were late" and "scores changed within each group".

The explanation says what the change is associated with, not what caused it.

## Tests and accuracy

```
pip install -r requirements-dev.txt
pytest
```

The tests need no API key and no database. They cover the SQL checker, the input
and number checks, the root-cause maths, the agent's retry limit and the scoring
rule.

Accuracy is measured on 30 questions with hand-written correct SQL, none of which
appear in the examples the model is shown:

```
python -m evaluation.run no_context
python -m evaluation.run context
```

An answer counts when its result table matches: column names and extra columns
are ignored, and row order matters only for rankings. The Accuracy page of the
app shows each question and the SQL written for it.

## Deploy

The database is built once from your computer with the scripts above. The server
only needs to run the app, on [Streamlit Community Cloud](https://share.streamlit.io):

1. Create an app from this repository, branch `main`, file `streamlit_app.py`.
2. Under advanced settings choose Python 3.11 and paste the secrets:

```toml
GEMINI_API_KEY = "..."
DATABASE_URL_AGENT = "..."
DATABASE_URL_APP = "..."
ADMIN_PASSWORD = "..."
```

Do not give the server `DATABASE_URL_OWNER`. The app sleeps after 12 hours
without visitors and takes a moment to wake.

## Safety

Model-written SQL is parsed before it runs: one `SELECT` only, the store tables
only, known functions only, and at most 200 rows. It then runs in a read-only
transaction with a 5 second limit, as a user that has no permission to write.

Around that:

- Obvious prompt-injection attempts and over-long questions are refused.
- ID values in results are replaced by `ID-1`, `ID-2` before the model, the
  screen or the log sees them. This is best effort: it looks for long runs of
  hex characters.
- A visitor may ask 5 questions a minute, and the demo answers 40 a day.

Set `USE_GUARDRAILS=false` to turn off the input check and the number check when
measuring their effect. The SQL checker and the read-only user cannot be turned off.

## Data

[Brazilian E-Commerce Public Dataset by Olist](https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce),
licensed CC BY-NC-SA 4.0. It is used here for non-commercial, educational
purposes and is not included in this repository.
