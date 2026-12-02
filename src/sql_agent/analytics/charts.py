"""Heuristic chart selection + Matplotlib rendering to base64 PNG.

Uses the object-oriented ``Figure`` API (not ``pyplot``) so rendering is thread-safe inside
a multi-threaded web server and never leaks global figure state.
"""

from __future__ import annotations

import base64
import io
from dataclasses import dataclass
from typing import Literal

import pandas as pd
from matplotlib.figure import Figure
from matplotlib.ticker import FuncFormatter

from sql_agent.analytics.summarizer import coerce_types

MAX_BAR_CATEGORIES = 20


@dataclass(frozen=True, slots=True)
class ChartSpec:
    kind: Literal["line", "bar"]
    x: str
    y: str
    title: str


def suggest_chart(frame: pd.DataFrame, title: str = "") -> ChartSpec | None:
    """Return a chart spec when the shape is chartable: one dimension + one measure."""
    if len(frame) < 2 or frame.shape[1] < 2:
        return None
    frame = coerce_types(frame)
    numeric = [c for c in frame.columns if pd.api.types.is_numeric_dtype(frame[c])]
    datetimes = [c for c in frame.columns if pd.api.types.is_datetime64_any_dtype(frame[c])]
    categorical = [c for c in frame.columns if c not in numeric and c not in datetimes]

    measures = [c for c in numeric if not str(c).lower().endswith("_id")]
    if not measures:
        return None
    y = str(measures[0])
    if datetimes:
        return ChartSpec("line", str(datetimes[0]), y, title)
    if categorical:
        return ChartSpec("bar", str(categorical[0]), y, title)
    return None


def render_chart(frame: pd.DataFrame, spec: ChartSpec) -> str:
    """Render to a base64-encoded PNG string."""
    data = coerce_types(frame)[[spec.x, spec.y]].dropna()
    fig = Figure(figsize=(8, 4.5), dpi=110, layout="constrained")
    ax = fig.add_subplot()

    if spec.kind == "line":
        data = data.sort_values(spec.x)
        ax.plot(data[spec.x], data[spec.y], marker="o", linewidth=2, color="#2563eb")
        fig.autofmt_xdate()
    else:
        data = data.sort_values(spec.y, ascending=False).head(MAX_BAR_CATEGORIES)
        ax.barh(data[spec.x].astype(str)[::-1], data[spec.y][::-1], color="#2563eb")

    ax.set_title(spec.title or f"{spec.y} by {spec.x}", fontsize=12, loc="left")
    value_axis = ax.yaxis if spec.kind == "line" else ax.xaxis
    value_axis.set_major_formatter(FuncFormatter(lambda v, _: f"{v:,.0f}"))
    ax.grid(axis="y" if spec.kind == "line" else "x", alpha=0.3)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)

    buf = io.BytesIO()
    fig.savefig(buf, format="png")
    return base64.b64encode(buf.getvalue()).decode("ascii")
