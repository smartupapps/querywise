"""One interface for every database type; add a new database by adding a module and registering it."""
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any


@dataclass
class ConnParams:
    type: str
    host: str = ""
    port: int | None = None
    database: str = ""
    warehouse: str = ""
    role: str = ""
    username: str = ""
    secret: dict = field(default_factory=dict)  # e.g. {"password": "..."} or {"private_key": "..."}
    timeout_s: int = 30


@dataclass
class TestResult:
    ok: bool
    message: str
    can_write: bool = False
    warnings: list[str] = field(default_factory=list)


@dataclass
class ColumnInfo:
    name: str
    data_type: str
    nullable: bool = True
    is_pk: bool = False
    fk_ref: str | None = None
    description: str = ""


@dataclass
class TableInfo:
    schema: str
    name: str
    kind: str = "table"
    description: str = ""
    row_estimate: int | None = None
    columns: list[ColumnInfo] = field(default_factory=list)


@dataclass
class ExecResult:
    columns: list[str]
    rows: list[list[Any]]
    truncated: bool


class Connector(ABC):
    dialect: str  # sqlglot dialect name

    def __init__(self, params: ConnParams):
        self.params = params

    @abstractmethod
    def test(self) -> TestResult: ...

    @abstractmethod
    def introspect(self) -> list[TableInfo]: ...

    @abstractmethod
    def explain(self, sql: str) -> str:
        """Dry run. Raises on errors the parser cannot see (types, privileges). Returns plan text."""

    @abstractmethod
    def execute(self, sql: str, max_rows: int, timeout_s: int) -> ExecResult:
        """Run read-only under the caller's own login. Rows past max_rows are not kept."""

    @abstractmethod
    def cancel(self) -> None:
        """Ask the database to stop the statement currently running on this connector."""
