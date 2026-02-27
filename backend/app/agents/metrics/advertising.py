"""Advertising metric calculations — pure Pandas, NO LLM.

Operates on the 18-column ``meta_campaigns`` DataFrame produced by the
Meta Ads normalizer.

Every formula guards against zero-division and empty DataFrames.
All return values are JSON-serializable.
"""

from __future__ import annotations

from typing import Any

import pandas as pd


def compute_advertising_metrics(campaigns: pd.DataFrame) -> dict[str, Any]:
    """Compute all advertising KPIs from the Meta campaigns DataFrame."""
    if campaigns.empty:
        return _empty_advertising()

    total_spend = round(float(campaigns["spend"].sum()), 2)
    total_impressions = int(campaigns["impressions"].sum())
    total_clicks = int(campaigns["clicks"].sum())
    overall_ctr = (
        round(total_clicks / total_impressions * 100, 2)
        if total_impressions > 0
        else 0.0
    )
    overall_cpc = round(total_spend / total_clicks, 2) if total_clicks > 0 else 0.0

    total_purchases = int(campaigns["purchases"].sum())
    total_purchase_value = round(float(campaigns["purchase_value"].sum()), 2)
    blended_roas = (
        round(total_purchase_value / total_spend, 2)
        if total_spend > 0
        else 0.0
    )
    cost_per_acquisition = (
        round(total_spend / total_purchases, 2)
        if total_purchases > 0
        else 0.0
    )

    # Top 5 campaigns by ROAS (aggregate per campaign_id)
    by_campaign = (
        campaigns.groupby(["campaign_id", "campaign_name"])
        .agg(
            spend=("spend", "sum"),
            purchase_value=("purchase_value", "sum"),
            impressions=("impressions", "sum"),
            clicks=("clicks", "sum"),
            purchases=("purchases", "sum"),
        )
        .reset_index()
    )
    by_campaign["roas"] = by_campaign.apply(
        lambda r: round(r["purchase_value"] / r["spend"], 2) if r["spend"] > 0 else 0.0,
        axis=1,
    )

    top_campaigns = (
        by_campaign.nlargest(5, "roas")[
            ["campaign_name", "spend", "purchase_value", "roas", "purchases"]
        ]
        .assign(spend=lambda df: df["spend"].round(2))
        .assign(purchase_value=lambda df: df["purchase_value"].round(2))
        .to_dict(orient="records")
    )

    # Worst 5 campaigns by ROAS (only those with spend > $50)
    eligible = by_campaign[by_campaign["spend"] > 50]
    worst_campaigns = (
        eligible.nsmallest(5, "roas")[
            ["campaign_name", "spend", "purchase_value", "roas", "purchases"]
        ]
        .assign(spend=lambda df: df["spend"].round(2))
        .assign(purchase_value=lambda df: df["purchase_value"].round(2))
        .to_dict(orient="records")
        if not eligible.empty
        else []
    )

    # Spend by day
    daily = campaigns.copy()
    daily["day"] = daily["date"].dt.strftime("%Y-%m-%d")
    spend_by_day = (
        daily.groupby("day")["spend"]
        .sum()
        .round(2)
        .reset_index()
        .rename(columns={"day": "date"})
        .to_dict(orient="records")
    )

    # Spend by objective
    spend_by_objective = (
        campaigns.groupby("objective")["spend"]
        .sum()
        .round(2)
        .to_dict()
    )

    return {
        "total_spend": total_spend,
        "total_impressions": total_impressions,
        "total_clicks": total_clicks,
        "overall_ctr": overall_ctr,
        "overall_cpc": overall_cpc,
        "total_purchases": total_purchases,
        "total_purchase_value": total_purchase_value,
        "blended_roas": blended_roas,
        "cost_per_acquisition": cost_per_acquisition,
        "top_campaigns": top_campaigns,
        "worst_campaigns": worst_campaigns,
        "spend_by_day": spend_by_day,
        "spend_by_objective": spend_by_objective,
    }


def _empty_advertising() -> dict[str, Any]:
    return {
        "total_spend": 0.0,
        "total_impressions": 0,
        "total_clicks": 0,
        "overall_ctr": 0.0,
        "overall_cpc": 0.0,
        "total_purchases": 0,
        "total_purchase_value": 0.0,
        "blended_roas": 0.0,
        "cost_per_acquisition": 0.0,
        "top_campaigns": [],
        "worst_campaigns": [],
        "spend_by_day": [],
        "spend_by_objective": {},
    }
