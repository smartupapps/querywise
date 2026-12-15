"""The agent talks only to this interface. Pick the implementation with LLM_PROVIDER."""
from abc import ABC, abstractmethod
from dataclasses import dataclass, field


class LLMError(Exception):
    pass


@dataclass
class GenerateRequest:
    question: str
    dialect: str  # sqlglot dialect name: postgres, snowflake, oracle
    schema_ddl: str  # compact DDL of the selected tables, with descriptions
    previous_sql: str = ""  # set on a repair attempt
    error: str = ""  # the check failure to fix


@dataclass
class GenerateResult:
    sql: str
    explanation: str = ""
    tables_used: list[str] = field(default_factory=list)


class LLMProvider(ABC):
    name: str

    @abstractmethod
    def generate_sql(self, req: GenerateRequest) -> GenerateResult:
        """Return SQL, a plain-language explanation and the tables used. Raise LLMError if it cannot."""
