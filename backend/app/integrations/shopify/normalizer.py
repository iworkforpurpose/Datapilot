"""Shopify raw JSON → standardized Pandas DataFrames.

Normalizers are pure functions. They receive raw API JSON and return typed DataFrames
matching the schema defined in ``integrations-plan.md``.
"""

from __future__ import annotations

from typing import Any

import pandas as pd


def normalize_orders(raw_orders: list[dict[str, Any]]) -> pd.DataFrame:
    """Transform raw Shopify order objects into the 16-column ``shopify_orders`` DataFrame.

    Column spec (from integrations-plan.md §4):
        order_id, order_date, financial_status, fulfillment_status,
        total_price, subtotal_price, total_discounts, total_tax, total_shipping,
        currency, line_item_count, customer_id, is_repeat_customer,
        source_name, cancelled_at, refund_amount
    """
    if not raw_orders:
        return _empty_orders_df()

    rows: list[dict[str, Any]] = []
    for order in raw_orders:
        customer = order.get("customer") or {}

        # Aggregate refund amounts across all refund transactions
        refund_amount = 0.0
        for refund in order.get("refunds") or []:
            for txn in refund.get("transactions") or []:
                refund_amount += float(txn.get("amount", 0))

        # Shipping cost lives in a nested price-set structure
        shipping_set = order.get("total_shipping_price_set") or {}
        shop_money = shipping_set.get("shop_money") or {}
        total_shipping = float(shop_money.get("amount", 0))

        rows.append(
            {
                "order_id": str(order["id"]),
                "order_date": pd.to_datetime(order.get("created_at")),
                "financial_status": order.get("financial_status", "unknown"),
                "fulfillment_status": order.get("fulfillment_status") or "unfulfilled",
                "total_price": float(order.get("total_price", 0)),
                "subtotal_price": float(order.get("subtotal_price", 0)),
                "total_discounts": float(order.get("total_discounts", 0)),
                "total_tax": float(order.get("total_tax", 0)),
                "total_shipping": total_shipping,
                "currency": order.get("currency", "USD"),
                "line_item_count": len(order.get("line_items") or []),
                "customer_id": str(customer.get("id", "")),
                "is_repeat_customer": int(customer.get("orders_count", 0)) > 1,
                "source_name": order.get("source_name", "unknown"),
                "cancelled_at": pd.to_datetime(order.get("cancelled_at")),
                "refund_amount": refund_amount,
            }
        )

    df = pd.DataFrame(rows)
    return df.astype(
        {
            "order_id": "str",
            "financial_status": "str",
            "fulfillment_status": "str",
            "total_price": "float64",
            "subtotal_price": "float64",
            "total_discounts": "float64",
            "total_tax": "float64",
            "total_shipping": "float64",
            "currency": "str",
            "line_item_count": "int32",
            "customer_id": "str",
            "is_repeat_customer": "bool",
            "source_name": "str",
            "refund_amount": "float64",
        }
    )


def normalize_products(raw_products: list[dict[str, Any]]) -> pd.DataFrame:
    """Transform raw Shopify product objects into the 8-column ``shopify_products`` DataFrame.

    Column spec (from integrations-plan.md §4):
        product_id, title, product_type, vendor,
        total_inventory, variant_count, avg_price, created_at
    """
    if not raw_products:
        return _empty_products_df()

    rows: list[dict[str, Any]] = []
    for product in raw_products:
        variants = product.get("variants") or []
        prices = [float(v.get("price", 0)) for v in variants]
        inventory = sum(int(v.get("inventory_quantity", 0)) for v in variants)

        rows.append(
            {
                "product_id": str(product["id"]),
                "title": product.get("title", ""),
                "product_type": product.get("product_type", ""),
                "vendor": product.get("vendor", ""),
                "total_inventory": inventory,
                "variant_count": len(variants),
                "avg_price": sum(prices) / len(prices) if prices else 0.0,
                "created_at": pd.to_datetime(product.get("created_at")),
            }
        )

    df = pd.DataFrame(rows)
    return df.astype(
        {
            "product_id": "str",
            "title": "str",
            "product_type": "str",
            "vendor": "str",
            "total_inventory": "int32",
            "variant_count": "int32",
            "avg_price": "float64",
        }
    )


# ─────────────────────────── Empty DataFrame factories ───────────────────────


def _empty_orders_df() -> pd.DataFrame:
    return pd.DataFrame(
        columns=[
            "order_id", "order_date", "financial_status", "fulfillment_status",
            "total_price", "subtotal_price", "total_discounts", "total_tax",
            "total_shipping", "currency", "line_item_count", "customer_id",
            "is_repeat_customer", "source_name", "cancelled_at", "refund_amount",
        ]
    )


def _empty_products_df() -> pd.DataFrame:
    return pd.DataFrame(
        columns=[
            "product_id", "title", "product_type", "vendor",
            "total_inventory", "variant_count", "avg_price", "created_at",
        ]
    )
