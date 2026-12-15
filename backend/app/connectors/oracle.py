"""Oracle connector using python-oracledb in thin mode (no Oracle client needed).
Needs `pip install '.[oracle]'`. Verify against the optional Oracle Free container."""
from .base import ColumnInfo, ConnParams, Connector, ExecResult, TableInfo, TestResult


class OracleConnector(Connector):
    dialect = "oracle"

    def __init__(self, params: ConnParams):
        super().__init__(params)
        self._conn = None

    def _connect(self):
        import oracledb  # lazy: optional dependency

        p = self.params
        return oracledb.connect(
            user=p.username, password=p.secret.get("password", ""),
            dsn=f"{p.host}:{p.port or 1521}/{p.database}", tcp_connect_timeout=10,
        )

    def test(self) -> TestResult:
        try:
            conn = self._connect()
            cur = conn.cursor()
            cur.execute("select user from dual")
            user = cur.fetchone()[0]
            cur.execute(
                "select count(*) from user_tab_privs where privilege in ('INSERT','UPDATE','DELETE')"
                " union all select count(*) from user_sys_privs where privilege like 'INSERT%' "
                "or privilege like 'UPDATE%' or privilege like 'DELETE%' or privilege like 'CREATE TABLE%'"
            )
            writable = sum(r[0] for r in cur.fetchall())
            conn.close()
        except Exception as e:  # noqa: BLE001
            return TestResult(False, f"Could not connect: {e}")
        if writable:
            return TestResult(True, f"Connected as {user}.", True, ["This login holds write privileges."])
        return TestResult(True, f"Connected as {user}. This login looks read-only.")

    def introspect(self) -> list[TableInfo]:
        conn = self._connect()
        cur = conn.cursor()
        cur.execute(
            "select t.owner, t.table_name, 'table', c.comments, t.num_rows from all_tables t "
            "left join all_tab_comments c on c.owner = t.owner and c.table_name = t.table_name "
            "where t.owner not in ('SYS','SYSTEM','XDB','CTXSYS','MDSYS','ORDSYS','OUTLN','DBSNMP')"
        )
        tables = {(o, n): TableInfo(o, n, k, c or "", r) for o, n, k, c, r in cur.fetchall()}
        cur.execute(
            "select c.owner, c.table_name, c.column_name, c.data_type, c.nullable, m.comments "
            "from all_tab_columns c left join all_col_comments m on m.owner = c.owner "
            "and m.table_name = c.table_name and m.column_name = c.column_name "
            "order by c.owner, c.table_name, c.column_id"
        )
        cols = {}
        for o, n, c, t, nullable, comment in cur.fetchall():
            if (o, n) in tables:
                ci = ColumnInfo(c, t, nullable == "Y", description=comment or "")
                cols[(o, n, c)] = ci
                tables[(o, n)].columns.append(ci)
        cur.execute(
            "select cc.owner, cc.table_name, cc.column_name, c.constraint_type, rc.owner, rc.table_name, rcc.column_name "
            "from all_constraints c join all_cons_columns cc on cc.owner = c.owner and cc.constraint_name = c.constraint_name "
            "left join all_constraints rc on rc.owner = c.r_owner and rc.constraint_name = c.r_constraint_name "
            "left join all_cons_columns rcc on rcc.owner = rc.owner and rcc.constraint_name = rc.constraint_name "
            "and rcc.position = cc.position where c.constraint_type in ('P','R')"
        )
        for o, n, c, ct, ro, rn, rc in cur.fetchall():
            ci = cols.get((o, n, c))
            if ci:
                if ct == "P":
                    ci.is_pk = True
                else:
                    ci.fk_ref = f"{ro}.{rn}.{rc}"
        conn.close()
        return list(tables.values())

    def explain(self, sql: str) -> str:
        conn = self._connect()
        try:
            cur = conn.cursor()
            cur.execute("EXPLAIN PLAN FOR " + sql)
            cur.execute("select plan_table_output from table(dbms_xplan.display())")
            return "\n".join(r[0] for r in cur.fetchall())
        finally:
            conn.close()

    def execute(self, sql: str, max_rows: int, timeout_s: int) -> ExecResult:
        self._conn = self._connect()
        self._conn.call_timeout = timeout_s * 1000
        try:
            cur = self._conn.cursor()
            cur.execute("SET TRANSACTION READ ONLY")
            cur.execute(sql)
            columns = [d[0] for d in cur.description or []]
            rows = cur.fetchmany(max_rows + 1)
            return ExecResult(columns, [list(r) for r in rows[:max_rows]], len(rows) > max_rows)
        finally:
            self._conn.close()
            self._conn = None

    def cancel(self) -> None:
        if self._conn is not None:
            self._conn.cancel() if hasattr(self._conn, "cancel") else None
