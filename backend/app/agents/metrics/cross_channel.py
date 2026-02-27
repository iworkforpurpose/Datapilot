"""Cross-channel derived metrics.

Combines outputs from commerce, advertising, and web-analytics metric
calculators to produce cross-provider KPIs that only make sense when
multiple data sources are available.

Returns ``None`` if fewer than 2 providers contributed data.
"""

from __future__ import annotations

from typing import Any


def compute_cross_channel_metrics(
    commerce: dict[str, Any] | None,
    advertising: dict[str, Any] | None,
    web_analytics: dict[str, Any] | None,
) -> dict[str, Any] | None:
    """Compute cross-channel metrics from provider-level KPI dicts.

    Only runs if at least 2 of the 3 provider metric dicts are non-None.
    """
    available = sum(1 for m in (commerce, advertising, web_analytics) if m is not None)
    if available < 2:
        return None

    result: dict[str, Any] = {}

    # ── Commerce + Advertising crossover ─────────────────────────────────
    if commerce is not None and advertising is not None:
        total_revenue = commerce.get("total_revenue", 0)
        ad_purchase_value = advertising.get("total_purchase_value", 0)
        ad_spend = advertising.get("total_spend", 0)
        cpa = advertising.get("cost_per_acquisition", 0)
        aov = commerce.get("aov", 0)

        result["ad_revenue_vs_total_revenue"] = (
            round(ad_purchase_value / total_revenue * 100, 2)
            if total_revenue > 0
            else 0.0
        )
        result["cac_to_aov_ratio"] = (
            round(cpa / aov, 2)
            if aov > 0
            else 0.0
        )

        meta_roas = advertising.get("blended_roas", 0)
        true_blended_roas = (
            round(total_revenue / ad_spend, 2)
            if ad_spend > 0
            else 0.0
        )
        result["meta_roas_vs_blended_roas"] = {
            "meta_roas": meta_roas,
            "true_blended_roas": true_blended_roas,
        }

    # ── Commerce + Web Analytics crossover ───────────────────────────────
    if commerce is not None and web_analytics is not None:
        sessions = web_analytics.get("total_sessions", 0)
        orders = commerce.get("total_orders", 0)
        result["session_to_order_rate"] = (
            round(orders / sessions * 100, 2)
            if sessions > 0
            else 0.0
        )

    # ── Advertising + Web Analytics crossover ────────────────────────────
    if advertising is not None and web_analytics is not None:
        web_revenue = web_analytics.get("total_revenue", 0)
        ad_spend = advertising.get("total_spend", 0)
        result["web_revenue_to_ad_spend_ratio"] = (
            round(web_revenue / ad_spend, 2)
            if ad_spend > 0
            else 0.0
        )

    return result if result else None
