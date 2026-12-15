"""The safety checks every statement passes before it can run (agent-written or user-edited):
1 parse in the dialect, 2 one read-only statement, 3 function blocklist, 4 allowed tables and
columns only (sensitive columns blocked), 5 row limit added. The 6th check, the dry run, needs a
database login and lives in pipeline.dry_run."""
import re
from dataclasses import dataclass, field

import sqlglot
from sqlglot import exp
from sqlglot.errors import SqlglotError

# Dialect names QueryWise uses, as sqlglot knows them.
FORBIDDEN_NODES = tuple(
    getattr(exp, n)
    for n in (
        "Insert", "Update", "Delete", "Merge", "Create", "Drop", "Alter", "AlterTable", "Command", "Copy",
        "Into", "Grant", "Revoke", "Set", "Use", "Transaction", "Commit", "Rollback", "Lock", "TruncateTable",
        "LoadData", "Kill", "Pragma", "Analyze",
    )
    if hasattr(exp, n)
)
BLOCKED_PREFIXES = ("DBMS_", "UTL_", "SYSTEM$", "XP_")
BLOCKED_FUNCTIONS = {
    "PG_SLEEP", "PG_READ_FILE", "PG_READ_BINARY_FILE", "PG_LS_DIR", "PG_STAT_FILE", "LO_IMPORT", "LO_EXPORT",
    "DBLINK", "DBLINK_EXEC", "SET_CONFIG", "PG_TERMINATE_BACKEND", "PG_CANCEL_BACKEND", "LOAD_FILE",
    "PG_ADVISORY_LOCK", "LO_UNLINK",
}
_BLOCKED_RE = re.compile(r"\b(?:DBMS_|UTL_|SYSTEM\$)\w*", re.I)


@dataclass
class SchemaColumnInfo:
    name: str
    excluded: bool = False
    sensitive: bool = False


@dataclass
class SchemaTableInfo:
    schema: str
    name: str
    included: bool
    columns: dict[str, SchemaColumnInfo] = field(default_factory=dict)  # keyed lower-case

    @property
    def full(self) -> str:
        return f"{self.schema}.{self.name}"


@dataclass
class Check:
    name: str
    status: str  # ok | fail | skip
    detail: str = ""


@dataclass
class Validation:
    ok: bool
    sql: str  # the checked SQL (with row limit applied) when ok, else the input
    checks: list[Check]
    code: str = ""  # parse | not_read_only | blocked_function | unknown_object | excluded | sensitive | dry_run
    message: str = ""
    tables: list[str] = field(default_factory=list)

    @property
    def retryable(self) -> bool:
        return self.code in {"parse", "unknown_object", "dry_run"}


NAMES = [
    "Parsed in the target dialect",
    "One read-only statement",
    "No side-effect functions",
    "Only allowed tables and columns",
    "Row limit applied",
]


def _fail(sql: str, checks: list[Check], idx: int, code: str, message: str) -> Validation:
    done = checks[:]
    done.append(Check(NAMES[idx], "fail", message))
    done += [Check(n, "skip") for n in NAMES[idx + 1:]]
    return Validation(False, sql, done, code, message)


def validate(sql: str, dialect: str, schema: list[SchemaTableInfo], row_limit: int) -> Validation:
    checks: list[Check] = []

    # 1. Parse
    try:
        stmts = [s for s in sqlglot.parse(sql, read=dialect) if s is not None]
    except SqlglotError as e:
        return _fail(sql, checks, 0, "parse", f"Could not parse the SQL as {dialect}: {str(e).splitlines()[0]}")
    if not stmts:
        return _fail(sql, checks, 0, "parse", "The SQL is empty.")
    checks.append(Check(NAMES[0], "ok"))

    # 2. One read-only statement
    if len(stmts) != 1:
        return _fail(sql, checks, 1, "not_read_only", "Only one statement is allowed.")
    tree = stmts[0]
    if not isinstance(tree, exp.Query):
        return _fail(sql, checks, 1, "not_read_only", "Only read-only SELECT queries are allowed.")
    for node in tree.walk():
        if isinstance(node, FORBIDDEN_NODES):
            return _fail(sql, checks, 1, "not_read_only",
                         f"Only read-only SELECT queries are allowed ({type(node).__name__.upper()} is not).")
    checks.append(Check(NAMES[1], "ok"))

    # 3. Function blocklist
    bad = _BLOCKED_RE.search(sql)
    names = [n.upper() for f in tree.find_all(exp.Func) for n in [f.name or f.sql_name()]]
    names += [f.name.upper() for f in tree.find_all(exp.Anonymous)]
    hit = bad.group(0) if bad else next(
        (n for n in names if n in BLOCKED_FUNCTIONS or n.startswith(BLOCKED_PREFIXES)), None)
    if hit:
        return _fail(sql, checks, 2, "blocked_function", f"The function {hit.upper()} is not allowed.")
    checks.append(Check(NAMES[2], "ok"))

    # 4. Allowed tables and columns
    problem = _check_objects(tree, schema)
    if problem:
        code, message = problem
        return _fail(sql, checks, 3, code, message)
    used = sorted({t.full for t in _referenced(tree, schema)})
    checks.append(Check(NAMES[3], "ok"))

    # 5. Row limit
    limited, note = _apply_limit(tree, row_limit)
    checks.append(Check(NAMES[4], "ok", note))
    return Validation(True, limited.sql(dialect=dialect, pretty=True), checks, tables=used)


def _lookup(schema: list[SchemaTableInfo]) -> dict[str, list[SchemaTableInfo]]:
    by_name: dict[str, list[SchemaTableInfo]] = {}
    for t in schema:
        by_name.setdefault(t.name.lower(), []).append(t)
    return by_name


def _resolve(t: exp.Table, by_name) -> SchemaTableInfo | str | None:
    """Return the schema table, or an error string, or None when the table is a CTE or DUAL."""
    name = t.name.lower()
    cands = by_name.get(name, [])
    if t.db:
        cands = [c for c in cands if c.schema.lower() == t.db.lower()]
    if len(cands) == 1:
        return cands[0]
    if len(cands) > 1:
        return f"Table {t.name} exists in several schemas. Write it as schema.table."
    return None


def _cte_names(tree: exp.Expression) -> set[str]:
    return {c.alias.lower() for c in tree.find_all(exp.CTE)} | {
        s.alias.lower() for s in tree.find_all(exp.Subquery) if s.alias}


def _referenced(tree, schema) -> list[SchemaTableInfo]:
    by_name = _lookup(schema)
    out = []
    ctes = _cte_names(tree)
    for t in tree.find_all(exp.Table):
        if not isinstance(t.this, exp.Identifier):
            continue
        if not t.db and t.name.lower() in ctes:
            continue
        r = _resolve(t, by_name)
        if isinstance(r, SchemaTableInfo):
            out.append(r)
    return out


def _check_objects(tree: exp.Expression, schema: list[SchemaTableInfo]) -> tuple[str, str] | None:
    by_name = _lookup(schema)
    ctes = _cte_names(tree)
    aliases: dict[str, SchemaTableInfo] = {}
    tables: list[SchemaTableInfo] = []

    for t in tree.find_all(exp.Table):
        if not isinstance(t.this, exp.Identifier):
            continue  # table-valued function, covered by the function check
        if not t.db and t.name.lower() in ctes:
            continue
        if not t.db and t.name.lower() == "dual":
            continue
        r = _resolve(t, by_name)
        label = f"{t.db}.{t.name}" if t.db else t.name
        if r is None:
            return "unknown_object", f"Table {label} does not exist in the synced schema."
        if isinstance(r, str):
            return "unknown_object", r
        if not r.included:
            return "excluded", f"Table {r.full} is not available: an admin has excluded it from QueryWise."
        tables.append(r)
        aliases[(t.alias or t.name).lower()] = r

    select_aliases = {a.alias.lower() for a in tree.find_all(exp.Alias) if a.alias}
    derived = ctes | {s.alias.lower() for s in tree.find_all(exp.Subquery) if s.alias}

    def column_of(table: SchemaTableInfo, name: str) -> SchemaColumnInfo | None:
        return table.columns.get(name.lower())

    def sensitive_msg(table: SchemaTableInfo, c: SchemaColumnInfo) -> tuple[str, str]:
        return "sensitive", (f"Column {table.full}.{c.name} is marked sensitive, so queries that select "
                             "or filter on it are blocked.")

    def star_check(targets: list[SchemaTableInfo]):
        for table in targets:
            for c in table.columns.values():
                if c.sensitive:
                    return ("sensitive", f"SELECT * would include {table.full}.{c.name}, which is marked "
                            "sensitive. List the columns you need.")
                if c.excluded:
                    return ("excluded", f"SELECT * would include {table.full}.{c.name}, which is hidden. "
                            "List the columns you need.")
        return None

    for star in tree.find_all(exp.Star):
        parent = star.parent
        if isinstance(parent, exp.Func):  # COUNT(*)
            continue
        if isinstance(parent, exp.Column):
            q = parent.table.lower()
            if q in aliases:
                err = star_check([aliases[q]])
            elif q in derived:
                err = None
            else:
                err = ("unknown_object", f"Unknown table alias {parent.table}.")
        else:
            err = star_check(tables)
        if err:
            return err

    for col in tree.find_all(exp.Column):
        if isinstance(col.this, exp.Star):
            continue
        name = col.name
        if col.table:
            q = col.table.lower()
            if q in aliases:
                c = column_of(aliases[q], name)
                if c is None or c.excluded:
                    return "unknown_object", f"Column {col.table}.{name} does not exist or is hidden."
                if c.sensitive:
                    return sensitive_msg(aliases[q], c)
            elif q not in derived:
                return "unknown_object", f"Unknown table alias {col.table}."
        else:
            matches = [(t, column_of(t, name)) for t in tables if column_of(t, name)]
            for t, c in matches:
                if c.sensitive:
                    return sensitive_msg(t, c)
            visible = [m for m in matches if not m[1].excluded]
            if not visible and name.lower() not in select_aliases:
                return "unknown_object", f"Column {name} does not exist in the allowed tables."
    return None


def _apply_limit(tree: exp.Query, max_rows: int) -> tuple[exp.Query, str]:
    limit = tree.args.get("limit")
    fetch = tree.args.get("fetch")
    current = None
    node = limit or fetch
    if node is not None:
        lit = node.find(exp.Literal)
        if lit is not None and lit.is_int:
            current = int(lit.this)
    if node is None:
        return tree.limit(max_rows, copy=False), f"Added a limit of {max_rows} rows."
    if current is not None and current > max_rows:
        tree.args.pop("limit", None)
        tree.args.pop("fetch", None)
        return tree.limit(max_rows, copy=False), f"Lowered the limit from {current} to {max_rows} rows."
    return tree, "Query already has a limit."
