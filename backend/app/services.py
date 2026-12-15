"""Shared helpers: credentials, connectors, schema sync and loading."""
from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from .agent.validator import SchemaColumnInfo, SchemaTableInfo
from .connectors.base import ConnParams, Connector
from .connectors.registry import make_connector
from .models import Connection, Credential, SchemaColumn, SchemaTable, User, now
from .security import decrypt_secret, encrypt_secret


def save_credential(db: Session, conn_id: int, user_id: int, username: str, secret: dict) -> None:
    cred = db.scalar(select(Credential).where(Credential.connection_id == conn_id, Credential.user_id == user_id))
    blob = encrypt_secret(secret)
    if cred:
        cred.username, cred.ciphertext, cred.rotated_at = username, blob, now()
    else:
        db.add(Credential(connection_id=conn_id, user_id=user_id, username=username, ciphertext=blob))
    db.commit()


def get_credential(db: Session, conn_id: int, user_id: int) -> Credential | None:
    return db.scalar(select(Credential).where(Credential.connection_id == conn_id, Credential.user_id == user_id))


def make_user_connector(db: Session, conn: Connection, user: User) -> Connector:
    """A connector that signs in with this user's own database login."""
    cred = get_credential(db, conn.id, user.id)
    if not cred:
        raise HTTPException(400, f"Add your own login for “{conn.name}” first. Queries run under your database account.")
    return make_connector(
        ConnParams(
            type=conn.type, host=conn.host, port=conn.port, database=conn.database, warehouse=conn.warehouse,
            role=conn.role, username=cred.username, secret=decrypt_secret(cred.ciphertext), timeout_s=conn.timeout_s,
        )
    )


def get_connection(db: Session, conn_id: int) -> Connection:
    conn = db.get(Connection, conn_id)
    if not conn:
        raise HTTPException(404, "Connection not found")
    return conn


def sync_connection(db: Session, conn: Connection, connector: Connector) -> dict:
    """Read the database's schema. New tables start excluded; flags on existing ones are kept."""
    found = connector.introspect()
    existing = {
        (t.schema, t.name): t
        for t in db.scalars(
            select(SchemaTable).where(SchemaTable.connection_id == conn.id).options(selectinload(SchemaTable.columns))
        )
    }
    seen, added = set(), 0
    for info in found:
        key = (info.schema, info.name)
        seen.add(key)
        table = existing.get(key)
        if table is None:
            table = SchemaTable(connection_id=conn.id, schema=info.schema, name=info.name, included=False)
            db.add(table)
            added += 1
        table.kind, table.row_estimate = info.kind, info.row_estimate
        if info.description and not table.description:
            table.description = info.description
        old = {c.name: c for c in table.columns}
        table.columns = []
        for pos, ci in enumerate(info.columns):
            prev = old.get(ci.name)
            table.columns.append(
                SchemaColumn(
                    position=pos, name=ci.name, data_type=ci.data_type, nullable=ci.nullable, is_pk=ci.is_pk,
                    fk_ref=ci.fk_ref, description=(prev.description if prev and prev.description else ci.description),
                    excluded=prev.excluded if prev else False, sensitive=prev.sensitive if prev else False,
                )
            )
    removed = 0
    for key, table in existing.items():
        if key not in seen:
            db.delete(table)
            removed += 1
    conn.last_synced_at = now()
    db.commit()
    return {"tables": len(found), "added": added, "removed": removed}


def load_schema(db: Session, conn_id: int) -> list[SchemaTableInfo]:
    tables = db.scalars(
        select(SchemaTable).where(SchemaTable.connection_id == conn_id).options(selectinload(SchemaTable.columns))
    ).all()
    return [
        SchemaTableInfo(
            t.schema, t.name, t.included,
            {c.name.lower(): SchemaColumnInfo(c.name, c.excluded, c.sensitive) for c in t.columns},
        )
        for t in tables
    ]
