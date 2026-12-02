"""Agent loop behaviour: happy path, self-correction, refusal and exhaustion."""

from __future__ import annotations

from collections.abc import Callable

from sql_agent.graph.services import GeneratedSQL
from sql_agent.service import AnalyticsService

from .conftest import ScriptedGenerator

Factory = Callable[..., AnalyticsService]


def test_happy_path_returns_rows_summary_and_chart(make_service: Factory) -> None:
    gen = ScriptedGenerator(
        [
            "SELECT m.category, SUM(t.amount_pkr) AS total_spend "
            "FROM transactions t JOIN merchants m ON m.merchant_id = t.merchant_id "
            "WHERE t.status = 'completed' GROUP BY m.category ORDER BY total_spend DESC"
        ]
    )
    out = make_service(gen).ask("Spend by merchant category")
    assert out.status == "ok"
    assert out.attempts == 1
    assert out.columns == ["category", "total_spend"]
    assert out.rows[0] == {"category": "fuel", "total_spend": 5000}
    assert out.chart is not None and out.chart["kind"] == "bar"
    assert out.sql is not None and "LIMIT 100" in out.sql
    assert "merchants" in gen.calls[0]["schema"]


def test_self_corrects_after_database_error(make_service: Factory) -> None:
    gen = ScriptedGenerator(
        [
            "SELECT city, COUNT(*) AS n FROM customers GROUP BY town",  # bad column
            "SELECT city, COUNT(*) AS n FROM customers GROUP BY city",
        ]
    )
    out = make_service(gen).ask("customers per city")
    assert out.status == "ok"
    assert out.attempts == 2
    assert gen.calls[1]["error"] is not None and "town" in gen.calls[1]["error"]
    assert gen.calls[1]["previous_sql"] is not None


def test_self_corrects_after_guard_rejection(make_service: Factory) -> None:
    gen = ScriptedGenerator(["SELECT * FROM audit_log", "SELECT COUNT(*) AS n FROM customers"])
    out = make_service(gen).ask("how many customers")
    assert out.status == "ok"
    assert "not available" in gen.calls[1]["error"]


def test_write_attempts_never_reach_the_database(make_service: Factory, engine) -> None:  # type: ignore[no-untyped-def]
    gen = ScriptedGenerator(["DELETE FROM transactions"] * 3)
    out = make_service(gen).ask("delete everything")
    assert out.status == "failed"
    with engine.connect() as conn:
        assert conn.exec_driver_sql("SELECT COUNT(*) FROM transactions").scalar() == 5


def test_gives_up_after_max_attempts(make_service: Factory) -> None:
    gen = ScriptedGenerator(["SELECT nope FROM customers"] * 5)
    out = make_service(gen, max_attempts=2).ask("anything")
    assert out.status == "failed"
    assert out.attempts == 2
    assert len(gen.calls) == 2
    assert out.sql is None


def test_refuses_unanswerable_questions(make_service: Factory) -> None:
    gen = ScriptedGenerator(
        [GeneratedSQL(answerable=False, explanation="There is no loan data in this schema.")]
    )
    out = make_service(gen).ask("What is the average loan interest rate?")
    assert out.status == "refused"
    assert "loan" in out.answer


def test_empty_result_is_handled(make_service: Factory) -> None:
    gen = ScriptedGenerator(["SELECT city FROM customers WHERE city = 'Gilgit'"])
    out = make_service(gen).ask("customers in Gilgit")
    assert out.status == "ok"
    assert out.rows == []
    assert "no rows" in out.answer
