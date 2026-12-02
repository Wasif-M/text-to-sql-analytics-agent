"""Result analysis: tabular summaries and automatic chart rendering."""

from sql_agent.analytics.charts import ChartSpec, render_chart, suggest_chart
from sql_agent.analytics.summarizer import summarize_frame, to_records

__all__ = ["ChartSpec", "render_chart", "suggest_chart", "summarize_frame", "to_records"]
