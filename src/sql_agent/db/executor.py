"""Read-only query execution with timeouts and row caps.

Layered protection (any one would stop a write; together they are defence in depth):
1. ``SQLGuard`` statically rejects anything that is not a single SELECT.
2. The connection uses a DB role with SELECT-only grants (see db/init/03_readonly_role.sql).
3. Each query runs in a ``READ ONLY`` transaction with a ``statement_timeout``, then rolls back.
"""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass
from typing import Any

import pandas as pd
from sqlalchemy import Engine
from sqlalchemy.exc import DBAPIError, SQLAlchemyError

logger = logging.getLogger(__name__)


class QueryExecutionError(RuntimeError):
    """Database rejected the query. ``str(err)`` is safe to show the LLM for self-correction."""


@dataclass(frozen=True, slots=True)
class QueryResult:
    frame: pd.DataFrame
    truncated: bool
    elapsed_ms: float


class QueryExecutor:
    def __init__(self, engine: Engine, *, max_rows: int, timeout_ms: int) -> None:
        self._engine = engine
        self._max_rows = max_rows
        self._timeout_ms = timeout_ms

    def execute(self, sql: str) -> QueryResult:
        dialect = self._engine.dialect.name
        start = time.perf_counter()
        try:
            with self._engine.connect() as conn:
                if dialect == "postgresql":
                    conn.exec_driver_sql("SET TRANSACTION READ ONLY")
                    conn.exec_driver_sql(f"SET LOCAL statement_timeout = {int(self._timeout_ms)}")
                elif dialect == "sqlite":
                    conn.exec_driver_sql("PRAGMA query_only = ON")
                try:
                    # exec_driver_sql: no bind-parameter parsing, so literals like '10:30'
                    # or LIKE '%x%' reach the database unchanged.
                    result = conn.exec_driver_sql(sql)
                    columns = list(result.keys())
                    rows: list[Any] = list(result.fetchmany(self._max_rows + 1))
                finally:
                    if dialect == "sqlite":
                        conn.exec_driver_sql("PRAGMA query_only = OFF")
                    conn.rollback()
        except DBAPIError as exc:
            raise QueryExecutionError(self._clean(exc)) from exc
        except SQLAlchemyError as exc:
            raise QueryExecutionError(type(exc).__name__) from exc

        truncated = len(rows) > self._max_rows
        frame = pd.DataFrame([tuple(r) for r in rows[: self._max_rows]], columns=columns)
        elapsed = (time.perf_counter() - start) * 1000
        return QueryResult(frame=frame, truncated=truncated, elapsed_ms=round(elapsed, 1))

    @staticmethod
    def _clean(exc: DBAPIError) -> str:
        """First line of the driver error only — no connection strings or stack traces."""
        message = str(exc.orig).strip().splitlines()[0] if exc.orig else "database error"
        return message[:300]
