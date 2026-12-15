# QueryWise

Ask a question in plain language, get valid SQL for your database, then copy it or run it read-only. React frontend, Python (FastAPI) backend.

This is the **local MVP**: a test model stands in for the AI and a sample shop database is included to ask about. The `deploy/` folder holds a separate hosted test setup (see [deploy/README.md](deploy/README.md)); nothing here is production-ready.

## Contents

- [Run with Docker](#run-with-docker) (recommended)
- [Run locally without Docker](#run-locally-without-docker)
- [Configuration](#configuration)
- [User guide](docs/USER_GUIDE.md): configure databases, tables and AI agents, ask, run and save queries
- [What it does](#what-it-does)
- [Tests](#tests)
- [Troubleshooting](#troubleshooting)

## Run with Docker

**You need:** Docker Desktop (or Docker Engine with the Compose plugin), `git`, and free ports 5173, 8000 and 5433.

```bash
git clone https://github.com/smartupapps/querywise.git
cd querywise
cp .env.example .env        # optional: the defaults work with the test model
docker compose up --build
```

The first start builds the images and seeds the sample shop database (about a minute). Then open:

| What | URL |
| --- | --- |
| App | <http://localhost:5173> |
| API docs (Swagger) | <http://localhost:8000/docs> |
| Sample shop database | `localhost:5433`, database `sampledb`, login `analyst` / `analyst` (read-only) |

On the sign-in page pick a development user: **Asha Admin** (admin: manages connections and tables), **Ravi Analyst** (editor) or **Veda Viewer** (viewer). The app creates a "Sample shop" connection and syncs its schema on first start, so you can ask questions straight away.

Common commands:

```bash
docker compose up -d --build      # run in the background
docker compose logs -f api        # follow the backend log
docker compose down               # stop, keep data
docker compose down -v            # stop and wipe all data (clean slate)
```

Backend (`backend/app`) and frontend (`frontend/src`) sources are mounted into the containers, so edits reload automatically. Changing `requirements.txt` or `package.json` needs `docker compose up --build`.

## Run locally without Docker

**You need:** Python 3.11+, Node.js 20+ (22 recommended), `git`, and, for the sample shop only, PostgreSQL.

### 1. Sample database (optional, needed for the demo questions)

Skip this if you only want to point QueryWise at your own database. Otherwise create the sample shop in a local PostgreSQL (the scripts create the `shop` schema and a read-only `analyst` login):

```bash
createdb -U postgres sampledb
psql -U postgres -d sampledb -f sampledb/01_schema.sql
psql -U postgres -d sampledb -f sampledb/02_seed.sql
```

Or run just that one database from Docker and use it from your machine: `docker compose up -d sampledb` (it listens on `localhost:5433`).

### 2. Backend

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate            # Windows PowerShell: .venv\Scripts\Activate.ps1
pip install -e '.[dev]'              # add ,snowflake,oracle for those connectors' drivers
```

Tell it where the sample database is, by creating `backend/.env`. Use port 5432 for a local PostgreSQL, or 5433 for the Docker `sampledb`:

```
SAMPLEDB_HOST=localhost
SAMPLEDB_PORT=5433
```

Start the API:

```bash
uvicorn app.main:app --reload --port 8000
```

QueryWise's own data (users, connections, history, saved queries) goes into a SQLite file, `backend/querywise.db`, created on first start. To use PostgreSQL instead, set `DATABASE_URL=postgresql+psycopg://user:pass@host:5432/dbname`. Set `SEED_DEMO=false` to skip the sample connection. API docs are at <http://localhost:8000/docs>.

### 3. Frontend

In a second terminal:

```bash
cd frontend
npm install
npm run dev
```

Open <http://localhost:5173>. Vite proxies `/api` to `http://localhost:8000`; set the `API_URL` environment variable if the backend runs elsewhere.

## Configuration

Copy `.env.example` to `.env` in the repository root (Docker Compose reads it) or to `backend/` (running locally). Every value is optional with the test model.

| Variable | Default | Meaning |
| --- | --- | --- |
| `LLM_PROVIDER` | `fake` | First start only: seeds the "Default agent" (`fake`, `ollama` or `anthropic`). Afterwards manage agents in **Configuration > Agents** |
| `OLLAMA_MODEL`, `OLLAMA_URL` | `qwen2.5-coder:7b`, `http://localhost:11434` | Local model settings |
| `ANTHROPIC_API_KEY`, `ANTHROPIC_MODEL` | empty, `claude-sonnet-5-5` | Needed for `anthropic` |
| `MASTER_KEY` | dev key | 32 random bytes, base64; encrypts stored database logins. Change it for anything beyond local use; changing it makes saved logins unreadable. |
| `DATABASE_URL` | `sqlite:///./querywise.db` | QueryWise's own data store (Compose uses PostgreSQL) |
| `SEED_DEMO` | `true` | Create the development users and the sample connection on first start |
| `SAMPLEDB_HOST`, `SAMPLEDB_PORT`, `SAMPLEDB_NAME` | `localhost`, `5432`, `sampledb` | Where the sample shop lives |
| `CORS_ORIGINS` | `http://localhost:5173` | Allowed browser origin |
| `DEFAULT_ROW_LIMIT`, `DEFAULT_TIMEOUT_S` | `1000`, `30` | Default limits for new connections |

After editing `.env`, restart (`docker compose up -d`, or restart `uvicorn`).

### Using the sample questions

The test model (`LLM_PROVIDER=fake`) answers the eight sample-shop questions with fixed SQL, including three that must be refused. Any other question needs a real model.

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

### Using a real model

- **Ollama in Docker:** set `LLM_PROVIDER=ollama` before the first start (or add an Ollama agent in **Configuration > Agents**), run `docker compose --profile ollama up`, then `docker compose exec ollama ollama pull qwen2.5-coder:7b`. If the API runs on your machine with Ollama installed natively, the default `OLLAMA_URL` works.
- **Anthropic:** add an Anthropic agent in **Configuration > Agents** with your API key (stored encrypted, never shown again), or set `LLM_PROVIDER=anthropic` and `ANTHROPIC_API_KEY` before the first start. Each question is billed to that key.

Both sit behind one interface (`backend/app/llm/base.py`), so a new provider is one class. Neither was exercised against a live model in this MVP; the fake model is what the tests use.

### Connecting your own database

Sign in as Asha Admin, open **Configuration > Database**, add a connection (PostgreSQL, Snowflake or Oracle), then add your own database login for it. Choose **Choose tables**, sync the schema and tick the tables the AI may use. Use a read-only database login. When QueryWise runs in Docker, `localhost` means the container, so use `host.docker.internal` (Docker Desktop) to reach a database on your machine.

## Using the app

The [user guide](docs/USER_GUIDE.md) walks through adding a database, syncing the schema, choosing which tables the AI may use, configuring AI agents, asking questions, running and saving queries, and your preferences.

## What it does

- **Configuration** screen with three tabs: **Database**, **Agents** (named model setups with provider, model and encrypted API key; one is the default and each connection can pick its own) and **User preferences** (default connection, rows shown at a time).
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
deploy/     Hosted test environment (Caddy + Compose); see deploy/README.md
```

## Tests

```bash
# backend (integration tests need the sample database and are skipped otherwise)
cd backend && SAMPLEDB_HOST=localhost SAMPLEDB_PORT=5433 pytest

# frontend
cd frontend && npm test
```

Integration tests expect the sample database reachable with login `analyst` / `analyst`.

## Troubleshooting

- **Port already in use:** stop whatever uses 5173, 8000 or 5433, or change the left side of the `ports:` entries in `docker-compose.yml`.
- **Sample connection shows an error right after first start:** the sample database was still starting. The backend retries for about 30 seconds; reload the page or press Sync on the Tables page.
- **Start over:** `docker compose down -v` (Docker), or delete `backend/querywise.db` (local).
- **The API can't reach a database:** inside Compose use the service name (`sampledb`); for a database on your own machine use `host.docker.internal`.

## Not in this MVP

Deliberately simplified for a first local version; each is a clear next step:

- **Phase 2 and 3 features**: scheduled queries, charts and dashboards, the feedback loop, the cost guard, follow-up questions, sharing.
- **No Redis, Arq worker or pgvector yet.** Queries run on a thread pool inside the API (still cancellable), results sit in memory for 10 minutes, and table retrieval is keyword-based. The `appdb` in Compose is plain PostgreSQL.
- **Ask returns JSON**, not a server-sent-event stream; the steps are listed with the answer.
- **Sign-in** is a development login with seeded users, not OIDC. Roles (admin, editor, viewer) are enforced.
- **Snowflake and Oracle connectors are written but untested** against live databases (no emulator; Oracle's optional container and its copy of the sample tables are not set up). PostgreSQL is fully tested.
- **No migrations**: tables are created on start. Use Alembic before any real deployment.
- Plain textarea with highlighting for editing SQL instead of the Monaco editor.
