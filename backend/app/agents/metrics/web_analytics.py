"""Web-analytics metric calculations — pure Pandas, NO LLM.

Operates on the 15-column ``ga4_analytics`` DataFrame produced by the
GA4 normalizer.

Weighted averages are used for bounce rate, session duration, and pages per
session because each row represents a different dimension combination with
its own session count.

Every formula guards against zero-division and empty DataFrames.
All return values are JSON-serializable.
"""

from __future__ import annotations

from typing import Any

import pandas as pd


def compute_web_analytics_metrics(analytics: pd.DataFrame) -> dict[str, Any]:
    """Compute all web analytics KPIs from the GA4 DataFrame."""
    if analytics.empty:
        return _empty_web_analytics()

    total_sessions = int(analytics["sessions"].sum())
    total_users = int(analytics["total_users"].sum())
    total_new_users = int(analytics["new_users"].sum())
    new_user_rate = (
        round(total_new_users / total_users * 100, 2)
        if total_users > 0
        else 0.0
    )

    # Weighted averages (weight = sessions per row)
    if total_sessions > 0:
        avg_bounce_rate = round(
            float((analytics["bounce_rate"] * analytics["sessions"]).sum() / total_sessions),
            2,
        )
        avg_session_duration = round(
            float((analytics["avg_session_duration"] * analytics["sessions"]).sum() / total_sessions),
            2,
        )
        avg_pages_per_session = round(
            float((analytics["pages_per_session"] * analytics["sessions"]).sum() / total_sessions),
            2,
        )
    else:
        avg_bounce_rate = 0.0
        avg_session_duration = 0.0
        avg_pages_per_session = 0.0

    total_conversions = int(analytics["conversions"].sum())
    avg_conversion_rate = (
        round(total_conversions / total_sessions * 100, 2)
        if total_sessions > 0
        else 0.0
    )
    total_transactions = int(analytics["transactions"].sum())
    total_revenue = round(float(analytics["total_revenue"].sum()), 2)

    # Top 10 traffic sources by sessions
    top_sources = (
        analytics.groupby("source_medium")["sessions"]
        .sum()
        .nlargest(10)
        .reset_index()
        .rename(columns={"source_medium": "source"})
        .to_dict(orient="records")
    )

    # Device breakdown (% share)
    device_totals = analytics.groupby("device_category")["sessions"].sum()
    device_breakdown = (
        (device_totals / total_sessions * 100).round(2).to_dict()
        if total_sessions > 0
        else {}
    )

    # Top 10 countries by sessions
    top_countries = (
        analytics.groupby("country")["sessions"]
        .sum()
        .nlargest(10)
        .reset_index()
        .to_dict(orient="records")
    )

    # Sessions by day
    daily = analytics.copy()
    daily["day"] = daily["date"].dt.strftime("%Y-%m-%d")
    sessions_by_day = (
        daily.groupby("day")["sessions"]
        .sum()
        .reset_index()
        .rename(columns={"day": "date"})
        .to_dict(orient="records")
    )

    return {
        "total_sessions": total_sessions,
        "total_users": total_users,
        "new_user_rate": new_user_rate,
        "avg_bounce_rate": avg_bounce_rate,
        "avg_session_duration": avg_session_duration,
        "avg_pages_per_session": avg_pages_per_session,
        "total_conversions": total_conversions,
        "avg_conversion_rate": avg_conversion_rate,
        "total_transactions": total_transactions,
        "total_revenue": total_revenue,
        "top_sources": top_sources,
        "device_breakdown": device_breakdown,
        "top_countries": top_countries,
        "sessions_by_day": sessions_by_day,
    }


def _empty_web_analytics() -> dict[str, Any]:
    return {
        "total_sessions": 0,
        "total_users": 0,
        "new_user_rate": 0.0,
        "avg_bounce_rate": 0.0,
        "avg_session_duration": 0.0,
        "avg_pages_per_session": 0.0,
        "total_conversions": 0,
        "avg_conversion_rate": 0.0,
        "total_transactions": 0,
        "total_revenue": 0.0,
        "top_sources": [],
        "device_breakdown": {},
        "top_countries": [],
        "sessions_by_day": [],
    }
