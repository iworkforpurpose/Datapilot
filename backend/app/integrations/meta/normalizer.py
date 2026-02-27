"""Meta Ads raw JSON → standardized Pandas DataFrame.

Normalizer is a pure function. It receives raw campaign insight rows from the
Meta Marketing API and returns a typed DataFrame matching the 18-column schema
defined in ``integrations-plan.md``.
"""

from __future__ import annotations

from typing import Any

import pandas as pd


def normalize_campaigns(raw_insights: list[dict[str, Any]]) -> pd.DataFrame:
    """Transform raw Meta campaign insight objects into the 18-column ``meta_campaigns`` DataFrame.

    Column spec (from integrations-plan.md §4):
        campaign_id, campaign_name, date, impressions, clicks, ctr,
        spend, cpm, cpc, reach, frequency, purchases, purchase_value,
        roas, add_to_cart, cost_per_purchase, objective, status

    The Meta API returns conversion data inside nested ``actions`` and
    ``action_values`` arrays. This normalizer flattens them to top-level columns.
    """
    if not raw_insights:
        return _empty_campaigns_df()

    rows: list[dict[str, Any]] = []
    for insight in raw_insights:
        actions = _actions_to_dict(insight.get("actions"))
        action_values = _actions_to_dict(insight.get("action_values"))
        cost_per_action = _actions_to_dict(insight.get("cost_per_action_type"))

        spend = float(insight.get("spend", 0))
        purchase_value = float(action_values.get("purchase", 0))

        rows.append(
            {
                "campaign_id": str(insight.get("campaign_id", "")),
                "campaign_name": insight.get("campaign_name", ""),
                "date": pd.to_datetime(insight.get("date_start")),
                "impressions": int(insight.get("impressions", 0)),
                "clicks": int(insight.get("clicks", 0)),
                "ctr": float(insight.get("ctr", 0)),
                "spend": spend,
                "cpm": float(insight.get("cpm", 0)),
                "cpc": float(insight.get("cpc", 0)),
                "reach": int(insight.get("reach", 0)),
                "frequency": float(insight.get("frequency", 0)),
                "purchases": int(actions.get("purchase", 0)),
                "purchase_value": purchase_value,
                "roas": round(purchase_value / spend, 4) if spend > 0 else 0.0,
                "add_to_cart": int(actions.get("add_to_cart", 0)),
                "cost_per_purchase": float(cost_per_action.get("purchase", 0)),
                "objective": insight.get("objective", ""),
                "status": insight.get("effective_status", "UNKNOWN"),
            }
        )

    df = pd.DataFrame(rows)
    return df.astype(
        {
            "campaign_id": "str",
            "campaign_name": "str",
            "impressions": "int64",
            "clicks": "int64",
            "ctr": "float64",
            "spend": "float64",
            "cpm": "float64",
            "cpc": "float64",
            "reach": "int64",
            "frequency": "float64",
            "purchases": "int64",
            "purchase_value": "float64",
            "roas": "float64",
            "add_to_cart": "int64",
            "cost_per_purchase": "float64",
            "objective": "str",
            "status": "str",
        }
    )


# ─────────────────────────── Helpers ────────────────────────────────────────


def _actions_to_dict(actions: list[dict[str, Any]] | None) -> dict[str, float]:
    """Flatten Meta's ``actions`` / ``action_values`` array into a ``{action_type: value}`` dict.

    Meta returns actions as::

        [
            {"action_type": "purchase", "value": "12"},
            {"action_type": "add_to_cart", "value": "45"},
        ]

    This helper converts it to: ``{"purchase": 12.0, "add_to_cart": 45.0}``
    """
    if not actions:
        return {}
    result: dict[str, float] = {}
    for entry in actions:
        action_type = entry.get("action_type", "")
        if action_type:
            try:
                result[action_type] = float(entry.get("value", 0))
            except (ValueError, TypeError):
                result[action_type] = 0.0
    return result


def _empty_campaigns_df() -> pd.DataFrame:
    return pd.DataFrame(
        columns=[
            "campaign_id", "campaign_name", "date", "impressions", "clicks",
            "ctr", "spend", "cpm", "cpc", "reach", "frequency", "purchases",
            "purchase_value", "roas", "add_to_cart", "cost_per_purchase",
            "objective", "status",
        ]
    )
