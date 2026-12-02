"""LLM-backed services behind Protocols so nodes stay deterministic and testable."""

from __future__ import annotations

import json
import logging
from collections.abc import Sequence
from typing import Any, Protocol

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import HumanMessage, SystemMessage
from pydantic import BaseModel, Field

from sql_agent.graph.prompts import EXAMPLES_HEADER, INSIGHT_SYSTEM, REPAIR_SUFFIX, SQL_SYSTEM
from sql_agent.retrieval.few_shot import FewShotExample

logger = logging.getLogger(__name__)


class GeneratedSQL(BaseModel):
    answerable: bool = Field(description="False if the schema cannot answer the question")
    sql: str = Field(default="", description="A single read-only SELECT statement")
    explanation: str = Field(default="", description="One sentence on the approach or refusal")


class SQLGenerator(Protocol):
    def generate(
        self,
        question: str,
        schema: str,
        examples: Sequence[FewShotExample],
        previous_sql: str | None = None,
        error: str | None = None,
    ) -> GeneratedSQL: ...


class InsightWriter(Protocol):
    def write(
        self, question: str, sql: str, summary: dict[str, Any], rows: list[dict[str, Any]]
    ) -> str: ...


def format_examples(examples: Sequence[FewShotExample]) -> str:
    if not examples:
        return ""
    body = "\n\n".join(f"Q: {e.question}\nSQL:\n{e.sql}" for e in examples)
    return EXAMPLES_HEADER + body


class LLMSQLGenerator:
    def __init__(self, llm: BaseChatModel, dialect: str = "PostgreSQL") -> None:
        self._chain = llm.with_structured_output(GeneratedSQL)
        self._dialect = dialect

    def generate(
        self,
        question: str,
        schema: str,
        examples: Sequence[FewShotExample],
        previous_sql: str | None = None,
        error: str | None = None,
    ) -> GeneratedSQL:
        system = SQL_SYSTEM.format(
            dialect=self._dialect, schema=schema, examples=format_examples(examples)
        )
        if previous_sql is not None and error:
            system += REPAIR_SUFFIX.format(previous_sql=previous_sql, error=error)
        result = self._chain.invoke([SystemMessage(system), HumanMessage(question)])
        if not isinstance(result, GeneratedSQL):
            result = GeneratedSQL.model_validate(result)
        return result


def fallback_insight(summary: dict[str, Any]) -> str:
    rows = summary.get("row_count", 0)
    if rows == 0:
        return "The query ran successfully but returned no rows."
    stats = summary.get("numeric_stats", {})
    if stats:
        col, s = next(iter(stats.items()))
        return (
            f"Returned {rows} rows. {col} ranges from {s['min']:,.2f} to {s['max']:,.2f} "
            f"(total {s['sum']:,.2f})."
        )
    return f"Returned {rows} rows."


class LLMInsightWriter:
    def __init__(self, llm: BaseChatModel, preview_rows: int = 20) -> None:
        self._llm = llm
        self._preview_rows = preview_rows

    def write(
        self, question: str, sql: str, summary: dict[str, Any], rows: list[dict[str, Any]]
    ) -> str:
        system = INSIGHT_SYSTEM.format(
            sql=sql,
            summary=json.dumps(summary, default=str),
            rows=json.dumps(rows[: self._preview_rows], default=str),
        )
        try:
            return str(self._llm.invoke([SystemMessage(system), HumanMessage(question)]).content)
        except Exception:  # narration is best-effort; the data itself is already correct
            logger.warning("Insight generation failed; using fallback", exc_info=True)
            return fallback_insight(summary)
