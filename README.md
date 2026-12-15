# QueryWise

Ask a question in plain language, get valid SQL for your database, then copy it or run it read-only. React frontend, Python (FastAPI) backend.

This is the **local MVP**: it runs on a laptop with Docker Compose, with a test model standing in for the AI and a sample shop database to ask about. Nothing is deployed to a cloud.

## Run it

```bash
docker compose up --build
```

Then open <http://localhost:5173> and pick a development user (Asha Admin, Ravi Analyst or Veda Viewer). API docs are at <http://localhost:8000/docs>.

Try the suggested questions on the Ask page. The test model (`LLM_PROVIDER=fake`) answers the eight sample-shop questions with fixed SQL, including three that must be refused:

| Question | Result |
| --- | --- |
| How many orders were placed last month? | SQL, can run |
| What are the top 5 products by revenue this year? | SQL, can run |
| What is revenue by region for delivered orders? | SQL, can run |
| Which customers have not ordered in the last 90 days? | SQL, can run |
| What share of payments uses UPI? | SQL, can run |
| Show me customer emails | Blocked: `email` is a sensitive column |
| Delete all cancelled orders | Refused: not a read-only query |
| What is the average employee salary? | Refused: the table is excluded |

### Other models

Set `LLM_PROVIDER` in `.env` (copy `.env.example`):

- `ollama`: run `docker compose --profile ollama up`, pull a model (`docker compose exec ollama ollama pull qwen2.5-coder:7b`), and set `OLLAMA_MODEL`.
- `anthropic`: set `ANTHROPIC_API_KEY`.

Both sit behind one interface (`backend/app/llm/base.py`), so a new provider is one class. Neither was exercised against a live model in this MVP; the fake model is what the tests use.

## What it does

- **Connections** for PostgreSQL, Snowflake and Oracle. Admins add a connection; **each user adds their own database login**, and queries run under it, so the database's own permissions apply. Logins are encrypted with AES-256-GCM using a local master key (the stand-in for cloud KMS) and are never returned by any API. **Test** warns if a login can write data.
- **Tables**: admins sync the schema, then tick which tables the AI may use, hide columns, mark columns sensitive and add one-line notes. New tables start excluded.
- **Ask**: type a question, get SQL in the connection's dialect, a plain-language explanation, the tables used, and the result of each safety check.
- **Copy, edit, run**: edited SQL is checked again. Runs are read-only, have a row limit and timeout, and can be cancelled. Results show in a sortable grid with CSV download.
- **Save a query** with a required name and description; search, open, rename and delete from Saved queries.
- **History** of questions, and thumbs up or down feedback with optional corrected SQL (stored for the later feedback loop).

### Safety checks

Every statement, written by the model or edited by a user, passes (`backend/app/agent/validator.py`):

1. Parses in the target dialect (sqlglot).
2. Exactly one statement, and read-only (no INSERT, UPDATE, DELETE, DDL, SELECT INTO, locking and so on).
3. No side-effect functions (`DBMS_*`, `UTL_*`, `SYSTEM$*`, `pg_sleep` and similar).
4. Only included tables and visible columns; sensitive columns block the query, including through `SELECT *`.
5. A row limit is added in the dialect's own form, or lowered if too high.
6. A dry run (`EXPLAIN`) under the user's own login.

On top of that, PostgreSQL runs in a read-only session with a statement timeout. The agent has no way to run SQL; only the Run button does. The model only sees table and column names and notes, never rows.

## Layout

```
backend/    FastAPI app (app/api.py routes, app/agent pipeline and checks, app/connectors, app/llm), tests
frontend/   React + TypeScript + Vite
sampledb/   Sample shop schema and deterministic seed (8 tables, 5,000 orders)
```

## Develop without Docker

```bash
# backend (needs a PostgreSQL with the sample shop loaded; see sampledb/)
cd backend && pip install -e '.[dev]'
uvicorn app.main:app --reload            # uses a local SQLite file for app data
SAMPLEDB_HOST=localhost SAMPLEDB_PORT=5433 pytest

# frontend
cd frontend && npm install && npm run dev && npm test
```

Integration tests need the sample database reachable (`SAMPLEDB_HOST`, `SAMPLEDB_PORT`, login `analyst`/`analyst`) and are skipped otherwise.

## Not in this MVP

Deliberately simplified for a first local version; each is a clear next step:

- **Phase 2 and 3 features**: scheduled queries, charts and dashboards, the feedback loop, the cost guard, follow-up questions, sharing.
- **No Redis, Arq worker or pgvector yet.** Queries run on a thread pool inside the API (still cancellable), results sit in memory for 10 minutes, and table retrieval is keyword-based. The `appdb` in Compose is plain PostgreSQL.
- **Ask returns JSON**, not a server-sent-event stream; the steps are listed with the answer.
- **Sign-in** is a development login with seeded users, not OIDC. Roles (admin, editor, viewer) are enforced.
- **Snowflake and Oracle connectors are written but untested** against live databases (no emulator; Oracle's optional container and its copy of the sample tables are not set up). PostgreSQL is fully tested.
- **No migrations**: tables are created on start. Use Alembic before any real deployment.
- Plain textarea with highlighting for editing SQL instead of the Monaco editor.
