# RootCause

An AI data analyst for an online store's database. Ask a question in plain
English; it writes SQL, checks it, runs it on a read-only connection and shows
the result.

This is the first prototype.

## Run it

Needs Python 3.11 and the Olist CSV files in `data/`.

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env    # then put your Gemini API key in .env
python scripts/load_sqlite.py
streamlit run streamlit_app.py
```

## Load Postgres

Create a free [Neon](https://neon.com) project, put its connection string in
`DATABASE_URL_OWNER` in `.env`, then run:

```powershell
python scripts/load_postgres.py
```

This recreates the `store` schema and copies eight CSV files into it. The
geolocation file and the review comments are left out.

Then add the primary keys, foreign keys and indexes. The script also prints one
query's plan before and after:

```powershell
python scripts/add_keys.py
```

Last, create the two database users. Run it again after reloading the data.

```powershell
python scripts/setup_roles.py
```

- `agent_ro` can only read the store tables, with a 5 second query limit. SQL
  written by the model will run as this user.
- `app_rw` can write the app's own tables and cannot read the store.

## Data

[Brazilian E-Commerce Public Dataset by Olist](https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce),
licensed CC BY-NC-SA 4.0. It is used here for non-commercial, educational
purposes and is not included in this repository.
