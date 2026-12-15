"""Snowflake connector. Needs `pip install '.[snowflake]'`. Not testable locally (no Snowflake emulator);
verify against a trial account. Each user signs in with their own login (password or RSA key pair)."""
from .base import ColumnInfo, ConnParams, Connector, ExecResult, TableInfo, TestResult


class SnowflakeConnector(Connector):
    dialect = "snowflake"

    def __init__(self, params: ConnParams):
        super().__init__(params)
        self._conn = None
        self._query_id: str | None = None

    def _connect(self, timeout_s: int | None = None):
        import snowflake.connector  # lazy: optional dependency

        p = self.params
        kwargs = dict(
            account=p.host, user=p.username, database=p.database or None,
            warehouse=p.warehouse or None, role=p.role or None,
            session_parameters={"STATEMENT_TIMEOUT_IN_SECONDS": timeout_s or p.timeout_s},
            login_timeout=15,
        )
        if p.secret.get("private_key"):
            from cryptography.hazmat.primitives import serialization

            key = serialization.load_pem_private_key(p.secret["private_key"].encode(), password=None)
            kwargs["private_key"] = key.private_bytes(
                serialization.Encoding.DER, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()
            )
        else:
            kwargs["password"] = p.secret.get("password", "")
        return snowflake.connector.connect(**kwargs)

    def test(self) -> TestResult:
        try:
            conn = self._connect()
            cur = conn.cursor()
            cur.execute("select current_user(), current_role()")
            user, role = cur.fetchone()
            cur.execute("show grants to role " + role)
            privs = {str(r[1]).upper() for r in cur.fetchall()}
            conn.close()
        except Exception as e:  # noqa: BLE001
            return TestResult(False, f"Could not connect: {e}")
        can_write = bool(privs & {"INSERT", "UPDATE", "DELETE", "TRUNCATE", "OWNERSHIP"})
        warn = ["This role can write data. Name a SELECT-only role on the connection."] if can_write else []
        return TestResult(True, f"Connected as {user} using role {role}.", can_write, warn)

    def introspect(self) -> list[TableInfo]:
        conn = self._connect()
        cur = conn.cursor()
        db = self.params.database
        cur.execute(
            f"select table_schema, table_name, table_type, comment, row_count from {db}.information_schema.tables "
            "where table_schema <> 'INFORMATION_SCHEMA'"
        )
        tables = {
            (s, n): TableInfo(s, n, "view" if "VIEW" in t else "table", c or "", r)
            for s, n, t, c, r in cur.fetchall()
        }
        cur.execute(
            f"select table_schema, table_name, column_name, data_type, is_nullable, comment "
            f"from {db}.information_schema.columns where table_schema <> 'INFORMATION_SCHEMA' "
            "order by table_schema, table_name, ordinal_position"
        )
        for s, n, c, t, nullable, comment in cur.fetchall():
            if (s, n) in tables:
                tables[(s, n)].columns.append(ColumnInfo(c, t, nullable == "YES", description=comment or ""))
        conn.close()
        return list(tables.values())

    def explain(self, sql: str) -> str:
        conn = self._connect()
        try:
            cur = conn.cursor()
            cur.execute("EXPLAIN USING TEXT " + sql)
            return "\n".join(str(r[0]) for r in cur.fetchall())
        finally:
            conn.close()

    def execute(self, sql: str, max_rows: int, timeout_s: int) -> ExecResult:
        self._conn = self._connect(timeout_s)
        try:
            cur = self._conn.cursor()
            cur.execute(sql)
            self._query_id = cur.sfqid
            columns = [d[0] for d in cur.description or []]
            rows = cur.fetchmany(max_rows + 1)
            return ExecResult(columns, [list(r) for r in rows[:max_rows]], len(rows) > max_rows)
        finally:
            self._conn.close()
            self._conn = None

    def cancel(self) -> None:
        if self._conn is not None and self._query_id:
            self._conn.cursor().execute(f"select system$cancel_query('{self._query_id}')")
