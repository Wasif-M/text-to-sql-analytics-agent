"""Composition root."""

from __future__ import annotations

from dataclasses import dataclass

from sql_agent.config import Settings
from sql_agent.db import QueryExecutor, SchemaCatalog, build_engine
from sql_agent.graph import SQLAgentNodes, build_graph
from sql_agent.graph.services import LLMInsightWriter, LLMSQLGenerator
from sql_agent.llm import build_chat_model
from sql_agent.retrieval import FewShotSelector, SchemaRetriever
from sql_agent.service import AnalyticsService
from sql_agent.validation import SQLGuard


@dataclass(frozen=True, slots=True)
class Container:
    settings: Settings
    service: AnalyticsService


def build_container(settings: Settings) -> Container:
    engine = build_engine(settings.database_url)
    catalog = SchemaCatalog.from_engine(engine, settings.allowed_tables)
    llm = build_chat_model(settings)
    nodes = SQLAgentNodes(
        catalog=catalog,
        schema_retriever=SchemaRetriever(catalog, top_k=settings.schema_top_k),
        few_shot=FewShotSelector.from_file(settings.few_shot_path, k=settings.few_shot_k),
        generator=LLMSQLGenerator(llm, dialect=engine.dialect.name),
        guard=SQLGuard(
            settings.allowed_tables, dialect=settings.sql_dialect, max_rows=settings.max_rows
        ),
        executor=QueryExecutor(
            engine, max_rows=settings.max_rows, timeout_ms=settings.statement_timeout_ms
        ),
        insight_writer=LLMInsightWriter(llm),
        max_attempts=settings.max_attempts,
        response_row_limit=settings.response_row_limit,
    )
    service = AnalyticsService(build_graph(nodes), catalog, settings.response_row_limit)
    return Container(settings=settings, service=service)
