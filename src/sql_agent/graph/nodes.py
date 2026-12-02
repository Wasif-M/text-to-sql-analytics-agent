"""Graph nodes and routing for the generate → validate → execute → analyse loop."""

from __future__ import annotations

import logging
from typing import Any, Literal

import pandas as pd

from sql_agent.analytics import render_chart, suggest_chart, summarize_frame, to_records
from sql_agent.db import QueryExecutionError, QueryExecutor, SchemaCatalog
from sql_agent.graph.services import InsightWriter, SQLGenerator
from sql_agent.graph.state import Attempt, SQLAgentState
from sql_agent.observability import log_event
from sql_agent.retrieval import FewShotExample, FewShotSelector, SchemaRetriever
from sql_agent.validation import SQLGuard

logger = logging.getLogger(__name__)


class SQLAgentNodes:
    def __init__(
        self,
        *,
        catalog: SchemaCatalog,
        schema_retriever: SchemaRetriever,
        few_shot: FewShotSelector,
        generator: SQLGenerator,
        guard: SQLGuard,
        executor: QueryExecutor,
        insight_writer: InsightWriter,
        max_attempts: int = 3,
        response_row_limit: int = 100,
    ) -> None:
        self._catalog = catalog
        self._schema_retriever = schema_retriever
        self._few_shot = few_shot
        self._generator = generator
        self._guard = guard
        self._executor = executor
        self._insights = insight_writer
        self._max_attempts = max_attempts
        self._row_limit = response_row_limit

    # ------------------------------------------------------------------ nodes
    def retrieve_schema(self, state: SQLAgentState) -> dict[str, Any]:
        question = state["question"]
        tables = self._schema_retriever.retrieve(question)
        examples = [{"question": e.question, "sql": e.sql} for e in self._few_shot.select(question)]
        log_event(logger, "schema_linked", tables=tables, examples=len(examples))
        return {
            "tables": tables,
            "schema_context": self._catalog.render(tables),
            "examples": examples,
            "attempts": [],
            "error": None,
        }

    def generate_sql(self, state: SQLAgentState) -> dict[str, Any]:
        attempts = list(state.get("attempts", []))
        previous = attempts[-1] if attempts else None
        result = self._generator.generate(
            state["question"],
            state["schema_context"],
            [FewShotExample(**e) for e in state.get("examples", [])],
            previous_sql=previous["sql"] if previous else None,
            error=previous["error"] if previous else None,
        )
        if not result.answerable or not result.sql.strip():
            return {
                "status": "refused",
                "answer": result.explanation or "This question can't be answered from the data.",
            }
        attempts.append(Attempt(sql=result.sql, error=None, stage="generate"))
        return {"candidate_sql": result.sql, "attempts": attempts, "error": None}

    def validate_sql(self, state: SQLAgentState) -> dict[str, Any]:
        verdict = self._guard.validate(state["candidate_sql"])
        if verdict.ok and verdict.sql:
            return {"validated_sql": verdict.sql, "error": None}
        return self._record_error(state, verdict.error or "Invalid SQL", "validate")

    def execute_sql(self, state: SQLAgentState) -> dict[str, Any]:
        sql = state["validated_sql"]
        try:
            result = self._executor.execute(sql)
        except QueryExecutionError as exc:
            return self._record_error(state, str(exc), "execute")

        attempts = list(state["attempts"])
        attempts[-1] = Attempt(sql=sql, error=None, stage="ok")
        log_event(
            logger,
            "query_executed",
            rows=len(result.frame),
            ms=result.elapsed_ms,
            attempts=len(attempts),
        )
        return {
            "columns": [str(c) for c in result.frame.columns],
            "rows": to_records(result.frame),
            "truncated": result.truncated,
            "elapsed_ms": result.elapsed_ms,
            "attempts": attempts,
            "error": None,
        }

    def analyze(self, state: SQLAgentState) -> dict[str, Any]:
        frame = pd.DataFrame(state.get("rows", []), columns=state.get("columns", []))
        summary = summarize_frame(frame)
        chart: dict[str, Any] | None = None
        spec = suggest_chart(frame, title=state["question"][:80])
        if spec is not None:
            chart = {
                "kind": spec.kind,
                "x": spec.x,
                "y": spec.y,
                "png_base64": render_chart(frame, spec),
            }
        preview = state.get("rows", [])[: self._row_limit]
        answer = self._insights.write(state["question"], state["validated_sql"], summary, preview)
        return {"summary": summary, "chart": chart, "answer": answer, "status": "ok"}

    def fail(self, state: SQLAgentState) -> dict[str, Any]:
        return {
            "status": "failed",
            "answer": (
                f"I couldn't produce a valid query after {len(state.get('attempts', []))} "
                f"attempts. Last error: {state.get('error')}. Try rephrasing the question."
            ),
        }

    # ------------------------------------------------------------------ routing
    @staticmethod
    def route_after_generate(state: SQLAgentState) -> Literal["validate", "end"]:
        return "end" if state.get("status") == "refused" else "validate"

    def route_after_check(self, state: SQLAgentState) -> Literal["next", "retry", "fail"]:
        if not state.get("error"):
            return "next"
        return "retry" if len(state.get("attempts", [])) < self._max_attempts else "fail"

    # ------------------------------------------------------------------ helpers
    @staticmethod
    def _record_error(
        state: SQLAgentState, error: str, stage: Literal["validate", "execute"]
    ) -> dict[str, Any]:
        attempts = list(state["attempts"])
        attempts[-1] = Attempt(sql=attempts[-1]["sql"], error=error, stage=stage)
        log_event(logger, "sql_rejected", stage=stage, error=error, attempt=len(attempts))
        return {"error": error, "attempts": attempts}
