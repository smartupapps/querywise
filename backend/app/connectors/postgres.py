import psycopg

from .base import ColumnInfo, ConnParams, Connector, ExecResult, TableInfo, TestResult

SYSTEM_SCHEMAS = ("pg_catalog", "information_schema")


class PostgresConnector(Connector):
    dialect = "postgres"

    def __init__(self, params: ConnParams):
        super().__init__(params)
        self._conn: psycopg.Connection | None = None

    def _connect(self, timeout_s: int | None = None) -> psycopg.Connection:
        p = self.params
        t = (timeout_s or p.timeout_s) * 1000
        return psycopg.connect(
            host=p.host,
            port=p.port or 5432,
            dbname=p.database,
            user=p.username,
            password=p.secret.get("password", ""),
            connect_timeout=10,
            # Read-only session and statement timeout are set on the session itself.
            options=f"-c default_transaction_read_only=on -c statement_timeout={t}",
            autocommit=False,
        )

    def test(self) -> TestResult:
        try:
            with self._connect() as conn, conn.cursor() as cur:
                cur.execute("select current_user")
                user = cur.fetchone()[0]
                cur.execute(
                    """select count(*) from pg_class c join pg_namespace n on n.oid = c.relnamespace
                       where c.relkind in ('r','p') and n.nspname not in ('pg_catalog','information_schema')
                         and n.nspname not like 'pg_toast%%'
                         and (has_table_privilege(c.oid, 'INSERT') or has_table_privilege(c.oid, 'UPDATE')
                              or has_table_privilege(c.oid, 'DELETE'))"""
                )
                writable = cur.fetchone()[0]
        except Exception as e:  # noqa: BLE001
            return TestResult(False, f"Could not connect: {e}")
        if writable:
            return TestResult(
                True,
                f"Connected as {user}.",
                can_write=True,
                warnings=[
                    f"This login can write to {writable} table(s). QueryWise still opens read-only "
                    "sessions, but a read-only database user is the strongest guard."
                ],
            )
        return TestResult(True, f"Connected as {user}. This login is read-only.")

    def introspect(self) -> list[TableInfo]:
        tables: dict[tuple[str, str], TableInfo] = {}
        with self._connect() as conn, conn.cursor() as cur:
            cur.execute(
                """select n.nspname, c.relname, c.relkind, obj_description(c.oid, 'pg_class'), c.reltuples::bigint
                   from pg_class c join pg_namespace n on n.oid = c.relnamespace
                   where c.relkind in ('r','p','v','m') and n.nspname not in ('pg_catalog','information_schema')
                     and n.nspname not like 'pg_toast%%' and has_table_privilege(c.oid, 'SELECT')
                   order by 1, 2"""
            )
            for schema, name, kind, comment, est in cur.fetchall():
                tables[(schema, name)] = TableInfo(
                    schema, name, "table" if kind in ("r", "p") else "view", comment or "",
                    est if est is not None and est >= 0 else None,
                )
            cur.execute(
                """select n.nspname, c.relname, a.attname, format_type(a.atttypid, a.atttypmod),
                          not a.attnotnull, col_description(c.oid, a.attnum)
                   from pg_attribute a join pg_class c on c.oid = a.attrelid
                   join pg_namespace n on n.oid = c.relnamespace
                   where a.attnum > 0 and not a.attisdropped and c.relkind in ('r','p','v','m')
                   order by n.nspname, c.relname, a.attnum"""
            )
            cols: dict[tuple[str, str, str], ColumnInfo] = {}
            for schema, table, col, typ, nullable, comment in cur.fetchall():
                if (schema, table) in tables:
                    ci = ColumnInfo(col, typ, nullable, description=comment or "")
                    cols[(schema, table, col)] = ci
                    tables[(schema, table)].columns.append(ci)
            cur.execute(
                """select n.nspname, c.relname, a.attname, con.contype, fn.nspname, fc.relname, fa.attname
                   from pg_constraint con
                   join pg_class c on c.oid = con.conrelid join pg_namespace n on n.oid = c.relnamespace
                   cross join lateral unnest(con.conkey, con.confkey) as k(ck, fk)
                   join pg_attribute a on a.attrelid = con.conrelid and a.attnum = k.ck
                   left join pg_class fc on fc.oid = con.confrelid
                   left join pg_namespace fn on fn.oid = fc.relnamespace
                   left join pg_attribute fa on fa.attrelid = con.confrelid and fa.attnum = k.fk
                   where con.contype in ('p','f')"""
            )
            for schema, table, col, ctype, fschema, ftable, fcol in cur.fetchall():
                ci = cols.get((schema, table, col))
                if not ci:
                    continue
                if ctype == "p":
                    ci.is_pk = True
                else:
                    ci.fk_ref = f"{fschema}.{ftable}.{fcol}"
        return list(tables.values())

    def explain(self, sql: str) -> str:
        with self._connect() as conn, conn.cursor() as cur:
            cur.execute("EXPLAIN " + sql)
            return "\n".join(r[0] for r in cur.fetchall())

    def execute(self, sql: str, max_rows: int, timeout_s: int) -> ExecResult:
        self._conn = self._connect(timeout_s)
        try:
            with self._conn.cursor() as cur:
                cur.execute("SET TRANSACTION READ ONLY")
                cur.execute(sql)
                columns = [d.name for d in cur.description or []]
                rows = cur.fetchmany(max_rows + 1)
            truncated = len(rows) > max_rows
            return ExecResult(columns, [list(r) for r in rows[:max_rows]], truncated)
        finally:
            try:
                self._conn.rollback()
                self._conn.close()
            finally:
                self._conn = None

    def cancel(self) -> None:
        if self._conn is not None:
            self._conn.cancel()
