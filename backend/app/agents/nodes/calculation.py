"""MetricCalculationNode — pure deterministic Pandas math, NO LLM.

DATAPILOT_CONTEXT.md §4.1:
    "The LLM does NOT calculate metrics.  Python calculates the metrics and
     passes the structured data to the LLM solely for writing commentary.
     This prevents hallucination."

This node is SYNCHRONOUS.  No async, no network I/O, no side effects.
"""

from __future__ import annotations

from typing import Any

import pandas as pd

from app.agents.metrics.advertising import compute_advertising_metrics
from app.agents.metrics.commerce import compute_commerce_metrics
from app.agents.metrics.cross_channel import compute_cross_channel_metrics
from app.agents.metrics.web_analytics import compute_web_analytics_metrics
from app.agents.state import DataPilotState


def metric_calculation_node(state: DataPilotState) -> dict[str, Any]:
    """Compute all business metrics from raw DataFrames.

    Routes to the correct ``compute_*`` function for each provider whose
    DataFrame is non-empty.  Cross-channel metrics are computed only when
    at least 2 providers contributed data.

    Returns ``{"computed_metrics": {...}}``
    """
    start_date = state["start_date"]
    end_date = state["end_date"]

    shopify_orders = state.get("shopify_orders", pd.DataFrame())
    shopify_products = state.get("shopify_products", pd.DataFrame())
    meta_campaigns = state.get("meta_campaigns", pd.DataFrame())
    ga4_analytics = state.get("ga4_analytics", pd.DataFrame())

    commerce: dict[str, Any] | None = None
    advertising: dict[str, Any] | None = None
    web_analytics: dict[str, Any] | None = None

    if isinstance(shopify_orders, dict):
        commerce = shopify_orders
    elif isinstance(shopify_orders, pd.DataFrame) and not shopify_orders.empty:
        commerce = compute_commerce_metrics(shopify_orders, shopify_products)

    if not meta_campaigns.empty:
        advertising = compute_advertising_metrics(meta_campaigns)

    if not ga4_analytics.empty:
        web_analytics = compute_web_analytics_metrics(ga4_analytics)

    cross_channel = compute_cross_channel_metrics(commerce, advertising, web_analytics)

    computed_metrics: dict[str, Any] = {
        "period": {
            "start": start_date.isoformat(),
            "end": end_date.isoformat(),
        },
    }

    if commerce is not None:
        computed_metrics["commerce"] = commerce
    if advertising is not None:
        computed_metrics["advertising"] = advertising
    if web_analytics is not None:
        computed_metrics["web_analytics"] = web_analytics
    if cross_channel is not None:
        computed_metrics["cross_channel"] = cross_channel

    return {"computed_metrics": computed_metrics}
