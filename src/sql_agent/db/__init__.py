"""Database access: engine, schema catalog and read-only query execution."""

from sql_agent.db.catalog import ColumnInfo, SchemaCatalog, TableInfo
from sql_agent.db.engine import build_engine
from sql_agent.db.executor import QueryExecutionError, QueryExecutor, QueryResult

__all__ = [
    "ColumnInfo",
    "QueryExecutionError",
    "QueryExecutor",
    "QueryResult",
    "SchemaCatalog",
    "TableInfo",
    "build_engine",
]
