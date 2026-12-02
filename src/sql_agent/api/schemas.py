"""Request/response contracts."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field


class QueryRequest(BaseModel):
    question: str = Field(min_length=3, max_length=1000, examples=["Top 5 merchants by spend"])


class Chart(BaseModel):
    kind: Literal["line", "bar"]
    x: str
    y: str
    png_base64: str


class QueryResponse(BaseModel):
    status: Literal["ok", "refused", "failed"]
    answer: str
    sql: str | None = None
    attempts: int
    columns: list[str] = Field(default_factory=list)
    rows: list[dict[str, Any]] = Field(default_factory=list)
    truncated: bool = False
    elapsed_ms: float | None = None
    summary: dict[str, Any] | None = None
    chart: Chart | None = None


class ColumnDoc(BaseModel):
    name: str
    type: str
    description: str | None = None


class TableDoc(BaseModel):
    table: str
    description: str | None = None
    columns: list[ColumnDoc]


class HealthResponse(BaseModel):
    status: Literal["ok"] = "ok"
    version: str
