"""Graph wiring (Mermaid diagram in README.md).

retrieve_schema → generate_sql ─refused→ END
                       │
                  validate_sql ─error & retries left→ generate_sql (with error feedback)
                       │       └error & exhausted──→ fail → END
                  execute_sql  ─error & retries left→ generate_sql
                       │       └error & exhausted──→ fail → END
                    analyze → END
"""

from __future__ import annotations

from typing import Any

from langgraph.graph import END, START, StateGraph

from sql_agent.graph.nodes import SQLAgentNodes
from sql_agent.graph.state import SQLAgentState


def build_graph(nodes: SQLAgentNodes) -> Any:
    g = StateGraph(SQLAgentState)
    g.add_node("retrieve_schema", nodes.retrieve_schema)
    g.add_node("generate_sql", nodes.generate_sql)
    g.add_node("validate_sql", nodes.validate_sql)
    g.add_node("execute_sql", nodes.execute_sql)
    g.add_node("analyze", nodes.analyze)
    g.add_node("fail", nodes.fail)

    g.add_edge(START, "retrieve_schema")
    g.add_edge("retrieve_schema", "generate_sql")
    g.add_conditional_edges(
        "generate_sql", nodes.route_after_generate, {"validate": "validate_sql", "end": END}
    )
    g.add_conditional_edges(
        "validate_sql",
        nodes.route_after_check,
        {"next": "execute_sql", "retry": "generate_sql", "fail": "fail"},
    )
    g.add_conditional_edges(
        "execute_sql",
        nodes.route_after_check,
        {"next": "analyze", "retry": "generate_sql", "fail": "fail"},
    )
    g.add_edge("analyze", END)
    g.add_edge("fail", END)
    return g.compile()
