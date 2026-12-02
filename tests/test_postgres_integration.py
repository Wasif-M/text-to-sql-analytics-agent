"""Integration tests against the real seeded PostgreSQL database.

Run with:
    docker compose up -d db
    export TEST_DATABASE_URL=postgresql+psycopg://analyst_ro:analyst_ro_pw@localhost:5432/analytics
    pytest tests/test_postgres_integration.py
Skipped automatically when TEST_DATABASE_URL is not set.
"""

from __future__ import annotations

import os

import pytest

from sql_agent.db import QueryExecutionError, QueryExecutor, SchemaCatalog, build_engine
from sql_agent.validation import SQLGuard

URL = os.getenv("TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not URL, reason="TEST_DATABASE_URL not set")

TABLES = ("customers", "accounts", "merchants", "transactions")


@pytest.fixture(scope="module")
def executor() -> QueryExecutor:
    assert URL is not None
    return QueryExecutor(build_engine(URL), max_rows=50, timeout_ms=1000)


def test_catalog_reads_comments() -> None:
    assert URL is not None
    catalog = SchemaCatalog.from_engine(build_engine(URL), TABLES)
    txn = catalog.get("transactions")
    assert txn is not None and txn.comment is not None
    assert "PKR" in txn.to_ddl()


def test_guarded_query_runs(executor: QueryExecutor) -> None:
    sql = SQLGuard(TABLES, max_rows=50).validate(
        "SELECT date_trunc('month', created_at AT TIME ZONE 'UTC')::date AS month, "
        "SUM(amount_pkr) AS total "
        "FROM transactions WHERE status = 'completed' GROUP BY 1 ORDER BY 1"
    )
    assert sql.ok and sql.sql
    result = executor.execute(sql.sql)
    assert len(result.frame) == 12


def test_database_refuses_writes_even_without_guard(executor: QueryExecutor) -> None:
    with pytest.raises(QueryExecutionError, match="read-only"):
        executor.execute("DELETE FROM transactions WHERE transaction_id = 1")


def test_statement_timeout(executor: QueryExecutor) -> None:
    with pytest.raises(QueryExecutionError, match="timeout"):
        executor.execute("SELECT pg_sleep(3)")
