"""Graph state. Values are JSON-friendly so the graph can be checkpointed or traced."""

from __future__ import annotations

from typing import Any, Literal, TypedDict

Status = Literal["ok", "refused", "failed"]


class Attempt(TypedDict):
    sql: str
    error: str | None
    stage: Literal["generate", "validate", "execute", "ok"]


class SQLAgentState(TypedDict, total=False):
    question: str

    # Context
    tables: list[str]
    schema_context: str
    examples: list[dict[str, str]]

    # Generate → validate → execute loop
    candidate_sql: str
    validated_sql: str
    error: str | None
    attempts: list[Attempt]

    # Results
    columns: list[str]
    rows: list[dict[str, Any]]
    truncated: bool
    elapsed_ms: float
    summary: dict[str, Any]
    chart: dict[str, Any] | None
    answer: str
    status: Status
