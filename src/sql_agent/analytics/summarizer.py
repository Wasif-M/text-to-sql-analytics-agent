"""Deterministic Pandas summaries of a query result (also fed to the LLM narrator)."""

from __future__ import annotations

import json
from typing import Any

import pandas as pd


def to_records(frame: pd.DataFrame, limit: int | None = None) -> list[dict[str, Any]]:
    """JSON-safe records (handles Decimal, Timestamp, NaN) via pandas' own serializer."""
    subset = frame if limit is None else frame.head(limit)
    return json.loads(subset.to_json(orient="records", date_format="iso", default_handler=str))


def coerce_types(frame: pd.DataFrame) -> pd.DataFrame:
    """DB drivers often return Decimal/str; convert to proper numeric/datetime dtypes."""
    out = frame.copy()
    for col in out.columns:
        series = out[col]
        if pd.api.types.is_object_dtype(series) or pd.api.types.is_string_dtype(series):
            numeric = pd.to_numeric(series, errors="coerce")
            if numeric.notna().sum() == series.notna().sum() and series.notna().any():
                out[col] = numeric
                continue
            if any(k in str(col).lower() for k in ("date", "month", "day", "week", "time")):
                parsed = pd.to_datetime(series, errors="coerce")
                if parsed.notna().sum() == series.notna().sum() and series.notna().any():
                    out[col] = parsed
    return out


def summarize_frame(frame: pd.DataFrame) -> dict[str, Any]:
    frame = coerce_types(frame)
    numeric = frame.select_dtypes("number")
    stats = {
        col: {
            "min": float(numeric[col].min()),
            "max": float(numeric[col].max()),
            "mean": round(float(numeric[col].mean()), 2),
            "sum": round(float(numeric[col].sum()), 2),
        }
        for col in numeric.columns
        if numeric[col].notna().any()
    }
    return {
        "row_count": len(frame),
        "columns": [{"name": str(c), "dtype": str(frame[c].dtype)} for c in frame.columns],
        "numeric_stats": stats,
    }
