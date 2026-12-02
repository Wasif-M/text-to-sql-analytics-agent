from __future__ import annotations

import pytest

from sql_agent.validation import SQLGuard

ALLOWED = ("customers", "accounts", "merchants", "transactions")


@pytest.fixture
def guard() -> SQLGuard:
    return SQLGuard(ALLOWED, dialect="postgres", max_rows=100)


def test_adds_limit_when_missing(guard: SQLGuard) -> None:
    result = guard.validate("SELECT city FROM customers")
    assert result.ok
    assert result.sql is not None and "LIMIT 100" in result.sql


def test_caps_oversized_limit(guard: SQLGuard) -> None:
    result = guard.validate("SELECT city FROM customers LIMIT 100000")
    assert result.ok and result.sql is not None
    assert "LIMIT 100" in result.sql and "100000" not in result.sql


def test_keeps_small_limit(guard: SQLGuard) -> None:
    result = guard.validate("SELECT city FROM customers LIMIT 5;")
    assert result.ok and result.sql is not None and "LIMIT 5" in result.sql


def test_strips_markdown_fences(guard: SQLGuard) -> None:
    assert guard.validate("```sql\nSELECT 1 FROM customers\n```").ok


def test_allows_ctes_and_joins(guard: SQLGuard) -> None:
    sql = """
    WITH spend AS (
        SELECT a.customer_id, SUM(t.amount_pkr) AS total
        FROM transactions t JOIN accounts a ON a.account_id = t.account_id
        GROUP BY a.customer_id
    )
    SELECT c.city, SUM(s.total) FROM spend s JOIN customers c USING (customer_id) GROUP BY 1
    """
    assert guard.validate(sql).ok


def test_union_is_wrapped_with_limit(guard: SQLGuard) -> None:
    result = guard.validate("SELECT city FROM customers UNION SELECT name FROM merchants")
    assert result.ok and result.sql is not None and "LIMIT 100" in result.sql


@pytest.mark.parametrize(
    ("sql", "fragment"),
    [
        ("DELETE FROM transactions", "Only read-only"),
        ("DROP TABLE customers", "Only read-only"),
        ("UPDATE accounts SET status = 'closed'", "Only read-only"),
        ("SELECT 1; DROP TABLE customers", "Exactly one"),
        (
            "WITH x AS (DELETE FROM transactions RETURNING *) SELECT * FROM x",
            "Forbidden",
        ),
        ("SELECT * INTO backup FROM customers", "Forbidden"),
        ("SELECT * FROM audit_log", "not available"),
        ("SELECT * FROM pg_catalog.pg_user", "not allowed"),
        ("SELECT pg_sleep(10) FROM customers", "pg_sleep"),
        ("SELECT pg_read_file('/etc/passwd')", "pg_read_file"),
        ("SELEC city FROM customers", "syntax"),
        ("   ", "Empty"),
    ],
)
def test_rejects_unsafe_or_invalid(guard: SQLGuard, sql: str, fragment: str) -> None:
    result = guard.validate(sql)
    assert not result.ok
    assert result.error is not None and fragment.lower() in result.error.lower()


def test_comment_tricks_do_not_bypass(guard: SQLGuard) -> None:
    assert not guard.validate("SELECT 1 FROM customers; /* harmless */ DELETE FROM accounts").ok
