"""REST API under /api/v1."""
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel, Field
from sqlalchemy import or_, select
from sqlalchemy.orm import Session, selectinload

from . import runs as run_manager
from .agent import pipeline
from .agent.validator import validate
from .connectors.base import ConnParams
from .connectors.registry import CONNECTORS, make_connector
from .db import get_db
from .models import (
    Agent, Connection, Feedback, Question, QueryRun, SavedQuery, SchemaColumn, SchemaTable, User, UserPreference,
)
from .llm import DEFAULT_MODELS, PROVIDERS, get_provider
from .llm.base import GenerateRequest, LLMError
from .security import current_user, encrypt_secret, make_token, require_admin, require_editor
from .services import (
    get_connection, get_credential, load_schema, make_user_connector, save_credential, sync_connection,
)

router = APIRouter(prefix="/api/v1")

SUGGESTIONS = [
    "How many orders were placed last month?",
    "What are the top 5 products by revenue this year?",
    "What is revenue by region for delivered orders?",
    "Which customers have not ordered in the last 90 days?",
    "What share of payments uses UPI?",
]


# ---------- sign-in (development login stands in for OIDC) ----------
class LoginIn(BaseModel):
    email: str


def user_out(u: User) -> dict:
    return {"id": u.id, "email": u.email, "name": u.name, "role": u.role}


@router.get("/auth/dev-users")
def dev_users(db: Session = Depends(get_db)):
    return [user_out(u) for u in db.scalars(select(User).order_by(User.id))]


@router.post("/auth/dev-login")
def dev_login(body: LoginIn, db: Session = Depends(get_db)):
    u = db.scalar(select(User).where(User.email == body.email.strip().lower()))
    if not u:
        raise HTTPException(404, "No such user. Use one of the seeded development users.")
    return {"token": make_token(u.id), "user": user_out(u)}


@router.get("/me")
def me(user: User = Depends(current_user)):
    return {"user": user_out(user), "suggestions": SUGGESTIONS}


@router.get("/members")
def members(db: Session = Depends(get_db), user: User = Depends(current_user)):
    return [user_out(u) for u in db.scalars(select(User).order_by(User.id))]


class RoleIn(BaseModel):
    role: str = Field(pattern="^(admin|editor|viewer)$")


@router.patch("/members/{uid}")
def set_role(uid: int, body: RoleIn, db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    u = db.get(User, uid)
    if not u:
        raise HTTPException(404, "User not found")
    u.role = body.role
    db.commit()
    return user_out(u)


# ---------- connections ----------
class ConnectionIn(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    type: str
    host: str = ""
    port: int | None = None
    database: str = ""
    warehouse: str = ""
    role: str = ""
    row_limit: int = Field(default=1000, ge=1, le=100000)
    timeout_s: int = Field(default=30, ge=1, le=600)
    agent_id: int | None = None  # empty: use the default agent


def _check_agent(db: Session, agent_id: int | None) -> None:
    if agent_id is not None and not db.get(Agent, agent_id):
        raise HTTPException(422, "That agent does not exist")


def conn_out(c: Connection, db: Session, user: User) -> dict:
    tables = db.scalars(select(SchemaTable).where(SchemaTable.connection_id == c.id)).all()
    return {
        "id": c.id, "name": c.name, "type": c.type, "host": c.host, "port": c.port, "database": c.database,
        "warehouse": c.warehouse, "role": c.role, "row_limit": c.row_limit, "timeout_s": c.timeout_s,
        "last_synced_at": c.last_synced_at, "agent_id": c.agent_id, "table_count": len(tables),
        "included_count": sum(t.included for t in tables),
        "has_credential": get_credential(db, c.id, user.id) is not None,  # the secret itself is never returned
    }


@router.get("/connections")
def list_connections(db: Session = Depends(get_db), user: User = Depends(current_user)):
    return [conn_out(c, db, user) for c in db.scalars(select(Connection).order_by(Connection.id))]


@router.post("/connections", status_code=201)
def create_connection(body: ConnectionIn, db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    if body.type not in CONNECTORS:
        raise HTTPException(422, f"Type must be one of: {', '.join(CONNECTORS)}")
    _check_agent(db, body.agent_id)
    c = Connection(**body.model_dump())
    db.add(c)
    db.commit()
    return conn_out(c, db, admin)


@router.patch("/connections/{cid}")
def update_connection(cid: int, body: ConnectionIn, db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    c = get_connection(db, cid)
    _check_agent(db, body.agent_id)
    for k, v in body.model_dump().items():
        setattr(c, k, v)
    db.commit()
    return conn_out(c, db, admin)


@router.delete("/connections/{cid}", status_code=204)
def delete_connection(cid: int, db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    db.delete(get_connection(db, cid))
    db.commit()


class CredentialIn(BaseModel):
    username: str = Field(min_length=1)
    password: str = ""
    private_key: str = ""  # Snowflake key-pair sign-in


@router.put("/connections/{cid}/credential", status_code=204)
def put_credential(cid: int, body: CredentialIn, db: Session = Depends(get_db), user: User = Depends(current_user)):
    get_connection(db, cid)
    secret = {k: v for k, v in {"password": body.password, "private_key": body.private_key}.items() if v}
    save_credential(db, cid, user.id, body.username, secret)


class ConnectionDraftTestIn(ConnectionIn):
    """Unsaved connection settings plus a login, so an admin can try them before saving."""
    name: str = Field(default="New connection", max_length=100)
    username: str = Field(min_length=1)
    password: str = ""
    private_key: str = ""


@router.post("/connections/test")
def test_connection_draft(body: ConnectionDraftTestIn, admin: User = Depends(require_admin)):
    """Try a connection before it is saved. Nothing is stored, and the login is never echoed back."""
    if body.type not in CONNECTORS:
        raise HTTPException(422, f"Type must be one of: {', '.join(CONNECTORS)}")
    secret = {k: v for k, v in {"password": body.password, "private_key": body.private_key}.items() if v}
    connector = make_connector(
        ConnParams(
            type=body.type, host=body.host, port=body.port, database=body.database, warehouse=body.warehouse,
            role=body.role, username=body.username, secret=secret, timeout_s=body.timeout_s,
        )
    )
    return connector.test().__dict__


@router.post("/connections/{cid}/test")
def test_connection(cid: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    r = make_user_connector(db, get_connection(db, cid), user).test()
    return r.__dict__


@router.post("/connections/{cid}/sync")
def sync(cid: int, db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    conn = get_connection(db, cid)
    try:
        return sync_connection(db, conn, make_user_connector(db, conn, admin))
    except HTTPException:
        raise
    except Exception as e:  # noqa: BLE001
        raise HTTPException(502, f"Schema sync failed: {str(e).strip().splitlines()[0]}")


@router.get("/connections/{cid}/schema")
def get_schema(cid: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    get_connection(db, cid)
    tables = db.scalars(
        select(SchemaTable).where(SchemaTable.connection_id == cid)
        .options(selectinload(SchemaTable.columns)).order_by(SchemaTable.schema, SchemaTable.name)
    ).all()
    return [
        {
            "id": t.id, "schema": t.schema, "name": t.name, "kind": t.kind, "included": t.included,
            "description": t.description, "row_estimate": t.row_estimate,
            "columns": [
                {"id": c.id, "name": c.name, "data_type": c.data_type, "nullable": c.nullable, "is_pk": c.is_pk,
                 "fk_ref": c.fk_ref, "excluded": c.excluded, "sensitive": c.sensitive, "description": c.description}
                for c in t.columns
            ],
        }
        for t in tables
    ]


class TablePatch(BaseModel):
    id: int
    included: bool | None = None
    description: str | None = None


class ColumnPatch(BaseModel):
    id: int
    excluded: bool | None = None
    sensitive: bool | None = None
    description: str | None = None


class SchemaPatch(BaseModel):
    tables: list[TablePatch] = []
    columns: list[ColumnPatch] = []


@router.patch("/connections/{cid}/schema")
def patch_schema(cid: int, body: SchemaPatch, db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    get_connection(db, cid)
    for p in body.tables:
        t = db.get(SchemaTable, p.id)
        if t and t.connection_id == cid:
            for k, v in p.model_dump(exclude={"id"}, exclude_none=True).items():
                setattr(t, k, v)
    for p in body.columns:
        c = db.get(SchemaColumn, p.id)
        if c and c.table.connection_id == cid:
            for k, v in p.model_dump(exclude={"id"}, exclude_none=True).items():
                setattr(c, k, v)
    db.commit()
    return {"ok": True}


# ---------- agents ----------
class AgentIn(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    provider: str
    model: str = Field(default="", max_length=200)
    base_url: str = Field(default="", max_length=300)
    max_tokens: int = Field(default=1500, ge=100, le=32000)
    api_key: str | None = None  # write-only; omitted or empty keeps the stored key
    is_default: bool = False


def agent_out(a: Agent) -> dict:
    return {
        "id": a.id, "name": a.name, "provider": a.provider, "model": a.model, "base_url": a.base_url,
        "max_tokens": a.max_tokens, "is_default": a.is_default,
        "has_key": a.api_key_ciphertext is not None,  # the key itself is never returned
    }


def get_agent(db: Session, aid: int) -> Agent:
    a = db.get(Agent, aid)
    if not a:
        raise HTTPException(404, "Agent not found")
    return a


def _apply_agent(db: Session, a: Agent, body: AgentIn) -> None:
    if body.provider not in PROVIDERS:
        raise HTTPException(422, f"Provider must be one of: {', '.join(PROVIDERS)}")
    clash = db.scalar(select(Agent).where(Agent.name == body.name, Agent.id != (a.id or 0)))
    if clash:
        raise HTTPException(422, "Another agent already has that name")
    a.name, a.provider, a.base_url, a.max_tokens = body.name, body.provider, body.base_url.strip(), body.max_tokens
    a.model = body.model.strip() or DEFAULT_MODELS.get(body.provider, "")
    if body.api_key:
        a.api_key_ciphertext = encrypt_secret({"api_key": body.api_key.strip()})
    if body.provider == "fake":
        a.api_key_ciphertext = None
    if body.is_default:
        for other in db.scalars(select(Agent).where(Agent.is_default.is_(True))):
            other.is_default = False
        a.is_default = True
    elif a.id is None and not db.scalar(select(Agent).where(Agent.is_default.is_(True))):
        a.is_default = True  # the first agent is the default


@router.get("/agents")
def list_agents(db: Session = Depends(get_db), user: User = Depends(current_user)):
    return [agent_out(a) for a in db.scalars(select(Agent).order_by(Agent.id))]


@router.post("/agents", status_code=201)
def create_agent(body: AgentIn, db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    a = Agent()
    _apply_agent(db, a, body)
    db.add(a)
    db.commit()
    return agent_out(a)


@router.patch("/agents/{aid}")
def update_agent(aid: int, body: AgentIn, db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    a = get_agent(db, aid)
    was_default = a.is_default
    _apply_agent(db, a, body)
    a.is_default = a.is_default or was_default  # unset a default by choosing another one
    db.commit()
    return agent_out(a)


@router.delete("/agents/{aid}", status_code=204)
def delete_agent(aid: int, db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    a = get_agent(db, aid)
    if a.is_default:
        raise HTTPException(409, "This is the default agent. Make another agent the default first.")
    db.delete(a)  # connections that used it fall back to the default (FK sets null)
    db.execute(Connection.__table__.update().where(Connection.agent_id == aid).values(agent_id=None))
    db.commit()


@router.post("/agents/{aid}/test")
def test_agent(aid: int, db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    import time

    a = get_agent(db, aid)
    start = time.monotonic()
    try:
        r = get_provider(a).generate_sql(GenerateRequest(
            "How many orders were placed last month?", "postgres",
            "CREATE TABLE shop.orders (order_id integer PRIMARY KEY, order_date date);"))
    except LLMError as e:
        return {"ok": False, "message": str(e), "latency_ms": int((time.monotonic() - start) * 1000)}
    return {"ok": True, "message": f"The agent answered with: {r.sql[:120]}",
            "latency_ms": int((time.monotonic() - start) * 1000)}


# ---------- user preferences ----------
class PreferencesIn(BaseModel):
    default_connection_id: int | None = None
    results_page_size: int = Field(default=100, ge=10, le=1000)


def prefs_out(p: UserPreference | None) -> dict:
    return {"default_connection_id": p.default_connection_id if p else None,
            "results_page_size": p.results_page_size if p else 100}


@router.get("/me/preferences")
def get_preferences(db: Session = Depends(get_db), user: User = Depends(current_user)):
    return prefs_out(db.get(UserPreference, user.id))


@router.put("/me/preferences")
def put_preferences(body: PreferencesIn, db: Session = Depends(get_db), user: User = Depends(current_user)):
    if body.default_connection_id is not None:
        get_connection(db, body.default_connection_id)
    p = db.get(UserPreference, user.id) or UserPreference(user_id=user.id)
    p.default_connection_id, p.results_page_size = body.default_connection_id, body.results_page_size
    db.add(p)
    db.commit()
    return prefs_out(p)


# ---------- ask, estimate, runs ----------
class AskIn(BaseModel):
    connection_id: int
    question: str = Field(min_length=1, max_length=2000)


def question_out(q: Question) -> dict:
    return {
        "id": q.id, "connection_id": q.connection_id, "question": q.text, "status": q.status, "message": q.message,
        "sql": q.generated_sql, "explanation": q.explanation, "tables_used": q.tables_used, "checks": q.checks,
        "steps": getattr(q, "steps", []), "agent_id": q.agent_id, "created_at": q.created_at,
    }


@router.post("/ask")
def ask(body: AskIn, db: Session = Depends(get_db), user: User = Depends(current_user)):
    conn = get_connection(db, body.connection_id)
    return question_out(pipeline.ask(db, user, conn, body.question.strip()))


class EstimateIn(BaseModel):
    connection_id: int
    sql: str = Field(min_length=1)


@router.post("/estimate")
def estimate(body: EstimateIn, db: Session = Depends(get_db), user: User = Depends(current_user)):
    conn = get_connection(db, body.connection_id)
    v = pipeline.full_check(db, conn, user, body.sql.strip().rstrip(";"), CONNECTORS[conn.type].dialect)
    return {"ok": v.ok, "sql": v.sql, "code": v.code, "message": v.message, "tables": v.tables,
            "checks": [c.__dict__ for c in v.checks]}


class RunIn(BaseModel):
    connection_id: int | None = None
    question_id: int | None = None
    saved_query_id: int | None = None
    sql: str | None = None  # edited SQL, checked again


@router.post("/runs", status_code=202)
def create_run(body: RunIn, db: Session = Depends(get_db), user: User = Depends(require_editor)):
    q = db.get(Question, body.question_id) if body.question_id else None
    saved = db.get(SavedQuery, body.saved_query_id) if body.saved_query_id else None
    if saved and saved.owner_id != user.id:
        raise HTTPException(404, "Saved query not found")
    conn_id = body.connection_id or (q.connection_id if q else saved.connection_id if saved else None)
    sql = body.sql or (q.generated_sql if q else saved.sql if saved else None)
    if not conn_id or not sql:
        raise HTTPException(422, "Send a question_id, a saved_query_id, or connection_id with sql.")
    conn = get_connection(db, conn_id)
    original = (q.generated_sql if q else saved.sql if saved else None)
    edited = original is not None and sql.strip() != original.strip()

    # /runs always checks the SQL again, even when it came from /ask: the user may have edited it.
    v = pipeline.full_check(db, conn, user, sql.strip().rstrip(";"), CONNECTORS[conn.type].dialect)
    run = QueryRun(user_id=user.id, connection_id=conn.id, question_id=q.id if q else None,
                   saved_query_id=saved.id if saved else None, final_sql=v.sql, user_edited=edited)
    if not v.ok:
        run.status, run.error = "blocked", v.message
        db.add(run)
        db.commit()
        return run_out(run, {"checks": [c.__dict__ for c in v.checks]})
    connector = make_user_connector(db, conn, user)
    db.add(run)
    db.commit()
    run_manager.start(run.id, connector, v.sql, conn.row_limit, conn.timeout_s)
    return run_out(run, {"checks": [c.__dict__ for c in v.checks]})


def run_out(r: QueryRun, extra: dict | None = None) -> dict:
    return {"id": r.id, "status": r.status, "row_count": r.row_count, "duration_ms": r.duration_ms,
            "error": r.error, "sql": r.final_sql, "user_edited": r.user_edited, **(extra or {})}


def _own_run(db: Session, rid: int, user: User) -> QueryRun:
    r = db.get(QueryRun, rid)
    if not r or r.user_id != user.id:
        raise HTTPException(404, "Run not found")
    return r


@router.get("/runs/{rid}")
def get_run(rid: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    r = _own_run(db, rid, user)
    db.refresh(r)
    return run_out(r)


@router.get("/runs/{rid}/rows")
def run_rows(rid: int, offset: int = 0, limit: int = Query(100, le=1000), db: Session = Depends(get_db),
             user: User = Depends(current_user)):
    _own_run(db, rid, user)
    res = run_manager.get_result(rid)
    if not res:
        raise HTTPException(410, "These results have expired. Run the query again.")
    return {"columns": res["columns"], "rows": res["rows"][offset:offset + limit], "total": len(res["rows"]),
            "truncated": res["truncated"]}


@router.get("/runs/{rid}/export")
def run_export(rid: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    _own_run(db, rid, user)
    res = run_manager.get_result(rid)
    if not res:
        raise HTTPException(410, "These results have expired. Run the query again.")
    return PlainTextResponse(run_manager.to_csv(res), media_type="text/csv",
                             headers={"Content-Disposition": f'attachment; filename="querywise-run-{rid}.csv"'})


@router.post("/runs/{rid}/cancel")
def cancel_run(rid: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    _own_run(db, rid, user)
    return {"cancelled": run_manager.cancel(rid)}


# ---------- history and feedback ----------
@router.get("/history")
def history(q: str = "", db: Session = Depends(get_db), user: User = Depends(current_user)):
    stmt = select(Question).where(Question.user_id == user.id).order_by(Question.id.desc()).limit(200)
    if q:
        stmt = stmt.where(or_(Question.text.ilike(f"%{q}%"), Question.generated_sql.ilike(f"%{q}%")))
    out = []
    for qu in db.scalars(stmt):
        runs = db.scalars(select(QueryRun).where(QueryRun.question_id == qu.id).order_by(QueryRun.id.desc())).all()
        out.append({**question_out(qu), "ran": any(r.status == "done" for r in runs),
                    "last_run": run_out(runs[0]) if runs else None})
    return out


class FeedbackIn(BaseModel):
    rating: str = Field(pattern="^(up|down)$")
    comment: str = ""
    corrected_sql: str = ""


@router.post("/questions/{qid}/feedback", status_code=201)
def feedback(qid: int, body: FeedbackIn, db: Session = Depends(get_db), user: User = Depends(current_user)):
    q = db.get(Question, qid)
    if not q or q.user_id != user.id:
        raise HTTPException(404, "Question not found")
    db.add(Feedback(question_id=qid, user_id=user.id, **body.model_dump()))
    db.commit()
    return {"ok": True}


# ---------- saved queries ----------
class SavedIn(BaseModel):
    connection_id: int
    name: str = Field(min_length=1, max_length=200)
    description: str = Field(min_length=1)
    sql: str = Field(min_length=1)
    source_question_id: int | None = None


class SavedPatch(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = Field(default=None, min_length=1)
    sql: str | None = Field(default=None, min_length=1)


def saved_out(s: SavedQuery) -> dict:
    return {"id": s.id, "connection_id": s.connection_id, "name": s.name, "description": s.description,
            "sql": s.sql, "source_question_id": s.source_question_id, "updated_at": s.updated_at}


@router.post("/saved-queries", status_code=201)
def save_query(body: SavedIn, db: Session = Depends(get_db), user: User = Depends(require_editor)):
    conn = get_connection(db, body.connection_id)
    # Same checks as running: a saved query can never hold SQL that would be refused.
    v = validate(body.sql.strip().rstrip(";"), CONNECTORS[conn.type].dialect, load_schema(db, conn.id), conn.row_limit)
    if not v.ok:
        raise HTTPException(422, v.message)
    s = SavedQuery(owner_id=user.id, connection_id=conn.id, name=body.name.strip(), description=body.description.strip(),
                   sql=v.sql, source_question_id=body.source_question_id)
    db.add(s)
    db.commit()
    return saved_out(s)


@router.get("/saved-queries")
def list_saved(q: str = "", db: Session = Depends(get_db), user: User = Depends(current_user)):
    stmt = select(SavedQuery).where(SavedQuery.owner_id == user.id).order_by(SavedQuery.updated_at.desc())
    if q:
        stmt = stmt.where(or_(SavedQuery.name.ilike(f"%{q}%"), SavedQuery.description.ilike(f"%{q}%")))
    return [saved_out(s) for s in db.scalars(stmt)]


def _own_saved(db: Session, sid: int, user: User) -> SavedQuery:
    s = db.get(SavedQuery, sid)
    if not s or s.owner_id != user.id:
        raise HTTPException(404, "Saved query not found")
    return s


@router.get("/saved-queries/{sid}")
def get_saved(sid: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    return saved_out(_own_saved(db, sid, user))


@router.patch("/saved-queries/{sid}")
def patch_saved(sid: int, body: SavedPatch, db: Session = Depends(get_db), user: User = Depends(require_editor)):
    s = _own_saved(db, sid, user)
    data = body.model_dump(exclude_none=True)
    if "sql" in data:
        conn = get_connection(db, s.connection_id)
        v = validate(data["sql"].strip().rstrip(";"), CONNECTORS[conn.type].dialect, load_schema(db, conn.id), conn.row_limit)
        if not v.ok:
            raise HTTPException(422, v.message)
        data["sql"] = v.sql
    for k, val in data.items():
        setattr(s, k, val.strip() if k != "sql" else val)
    s.updated_at = datetime.now().astimezone()
    db.commit()
    return saved_out(s)


@router.delete("/saved-queries/{sid}", status_code=204)
def delete_saved(sid: int, db: Session = Depends(get_db), user: User = Depends(require_editor)):
    db.delete(_own_saved(db, sid, user))
    db.commit()
