"""Fixtures: a small SQLite copy of the analytics schema + scripted SQL generators."""

from __future__ import annotations

from collections.abc import Callable, Iterator, Sequence
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, create_engine

from sql_agent.api.main import create_app
from sql_agent.config import Settings
from sql_agent.container import Container
from sql_agent.db import QueryExecutor, SchemaCatalog
from sql_agent.graph import SQLAgentNodes, build_graph
from sql_agent.graph.services import GeneratedSQL, fallback_insight
from sql_agent.retrieval import FewShotExample, FewShotSelector, SchemaRetriever
from sql_agent.service import AnalyticsService
from sql_agent.validation import SQLGuard

TABLES = ("customers", "accounts", "merchants", "transactions")

DDL = """
CREATE TABLE customers (customer_id INTEGER PRIMARY KEY, full_name TEXT NOT NULL,
    city TEXT NOT NULL, segment TEXT NOT NULL, signup_date DATE NOT NULL);
CREATE TABLE accounts (account_id INTEGER PRIMARY KEY,
    customer_id INTEGER NOT NULL REFERENCES customers(customer_id),
    account_type TEXT NOT NULL, status TEXT NOT NULL, opened_at DATE NOT NULL);
CREATE TABLE merchants (merchant_id INTEGER PRIMARY KEY, name TEXT NOT NULL,
    category TEXT NOT NULL);
CREATE TABLE transactions (transaction_id INTEGER PRIMARY KEY,
    account_id INTEGER NOT NULL REFERENCES accounts(account_id),
    merchant_id INTEGER REFERENCES merchants(merchant_id),
    amount_pkr NUMERIC NOT NULL, channel TEXT NOT NULL, status TEXT NOT NULL,
    created_at TIMESTAMP NOT NULL);
CREATE TABLE audit_log (id INTEGER PRIMARY KEY, secret TEXT);
INSERT INTO customers VALUES
    (1, 'A', 'Karachi', 'retail', '2023-01-01'),
    (2, 'B', 'Lahore', 'premium', '2023-02-01'),
    (3, 'C', 'Islamabad', 'business', '2023-03-01');
INSERT INTO accounts VALUES
    (10, 1, 'level1', 'active', '2023-01-02'),
    (11, 2, 'level2', 'active', '2023-02-02'),
    (12, 3, 'business', 'dormant', '2023-03-02');
INSERT INTO merchants VALUES (100, 'Fuel One', 'fuel'), (101, 'Grocer', 'grocery');
INSERT INTO transactions VALUES
    (1, 10, 100, 5000, 'card', 'completed', '2025-01-15 10:00:00'),
    (2, 10, 101, 2500, 'card', 'completed', '2025-02-10 12:00:00'),
    (3, 11, NULL, 40000, 'raast', 'completed', '2025-02-20 09:30:00'),
    (4, 11, 101, 1200, 'card', 'failed', '2025-03-05 18:00:00'),
    (5, 12, NULL, 9000, 'ibft', 'completed', '2025-03-07 08:00:00');
INSERT INTO audit_log VALUES (1, 'top secret');
"""


@pytest.fixture
def engine(tmp_path: Path) -> Engine:
    eng = create_engine(f"sqlite:///{tmp_path / 'test.db'}")
    raw = eng.raw_connection()
    try:
        raw.executescript(DDL)  # type: ignore[attr-defined]
        raw.commit()
    finally:
        raw.close()
    return eng


@pytest.fixture
def catalog(engine: Engine) -> SchemaCatalog:
    return SchemaCatalog.from_engine(engine, TABLES)


class ScriptedGenerator:
    """Replays a list of SQL strings, recording the error feedback it receives."""

    def __init__(self, responses: list[str | GeneratedSQL]) -> None:
        self._responses = list(responses)
        self.calls: list[dict[str, Any]] = []

    def generate(
        self,
        question: str,
        schema: str,
        examples: Sequence[FewShotExample],
        previous_sql: str | None = None,
        error: str | None = None,
    ) -> GeneratedSQL:
        self.calls.append({"schema": schema, "previous_sql": previous_sql, "error": error})
        nxt = self._responses.pop(0) if self._responses else "SELECT 1"
        return nxt if isinstance(nxt, GeneratedSQL) else GeneratedSQL(answerable=True, sql=nxt)


class TemplateInsights:
    def write(
        self, question: str, sql: str, summary: dict[str, Any], rows: list[dict[str, Any]]
    ) -> str:
        return fallback_insight(summary)


@pytest.fixture
def make_service(
    engine: Engine, catalog: SchemaCatalog
) -> Callable[[ScriptedGenerator], AnalyticsService]:
    def factory(generator: ScriptedGenerator, max_attempts: int = 3) -> AnalyticsService:
        nodes = SQLAgentNodes(
            catalog=catalog,
            schema_retriever=SchemaRetriever(catalog, top_k=2),
            few_shot=FewShotSelector([]),
            generator=generator,
            guard=SQLGuard(TABLES, dialect="sqlite", max_rows=100),
            executor=QueryExecutor(engine, max_rows=100, timeout_ms=2000),
            insight_writer=TemplateInsights(),
            max_attempts=max_attempts,
        )
        return AnalyticsService(build_graph(nodes), catalog)

    return factory


@pytest.fixture
def api_client(
    make_service: Callable[[ScriptedGenerator], AnalyticsService],
) -> Iterator[TestClient]:
    generator = ScriptedGenerator(
        ["SELECT channel, SUM(amount_pkr) AS total FROM transactions GROUP BY channel"]
    )
    service = make_service(generator)
    settings = Settings(env="test", api_key="test-key")  # type: ignore[arg-type]
    app = create_app(settings, container_factory=lambda s: Container(s, service))
    with TestClient(app) as client:
        yield client
