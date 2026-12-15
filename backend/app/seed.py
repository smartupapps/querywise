"""Development seed: users, and the sample shop connection (schema synced with sensible defaults)."""
import logging
import time

from sqlalchemy import select
from sqlalchemy.orm import Session

from .config import get_settings
from .models import Agent, Connection, SchemaTable, User
from .security import encrypt_secret
from .services import get_credential, make_user_connector, save_credential, sync_connection

log = logging.getLogger("querywise.seed")

DEV_USERS = [
    ("admin@querywise.local", "Asha Admin", "admin"),
    ("analyst@querywise.local", "Ravi Analyst", "editor"),
    ("viewer@querywise.local", "Veda Viewer", "viewer"),
]
SENSITIVE = {("customers", "email"), ("customers", "phone")}
EXCLUDED_TABLES = {"employee_salaries"}


def seed_default_agent(db: Session) -> None:
    """First start only: turn the old .env model settings into the default agent."""
    if db.scalar(select(Agent)):
        return
    s = get_settings()
    model = {"ollama": s.ollama_model, "anthropic": s.anthropic_model}.get(s.llm_provider, "")
    key = encrypt_secret({"api_key": s.anthropic_api_key}) if s.llm_provider == "anthropic" and s.anthropic_api_key else None
    db.add(Agent(name="Default agent", provider=s.llm_provider, model=model,
                 base_url=s.ollama_url if s.llm_provider == "ollama" else "", api_key_ciphertext=key, is_default=True))
    db.commit()


def seed(db: Session) -> None:
    seed_default_agent(db)
    for email, name, role in DEV_USERS:
        if not db.scalar(select(User).where(User.email == email)):
            db.add(User(email=email, name=name, role=role))
    db.commit()
    s = get_settings()
    if not s.seed_demo or db.scalar(select(Connection)):
        return
    conn = Connection(name="Sample shop", type="postgres", host=s.sampledb_host, port=s.sampledb_port,
                      database=s.sampledb_name, row_limit=s.default_row_limit, timeout_s=s.default_timeout_s)
    db.add(conn)
    db.commit()
    # Local only: the seeded database role `analyst` stands in for each user's own login.
    for u in db.scalars(select(User)):
        save_credential(db, conn.id, u.id, "analyst", {"password": "analyst"})
    sync_demo(db, conn)


def sync_demo(db: Session, conn: Connection) -> None:
    admin = db.scalar(select(User).where(User.role == "admin"))
    for attempt in range(1, get_settings().seed_sync_attempts + 1):  # sample database may still be starting
        try:
            sync_connection(db, conn, make_user_connector(db, conn, admin))
            break
        except Exception as e:  # noqa: BLE001
            if attempt == get_settings().seed_sync_attempts:
                log.warning("Sample database not reachable (%s). Press Sync on the Connections page.", e)
                return
            time.sleep(3)
    for t in db.scalars(select(SchemaTable).where(SchemaTable.connection_id == conn.id)):
        t.included = t.schema == "shop" and t.name not in EXCLUDED_TABLES
        for c in t.columns:
            c.sensitive = (t.name, c.name) in SENSITIVE
    db.commit()
