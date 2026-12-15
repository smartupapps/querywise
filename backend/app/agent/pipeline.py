"""Question -> understand -> retrieve schema -> generate SQL -> check (with up to two repairs) -> show.
The agent has no tool that executes SQL; only a user's Run click does (see runs.py)."""
import re

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from ..llm import get_provider
from ..llm.base import GenerateRequest, LLMError
from ..models import Agent, Connection, Question, SchemaTable, User
from ..services import get_credential, load_schema, make_user_connector
from .validator import Check, Validation, validate

MAX_REPAIRS = 2
WRITE_WORDS = re.compile(r"\b(delete|drop|truncate|insert|update|alter|create|grant)\b", re.I)


def _tokens(text: str) -> set[str]:
    return {w.rstrip("s") for w in re.findall(r"[a-z0-9_]+", text.lower()) if len(w) > 2}


def retrieve(db: Session, conn: Connection, question: str, limit: int = 10) -> list[SchemaTable]:
    """Keyword retrieval over included tables, plus tables linked by foreign keys so joins are possible."""
    tables = db.scalars(
        select(SchemaTable)
        .where(SchemaTable.connection_id == conn.id, SchemaTable.included.is_(True))
        .options(selectinload(SchemaTable.columns))
    ).all()
    q = _tokens(question)

    def score(t: SchemaTable) -> int:
        s = 3 * len(q & _tokens(t.name.replace("_", " "))) + len(q & _tokens(t.description))
        for c in t.columns:
            if not c.excluded:
                s += len(q & _tokens(c.name.replace("_", " "))) + len(q & _tokens(c.description))
        return s

    ranked = sorted(tables, key=score, reverse=True)
    picked = [t for t in ranked if score(t) > 0][:limit] or ranked[:limit]
    by_key = {f"{t.schema}.{t.name}": t for t in tables}
    chosen = {f"{t.schema}.{t.name}": t for t in picked}
    for t in list(picked):  # add foreign-key neighbours
        for c in t.columns:
            if c.fk_ref and not c.excluded:
                ref = ".".join(c.fk_ref.split(".")[:2])
                if ref in by_key:
                    chosen.setdefault(ref, by_key[ref])
    for other in tables:  # tables that point at a chosen table
        if any(c.fk_ref and ".".join(c.fk_ref.split(".")[:2]) in chosen for c in other.columns):
            if len(chosen) < limit + 5:
                chosen.setdefault(f"{other.schema}.{other.name}", other)
    return list(chosen.values())


def schema_ddl(tables: list[SchemaTable]) -> str:
    """Compact DDL for the prompt. Hidden columns never appear; sensitive ones are flagged."""
    out = []
    for t in tables:
        if t.description:
            out.append(f"-- {t.description}")
        lines = []
        for c in t.columns:
            if c.excluded:
                continue
            line = f"  {c.name} {c.data_type}"
            if c.is_pk:
                line += " PRIMARY KEY"
            if c.fk_ref:
                line += f" REFERENCES {c.fk_ref.rsplit('.', 1)[0]}({c.fk_ref.rsplit('.', 1)[1]})"
            notes = []
            if c.sensitive:
                notes.append("SENSITIVE: never select or filter on this")
            if c.description:
                notes.append(c.description)
            lines.append(line + (f"  -- {'; '.join(notes)}" if notes else ""))
        out.append(f"CREATE TABLE {t.schema}.{t.name} (\n" + ",\n".join(lines) + "\n);")
    return "\n".join(out)


def dry_run(db: Session, conn: Connection, user: User, sql: str) -> tuple[str, str]:
    """Check 6. Returns (status, detail): ok | skip | fail."""
    if not get_credential(db, conn.id, user.id):
        return "skip", "Add your database login to enable the dry run."
    try:
        make_user_connector(db, conn, user).explain(sql)
    except Exception as e:  # noqa: BLE001
        return "fail", str(e).strip().splitlines()[0]
    return "ok", ""


def full_check(db: Session, conn: Connection, user: User, sql: str, dialect: str) -> Validation:
    v = validate(sql, dialect, load_schema(db, conn.id), conn.row_limit)
    if not v.ok:
        return v
    status, detail = dry_run(db, conn, user, v.sql)
    v.checks.append(Check("Dry run on the database", status, detail))
    if status == "fail":
        v.ok, v.code, v.message = False, "dry_run", f"The database rejected the query: {detail}"
    return v


def pick_agent(db: Session, conn: Connection) -> Agent | None:
    """The connection's own agent, else the default agent."""
    if conn.agent_id and (a := db.get(Agent, conn.agent_id)):
        return a
    return db.scalar(select(Agent).where(Agent.is_default.is_(True)))


def ask(db: Session, user: User, conn: Connection, text: str) -> Question:
    from ..connectors.registry import CONNECTORS

    dialect = CONNECTORS[conn.type].dialect
    steps = [{"name": "Understand", "detail": "Read the question."}]
    q = Question(user_id=user.id, connection_id=conn.id, text=text, status="error")
    agent = pick_agent(db, conn)
    if not agent:
        q.status, q.message = "unsupported", "No agent is configured. An admin can add one in Configuration > Agents."
        return _save(db, q, steps)
    q.agent_id = agent.id
    provider = get_provider(agent)

    tables = retrieve(db, conn, text)
    if not tables:
        q.message = "No tables are included for this connection. An admin needs to choose tables first."
        return _save(db, q, steps)
    steps.append({"name": "Retrieve schema", "detail": f"Picked {len(tables)} tables: " +
                  ", ".join(f"{t.schema}.{t.name}" for t in tables)})
    ddl = schema_ddl(tables)

    req = GenerateRequest(text, dialect, ddl)
    v: Validation | None = None
    for attempt in range(MAX_REPAIRS + 1):
        try:
            gen = provider.generate_sql(req)
        except LLMError as e:
            q.status, q.message = "unsupported", str(e)
            steps.append({"name": "Generate SQL", "detail": f"Failed: {e}"})
            return _save(db, q, steps)
        steps.append({"name": "Generate SQL", "detail": f"Agent “{agent.name}” wrote SQL (attempt {attempt + 1})."})
        v = full_check(db, conn, user, gen.sql.rstrip(";"), dialect)
        steps.append({"name": "Check", "detail": "Passed all checks." if v.ok else v.message})
        q.generated_sql, q.explanation = (v.sql if v.ok else gen.sql), gen.explanation
        q.tables_used = v.tables if v.ok else gen.tables_used
        q.checks = [c.__dict__ for c in v.checks]
        if v.ok or not v.retryable or attempt == MAX_REPAIRS:
            break
        req = GenerateRequest(text, dialect, ddl, previous_sql=gen.sql, error=v.message)

    assert v is not None
    if v.ok:
        q.status = "ok"
    else:
        q.status = "refused" if v.code in {"not_read_only", "blocked_function", "sensitive", "excluded"} else "error"
        q.message = v.message
        if q.status == "refused" and v.code == "not_read_only" and WRITE_WORDS.search(text):
            q.message = "QueryWise only runs read-only queries, so it can't change data. " + v.message
    return _save(db, q, steps)


def _save(db: Session, q: Question, steps: list) -> Question:
    q.steps = steps  # transient, returned to the client; not stored
    db.add(q)
    db.commit()
    return q
