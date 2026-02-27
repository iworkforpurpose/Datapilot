"""Commerce metric calculations — pure Pandas, NO LLM.

Operates on the 16-column ``shopify_orders`` and 8-column ``shopify_products``
DataFrames produced by the Shopify normalizer.

Every formula guards against zero-division and empty DataFrames.
All return values are JSON-serializable (no Timestamps, no DataFrames).
"""

from __future__ import annotations

from typing import Any

import pandas as pd


def compute_commerce_metrics(
    orders: pd.DataFrame,
    products: pd.DataFrame,
) -> dict[str, Any]:
    """Compute all commerce KPIs from Shopify DataFrames.

    Returns a flat, JSON-serializable dict.
    """
    if orders.empty:
        return _empty_commerce()

    total_revenue = round(float(orders["total_price"].sum()), 2)
    total_orders = len(orders)
    aov = round(total_revenue / total_orders, 2) if total_orders > 0 else 0.0

    # Refund rate — % of orders that received any refund
    refunded_orders = int((orders["refund_amount"] > 0).sum())
    refund_rate = round(refunded_orders / total_orders * 100, 2) if total_orders > 0 else 0.0

    # Repeat-customer rate
    unique_customers = orders["customer_id"].nunique()
    repeat_customers = orders.loc[orders["is_repeat_customer"], "customer_id"].nunique()
    repeat_customer_rate = (
        round(repeat_customers / unique_customers * 100, 2)
        if unique_customers > 0
        else 0.0
    )

    # Revenue by day
    daily = orders.copy()
    daily["day"] = daily["order_date"].dt.strftime("%Y-%m-%d")
    revenue_by_day = (
        daily.groupby("day")["total_price"]
        .sum()
        .round(2)
        .reset_index()
        .rename(columns={"day": "date", "total_price": "revenue"})
        .to_dict(orient="records")
    )

    # Top products (by revenue contribution per line-item count proxy)
    top_products: list[dict[str, Any]] = []
    if not products.empty:
        top_products = (
            products.nlargest(10, "avg_price")[["title", "avg_price", "total_inventory"]]
            .rename(columns={"avg_price": "price", "total_inventory": "inventory"})
            .assign(price=lambda df: df["price"].round(2))
            .to_dict(orient="records")
        )

    # Fulfillment breakdown
    fulfillment_breakdown = (
        orders["fulfillment_status"]
        .value_counts()
        .to_dict()
    )

    # Channel breakdown (revenue by source_name)
    channel_breakdown = (
        orders.groupby("source_name")["total_price"]
        .sum()
        .round(2)
        .to_dict()
    )

    # Avg items per order
    avg_items_per_order = round(float(orders["line_item_count"].mean()), 2)

    # Discount rate — total discounts as % of revenue
    total_discounts = float(orders["total_discounts"].sum())
    discount_rate = round(total_discounts / total_revenue * 100, 2) if total_revenue > 0 else 0.0

    # Cancellation rate
    cancelled_count = int(orders["cancelled_at"].notna().sum())
    cancellation_rate = round(cancelled_count / total_orders * 100, 2) if total_orders > 0 else 0.0

    return {
        "total_revenue": total_revenue,
        "total_orders": total_orders,
        "aov": aov,
        "refund_rate": refund_rate,
        "repeat_customer_rate": repeat_customer_rate,
        "revenue_by_day": revenue_by_day,
        "top_products": top_products,
        "fulfillment_breakdown": fulfillment_breakdown,
        "channel_breakdown": channel_breakdown,
        "avg_items_per_order": avg_items_per_order,
        "discount_rate": discount_rate,
        "cancellation_rate": cancellation_rate,
    }


def _empty_commerce() -> dict[str, Any]:
    return {
        "total_revenue": 0.0,
        "total_orders": 0,
        "aov": 0.0,
        "refund_rate": 0.0,
        "repeat_customer_rate": 0.0,
        "revenue_by_day": [],
        "top_products": [],
        "fulfillment_breakdown": {},
        "channel_breakdown": {},
        "avg_items_per_order": 0.0,
        "discount_rate": 0.0,
        "cancellation_rate": 0.0,
    }
