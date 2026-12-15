from .base import ConnParams, Connector
from .oracle import OracleConnector
from .postgres import PostgresConnector
from .snowflake import SnowflakeConnector

CONNECTORS: dict[str, type[Connector]] = {
    "postgres": PostgresConnector,
    "snowflake": SnowflakeConnector,
    "oracle": OracleConnector,
}


def make_connector(params: ConnParams) -> Connector:
    try:
        return CONNECTORS[params.type](params)
    except KeyError:
        raise ValueError(f"Unsupported database type: {params.type}") from None
