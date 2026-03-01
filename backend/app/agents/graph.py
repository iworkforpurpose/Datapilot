"""DataPilot LangGraph — graph definition, conditional routing, and runner.

This module wires all nodes together into a compiled ``StateGraph`` and
exposes ``run_report()`` as the single entry-point for the FastAPI/Celery
layer.

Graph topology:

    START
      │
      ▼
    DataIngestion ──┐
      │             │
      ▼             ▼
    (≥1 ok?)    ErrorHandler
      │  Yes        │
      ▼          (viable?)
    MetricCalc   │  │
      │          │  No → END (failed)
      ▼          │
    InsightGen ◄─┘
      │
      ▼
    ReportCompile
      │
      ▼
     END
"""

from __future__ import annotations

import logging
from datetime import date
from typing import Any

from langgraph.graph import END, StateGraph

from app.agents.errors import error_handler_node
from app.agents.nodes.calculation import metric_calculation_node
from app.agents.nodes.compilation import report_compilation_node
from app.agents.nodes.ingestion import data_ingestion_node
from app.agents.nodes.insights import insight_generation_node
from app.agents.state import DataPilotState, ProviderStatus

logger = logging.getLogger(__name__)


# ─────────────────────────── Conditional Routers ─────────────────────────────


def route_after_ingestion(state: DataPilotState) -> str:
    """Route after DataIngestionNode.

    - ≥1 provider succeeded → ``metric_calculation``
    - ALL providers failed  → ``error_handler``
    """
    results = state.get("provider_results", {})
    succeeded = sum(
        1 for r in results.values()
        if r["status"] == ProviderStatus.CONNECTED
    )
    if succeeded > 0:
        return "metric_calculation"
    return "error_handler"


def route_after_error(state: DataPilotState) -> str:
    """Route after ErrorHandler.

    - If error_handler set ``report_payload.status == "failed"`` → END
    - Otherwise (partial data recovered) → ``metric_calculation``
    """
    report_payload = state.get("report_payload", {})
    if report_payload.get("status") == "failed":
        return END
    return "metric_calculation"


# ─────────────────────────── Graph Builder ───────────────────────────────────


def build_datapilot_graph() -> Any:
    """Construct and compile the DataPilot LangGraph.

    Called once at app startup; the compiled graph is reused for every
    report run.
    """
    graph = StateGraph(DataPilotState)

    # Register nodes
    graph.add_node("data_ingestion", data_ingestion_node)
    graph.add_node("metric_calculation", metric_calculation_node)
    graph.add_node("insight_generation", insight_generation_node)
    graph.add_node("report_compilation", report_compilation_node)
    graph.add_node("error_handler", error_handler_node)

    # Entry point
    graph.set_entry_point("data_ingestion")

    # DataIngestion → conditional
    graph.add_conditional_edges(
        "data_ingestion",
        route_after_ingestion,
        {
            "metric_calculation": "metric_calculation",
            "error_handler": "error_handler",
        },
    )

    # ErrorHandler → conditional
    graph.add_conditional_edges(
        "error_handler",
        route_after_error,
        {
            "metric_calculation": "metric_calculation",
            END: END,
        },
    )

    # Linear edges
    graph.add_edge("metric_calculation", "insight_generation")
    graph.add_edge("insight_generation", "report_compilation")
    graph.add_edge("report_compilation", END)

    return graph.compile()


# ─────────────────────────── Compiled Graph (singleton) ──────────────────────

compiled_graph = build_datapilot_graph()


# ─────────────────────────── Runner ──────────────────────────────────────────


async def run_report(
    workspace_id: str,
    start_date: date,
    end_date: date,
    connected_providers: list[str],
) -> dict[str, Any]:
    """Execute the full DataPilot pipeline and return the final graph state.

    This is the single entry-point called by FastAPI endpoints or Celery
    tasks.  Returns the full final state dict which includes:
      - ``report_payload`` — the JSON report data
      - ``report_file_path`` — path to the generated .pptx file on disk
    """
    initial_state: DataPilotState = {
        "workspace_id": workspace_id,
        "start_date": start_date,
        "end_date": end_date,
        "connected_providers": connected_providers,
    }

    logger.info(
        "Starting report generation for workspace=%s providers=%s period=%s→%s",
        workspace_id,
        connected_providers,
        start_date,
        end_date,
    )

    final_state = await compiled_graph.ainvoke(initial_state)

    report = final_state.get("report_payload", {})
    status = report.get("status", "completed")
    slide_count = len(report.get("slides", []))

    logger.info(
        "Report generation %s for workspace=%s — %d slides produced.",
        status,
        workspace_id,
        slide_count,
    )

    return final_state

