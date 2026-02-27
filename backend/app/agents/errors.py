"""Error handler node for the DataPilot LangGraph.

TECH_CONVENTIONS.md §4:
    "Always include a fallback/error-handling node for API timeouts."

This node is reached only when ALL connected providers fail during
data ingestion.  It decides whether to produce a failure payload or
(in future) attempt recovery.
"""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Any

from app.agents.state import DataPilotState, ProviderStatus

logger = logging.getLogger(__name__)


def error_handler_node(state: DataPilotState) -> dict[str, Any]:
    """Global fallback node reached when data ingestion has critical failures.

    Behaviour:
      1. Log all accumulated errors.
      2. Check if at least 1 provider succeeded (shouldn't normally reach
         this node in that case, but handle defensively).
      3. If total failure → create a failed ``report_payload`` and halt.
    """
    errors = state.get("errors", [])
    provider_results = state.get("provider_results", {})

    for err in errors:
        logger.error(
            "[ErrorHandler] node=%s provider=%s msg=%s",
            err.get("node", "?"),
            err.get("provider", "?"),
            err.get("message", "?"),
        )

    # Defensive: check if any provider actually succeeded
    succeeded = sum(
        1 for r in provider_results.values()
        if r["status"] == ProviderStatus.CONNECTED
    )

    if succeeded > 0:
        # Shouldn't normally land here, but allow recovery
        logger.info(
            "ErrorHandler: %d provider(s) succeeded — proceeding to metric calculation.",
            succeeded,
        )
        return {}  # No state mutation; let the conditional edge route to metric_calculation

    # Total failure — produce a failed report payload
    logger.error("ErrorHandler: ALL providers failed. Terminating graph.")
    return {
        "report_payload": {
            "status": "failed",
            "workspace_id": state.get("workspace_id", ""),
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "errors": [
                {
                    "provider": err.get("provider", "unknown"),
                    "message": err.get("message", "Unknown error"),
                }
                for err in errors
            ],
            "slides": [],
            "metadata": {
                "providers_used": [],
                "providers_skipped": list(provider_results.keys()),
                "total_slides": 0,
            },
        },
    }
