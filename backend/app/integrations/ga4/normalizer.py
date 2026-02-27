"""GA4 raw report response → standardized Pandas DataFrame.

Normalizer is a pure function. It receives rows from the Google Analytics
Data API ``RunReportResponse`` and returns a typed 15-column DataFrame
matching the schema defined in ``integrations-plan.md``.
"""

from __future__ import annotations

from typing import Any

import pandas as pd


# Ordered list matching the metrics requested in connector.py
_METRIC_NAMES = [
    "sessions",
    "totalUsers",
    "newUsers",
    "screenPageViews",
    "bounceRate",
    "averageSessionDuration",
    "screenPageViewsPerSession",
    "conversions",
    "sessionConversionRate",
    "transactions",
    "totalRevenue",
]

# Ordered list matching the dimensions requested in connector.py
_DIMENSION_NAMES = [
    "date",
    "sessionSourceMedium",
    "deviceCategory",
    "country",
]


def normalize_analytics(
    dimension_headers: list[dict[str, Any]],
    metric_headers: list[dict[str, Any]],
    rows: list[dict[str, Any]],
) -> pd.DataFrame:
    """Transform a GA4 ``RunReportResponse`` into the 15-column ``ga4_analytics`` DataFrame.

    Args:
        dimension_headers: ``response.dimension_headers`` as dicts.
        metric_headers: ``response.metric_headers`` as dicts.
        rows: ``response.rows`` as dicts, each with ``dimension_values`` and ``metric_values``.

    Column spec (from integrations-plan.md §4):
        date, sessions, total_users, new_users, page_views, bounce_rate,
        avg_session_duration, pages_per_session, conversions, conversion_rate,
        transactions, total_revenue, source_medium, device_category, country
    """
    if not rows:
        return _empty_analytics_df()

    dim_names = [h.get("name", "") for h in dimension_headers]
    met_names = [h.get("name", "") for h in metric_headers]

    parsed_rows: list[dict[str, Any]] = []
    for row in rows:
        dim_values = [dv.get("value", "") for dv in row.get("dimensionValues", [])]
        met_values = [mv.get("value", "0") for mv in row.get("metricValues", [])]

        dim_map = dict(zip(dim_names, dim_values))
        met_map = dict(zip(met_names, met_values))

        parsed_rows.append(
            {
                "date": pd.to_datetime(dim_map.get("date", ""), format="%Y%m%d", errors="coerce"),
                "sessions": int(met_map.get("sessions", 0)),
                "total_users": int(met_map.get("totalUsers", 0)),
                "new_users": int(met_map.get("newUsers", 0)),
                "page_views": int(met_map.get("screenPageViews", 0)),
                "bounce_rate": float(met_map.get("bounceRate", 0)),
                "avg_session_duration": float(met_map.get("averageSessionDuration", 0)),
                "pages_per_session": float(met_map.get("screenPageViewsPerSession", 0)),
                "conversions": int(float(met_map.get("conversions", 0))),
                "conversion_rate": float(met_map.get("sessionConversionRate", 0)),
                "transactions": int(float(met_map.get("transactions", 0))),
                "total_revenue": float(met_map.get("totalRevenue", 0)),
                "source_medium": dim_map.get("sessionSourceMedium", "(none)"),
                "device_category": dim_map.get("deviceCategory", "unknown"),
                "country": dim_map.get("country", "unknown"),
            }
        )

    df = pd.DataFrame(parsed_rows)
    return df.astype(
        {
            "sessions": "int64",
            "total_users": "int64",
            "new_users": "int64",
            "page_views": "int64",
            "bounce_rate": "float64",
            "avg_session_duration": "float64",
            "pages_per_session": "float64",
            "conversions": "int64",
            "conversion_rate": "float64",
            "transactions": "int64",
            "total_revenue": "float64",
            "source_medium": "str",
            "device_category": "str",
            "country": "str",
        }
    )


def _empty_analytics_df() -> pd.DataFrame:
    return pd.DataFrame(
        columns=[
            "date", "sessions", "total_users", "new_users", "page_views",
            "bounce_rate", "avg_session_duration", "pages_per_session",
            "conversions", "conversion_rate", "transactions", "total_revenue",
            "source_medium", "device_category", "country",
        ]
    )
