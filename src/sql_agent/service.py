"""Application service wrapping the compiled graph."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from sql_agent.db import SchemaCatalog


@dataclass(frozen=True, slots=True)
class QueryOutcome:
    status: str
    answer: str
    sql: str | None = None
    attempts: int = 0
    columns: list[str] = field(default_factory=list)
    rows: list[dict[str, Any]] = field(default_factory=list)
    truncated: bool = False
    elapsed_ms: float | None = None
    summary: dict[str, Any] | None = None
    chart: dict[str, Any] | None = None


class AnalyticsService:
    def __init__(self, graph: Any, catalog: SchemaCatalog, response_row_limit: int = 100) -> None:
        self._graph = graph
        self._catalog = catalog
        self._row_limit = response_row_limit

    def ask(self, question: str) -> QueryOutcome:
        state = self._graph.invoke({"question": question})
        rows = state.get("rows", [])
        return QueryOutcome(
            status=state.get("status", "failed"),
            answer=state.get("answer", ""),
            sql=state.get("validated_sql") if state.get("status") == "ok" else None,
            attempts=len(state.get("attempts", [])),
            columns=state.get("columns", []),
            rows=rows[: self._row_limit],
            truncated=bool(state.get("truncated")) or len(rows) > self._row_limit,
            elapsed_ms=state.get("elapsed_ms"),
            summary=state.get("summary"),
            chart=state.get("chart"),
        )

    def describe_schema(self) -> list[dict[str, Any]]:
        return [
            {
                "table": info.name,
                "description": info.comment,
                "columns": [
                    {"name": c.name, "type": c.type, "description": c.comment} for c in info.columns
                ],
            }
            for info in self._catalog.tables.values()
        ]
