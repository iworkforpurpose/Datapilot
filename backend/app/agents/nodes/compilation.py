"""ReportCompilationNode — assembles the final report payload.

Merges ``computed_metrics`` and ``llm_commentary`` into a self-contained
``report_payload`` dict that the Day 11-14 PPTX builder will consume
directly.

This is a SYNCHRONOUS, PURE function.  No network, no LLM.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from app.agents.state import DataPilotState, ProviderStatus


def report_compilation_node(state: DataPilotState) -> dict[str, Any]:
    """Compile the final report payload from metrics + commentary.

    Slide mapping (up to 8 slides, provider-dependent):
        1  Executive Summary    — always present
        2  Commerce Overview    — requires Shopify
        3  Revenue Trends       — requires Shopify
        4  Top Products         — requires Shopify
        5  Ad Performance       — requires Meta Ads
        6  Campaign Breakdown   — requires Meta Ads
        7  Web Traffic          — requires GA4
        8  Recommendations      — always present

    Disconnected provider slides are omitted; remaining slides are
    renumbered sequentially.
    """
    metrics = state.get("computed_metrics", {})
    commentary = state.get("llm_commentary", {})
    provider_results = state.get("provider_results", {})
    period = metrics.get("period", {})

    providers_used: list[str] = []
    providers_skipped: list[str] = []
    for provider, result in provider_results.items():
        if result["status"] == ProviderStatus.CONNECTED:
            providers_used.append(provider)
        else:
            providers_skipped.append(provider)

    slides: list[dict[str, Any]] = []

    # ── Slide: Executive Summary (always) ────────────────────────────────
    exec_key_metrics = _build_executive_key_metrics(metrics)
    slides.append({
        "title": "Executive Summary",
        "type": "executive_summary",
        "commentary": commentary.get("executive_summary", ""),
        "key_metrics": exec_key_metrics,
    })

    # ── Commerce slides (Shopify) ────────────────────────────────────────
    commerce = metrics.get("commerce")
    if commerce is not None:
        slides.append({
            "title": "Commerce Overview",
            "type": "commerce",
            "commentary": commentary.get("commerce_analysis", ""),
            "metrics": {
                "total_revenue": _fmt_currency(commerce.get("total_revenue", 0)),
                "total_orders": commerce.get("total_orders", 0),
                "aov": _fmt_currency(commerce.get("aov", 0)),
                "refund_rate": f"{commerce.get('refund_rate', 0)}%",
                "repeat_customer_rate": f"{commerce.get('repeat_customer_rate', 0)}%",
                "avg_items_per_order": commerce.get("avg_items_per_order", 0),
                "discount_rate": f"{commerce.get('discount_rate', 0)}%",
                "cancellation_rate": f"{commerce.get('cancellation_rate', 0)}%",
            },
            "charts": [
                {
                    "type": "bar",
                    "title": "Fulfillment Status",
                    "data": [
                        {"label": k, "value": v}
                        for k, v in commerce.get("fulfillment_breakdown", {}).items()
                    ],
                },
                {
                    "type": "bar",
                    "title": "Revenue by Channel",
                    "data": [
                        {"label": k, "value": v}
                        for k, v in commerce.get("channel_breakdown", {}).items()
                    ],
                },
            ],
        })

        slides.append({
            "title": "Revenue Trends",
            "type": "revenue_trends",
            "commentary": "",
            "charts": [
                {
                    "type": "line",
                    "title": "Daily Revenue",
                    "data": commerce.get("revenue_by_day", []),
                },
            ],
        })

        slides.append({
            "title": "Top Products",
            "type": "top_products",
            "commentary": "",
            "charts": [
                {
                    "type": "bar",
                    "title": "Top 10 Products",
                    "data": commerce.get("top_products", []),
                },
            ],
        })

    # ── Advertising slides (Meta Ads) ────────────────────────────────────
    advertising = metrics.get("advertising")
    if advertising is not None:
        slides.append({
            "title": "Ad Performance",
            "type": "advertising",
            "commentary": commentary.get("advertising_performance", ""),
            "metrics": {
                "total_spend": _fmt_currency(advertising.get("total_spend", 0)),
                "blended_roas": f"{advertising.get('blended_roas', 0)}x",
                "overall_ctr": f"{advertising.get('overall_ctr', 0)}%",
                "overall_cpc": _fmt_currency(advertising.get("overall_cpc", 0)),
                "cost_per_acquisition": _fmt_currency(advertising.get("cost_per_acquisition", 0)),
                "total_purchases": advertising.get("total_purchases", 0),
            },
            "charts": [
                {
                    "type": "line",
                    "title": "Daily Ad Spend",
                    "data": advertising.get("spend_by_day", []),
                },
                {
                    "type": "bar",
                    "title": "Spend by Objective",
                    "data": [
                        {"label": k, "value": v}
                        for k, v in advertising.get("spend_by_objective", {}).items()
                    ],
                },
            ],
        })

        slides.append({
            "title": "Campaign Breakdown",
            "type": "campaign_breakdown",
            "commentary": "",
            "top_campaigns": advertising.get("top_campaigns", []),
            "worst_campaigns": advertising.get("worst_campaigns", []),
        })

    # ── Web Traffic slide (GA4) ──────────────────────────────────────────
    web = metrics.get("web_analytics")
    if web is not None:
        slides.append({
            "title": "Web Traffic",
            "type": "web_traffic",
            "commentary": commentary.get("web_traffic_analysis", ""),
            "metrics": {
                "total_sessions": web.get("total_sessions", 0),
                "total_users": web.get("total_users", 0),
                "avg_bounce_rate": f"{web.get('avg_bounce_rate', 0)}%",
                "avg_session_duration": f"{round(web.get('avg_session_duration', 0))}s",
                "avg_conversion_rate": f"{web.get('avg_conversion_rate', 0)}%",
                "total_revenue": _fmt_currency(web.get("total_revenue", 0)),
            },
            "charts": [
                {
                    "type": "line",
                    "title": "Daily Sessions",
                    "data": web.get("sessions_by_day", []),
                },
                {
                    "type": "pie",
                    "title": "Device Breakdown",
                    "data": [
                        {"label": k, "value": v}
                        for k, v in web.get("device_breakdown", {}).items()
                    ],
                },
            ],
        })

    # ── Slide: Recommendations (always) ──────────────────────────────────
    recs_text = commentary.get("recommendations", "")
    risks_text = commentary.get("risks_and_flags", "")
    cross_text = commentary.get("cross_channel_insights", "")

    slides.append({
        "title": "Recommendations & Risks",
        "type": "recommendations",
        "commentary": recs_text,
        "risks": risks_text,
        "cross_channel_insights": cross_text,
    })

    # Assign sequential slide numbers
    for idx, slide in enumerate(slides, start=1):
        slide["slide_number"] = idx

    report_payload: dict[str, Any] = {
        "workspace_id": state["workspace_id"],
        "period": period,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "slides": slides,
        "metadata": {
            "providers_used": providers_used,
            "providers_skipped": providers_skipped,
            "total_slides": len(slides),
            "data_freshness": datetime.now(timezone.utc).isoformat(),
        },
    }

    return {"report_payload": report_payload}


# ─────────────────────────── Helpers ─────────────────────────────────────────


def _fmt_currency(value: float | int) -> str:
    """Format a number as a USD currency string."""
    return f"${value:,.2f}"


def _build_executive_key_metrics(metrics: dict[str, Any]) -> list[dict[str, str]]:
    """Build the key-metrics array for the Executive Summary slide."""
    key_metrics: list[dict[str, str]] = []

    commerce = metrics.get("commerce")
    if commerce is not None:
        key_metrics.append({
            "label": "Total Revenue",
            "value": _fmt_currency(commerce.get("total_revenue", 0)),
        })
        key_metrics.append({
            "label": "Total Orders",
            "value": str(commerce.get("total_orders", 0)),
        })
        key_metrics.append({
            "label": "Avg Order Value",
            "value": _fmt_currency(commerce.get("aov", 0)),
        })

    advertising = metrics.get("advertising")
    if advertising is not None:
        key_metrics.append({
            "label": "Ad Spend",
            "value": _fmt_currency(advertising.get("total_spend", 0)),
        })
        key_metrics.append({
            "label": "ROAS",
            "value": f"{advertising.get('blended_roas', 0)}x",
        })

    web = metrics.get("web_analytics")
    if web is not None:
        key_metrics.append({
            "label": "Sessions",
            "value": f"{web.get('total_sessions', 0):,}",
        })
        key_metrics.append({
            "label": "Conversion Rate",
            "value": f"{web.get('avg_conversion_rate', 0)}%",
        })

    return key_metrics
