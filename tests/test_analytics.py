from __future__ import annotations

import base64
from decimal import Decimal

import pandas as pd

from sql_agent.analytics import render_chart, suggest_chart, summarize_frame, to_records


def test_summary_handles_decimal_strings() -> None:
    frame = pd.DataFrame({"city": ["Karachi", "Lahore"], "total": [Decimal("10.5"), "20"]})
    summary = summarize_frame(frame)
    assert summary["row_count"] == 2
    assert summary["numeric_stats"]["total"]["sum"] == 30.5


def test_records_are_json_safe() -> None:
    frame = pd.DataFrame({"d": pd.to_datetime(["2025-01-01"]), "v": [Decimal("1.25")]})
    rec = to_records(frame)[0]
    assert rec["d"].startswith("2025-01-01")


def test_time_series_suggests_line() -> None:
    frame = pd.DataFrame({"month": ["2025-01-01", "2025-02-01"], "total": [10, 20]})
    spec = suggest_chart(frame)
    assert spec is not None and spec.kind == "line" and spec.x == "month"


def test_categorical_suggests_bar_and_renders_png() -> None:
    frame = pd.DataFrame({"channel": ["card", "raast", "ibft"], "total": [5, 9, 3]})
    spec = suggest_chart(frame, title="Volume by channel")
    assert spec is not None and spec.kind == "bar"
    png = base64.b64decode(render_chart(frame, spec))
    assert png[:8] == b"\x89PNG\r\n\x1a\n"


def test_unchartable_shapes() -> None:
    assert suggest_chart(pd.DataFrame({"total": [1, 2]})) is None
    assert suggest_chart(pd.DataFrame({"city": ["a"], "n": [1]})) is None
    assert suggest_chart(pd.DataFrame({"customer_id": [1, 2], "name": ["a", "b"]})) is None
