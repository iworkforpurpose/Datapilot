"""Shopify data fetcher — implements BaseIntegration for Shopify Admin REST API.

Uses raw ``httpx`` with cursor-based pagination and rate limit tracking.
Shopify offline tokens are permanent, so ``refresh_token()`` is a no-op.
"""

from __future__ import annotations

import asyncio
import logging
from datetime import date
from typing import Any

import httpx
import pandas as pd

from app.integrations.base import BaseIntegration
from app.integrations.doppler import DopplerClient, build_secret_ref
from app.integrations.exceptions import (
    DataFetchError,
    IntegrationConnectionError,
    RateLimitError,
)
from app.integrations.shopify.normalizer import normalize_orders, normalize_products
from app.models.integration import IntegrationProvider

logger = logging.getLogger(__name__)

SHOPIFY_API_VERSION = "2024-01"
PAGE_SIZE = 250  # Shopify max per page


class ShopifyIntegration(BaseIntegration):
    """Shopify integration using Admin REST API with cursor-based pagination."""

    def __init__(
        self,
        workspace_id: str,
        integration_id: str,
        doppler: DopplerClient,
    ) -> None:
        super().__init__(workspace_id, integration_id)
        self._doppler = doppler

    # ──────────────────── CREDENTIAL MANAGEMENT ────────────────────

    async def load_credentials(self) -> dict[str, Any]:
        """Load Shopify credentials from Doppler.

        Expected structure:
            {"access_token": "shpat_...", "shop_domain": "store.myshopify.com", "scope": "..."}
        """
        ref = build_secret_ref(IntegrationProvider.SHOPIFY, self.workspace_id)
        creds = await self._doppler.get_secret(ref)
        if "access_token" not in creds or "shop_domain" not in creds:
            raise IntegrationConnectionError(
                f"Shopify credentials incomplete for workspace {self.workspace_id}"
            )
        return creds

    async def refresh_token(self) -> dict[str, Any]:
        """Shopify offline tokens are permanent — no refresh needed.

        This method reloads from Doppler in case the token was rotated externally.
        """
        self._credentials = None
        return await self.load_credentials()

    # ──────────────────── CONNECTION TESTING ────────────────────

    async def test_connection(self) -> bool:
        """Verify the Shopify token by calling GET /admin/api/{version}/shop.json."""
        creds = await self._ensure_credentials()
        url = self._api_url(creds["shop_domain"], "shop.json")
        headers = self._auth_headers(creds["access_token"])

        async with httpx.AsyncClient(timeout=10.0) as client:
            response = await client.get(url, headers=headers)

        if response.status_code == 401:
            raise IntegrationConnectionError("Shopify token is invalid or revoked.")
        if response.status_code == 402:
            raise IntegrationConnectionError("Shopify store is frozen or inactive.")
        if response.status_code != 200:
            raise IntegrationConnectionError(
                f"Shopify connection test failed: HTTP {response.status_code}"
            )

        return True

    # ──────────────────── DATA FETCHING ────────────────────

    async def fetch(
        self, start_date: date, end_date: date
    ) -> dict[str, pd.DataFrame]:
        """Fetch orders and products for the given date range.

        Returns: ``{"orders": DataFrame, "products": DataFrame}``
        """
        creds = await self._ensure_credentials()
        shop = creds["shop_domain"]
        token = creds["access_token"]

        raw_orders = await self._fetch_orders(shop, token, start_date, end_date)
        raw_products = await self._fetch_products(shop, token)

        return {
            "orders": normalize_orders(raw_orders),
            "products": normalize_products(raw_products),
        }

    # ──────────────────── PRIVATE: PAGINATED FETCHERS ──────────────

    async def _fetch_orders(
        self,
        shop: str,
        token: str,
        start_date: date,
        end_date: date,
    ) -> list[dict[str, Any]]:
        """Fetch all orders within the date range using cursor-based pagination."""
        params: dict[str, str | int] = {
            "status": "any",
            "limit": PAGE_SIZE,
            "created_at_min": f"{start_date.isoformat()}T00:00:00Z",
            "created_at_max": f"{end_date.isoformat()}T23:59:59Z",
        }

        all_orders: list[dict[str, Any]] = []
        url: str | None = self._api_url(shop, "orders.json")

        async with httpx.AsyncClient(timeout=30.0) as client:
            while url:
                response = await self._rate_limited_get(
                    client, url, self._auth_headers(token), params
                )
                data = response.json()
                page_orders = data.get("orders", [])
                all_orders.extend(page_orders)

                logger.info(
                    "Shopify orders fetched: +%d (total: %d)",
                    len(page_orders),
                    len(all_orders),
                )

                # Cursor-based pagination: parse Link header for next page
                url = self._extract_next_page_url(response)
                params = {}  # Params are embedded in the next-page URL

        return all_orders

    async def _fetch_products(
        self,
        shop: str,
        token: str,
    ) -> list[dict[str, Any]]:
        """Fetch all products (no date filter, supplementary data)."""
        params: dict[str, str | int] = {"limit": PAGE_SIZE}
        all_products: list[dict[str, Any]] = []
        url: str | None = self._api_url(shop, "products.json")

        async with httpx.AsyncClient(timeout=30.0) as client:
            while url:
                response = await self._rate_limited_get(
                    client, url, self._auth_headers(token), params
                )
                data = response.json()
                page_products = data.get("products", [])
                all_products.extend(page_products)

                url = self._extract_next_page_url(response)
                params = {}

        return all_products

    # ──────────────────── RATE LIMITING ────────────────────────────

    async def _rate_limited_get(
        self,
        client: httpx.AsyncClient,
        url: str,
        headers: dict[str, str],
        params: dict[str, str | int] | None = None,
    ) -> httpx.Response:
        """Execute GET with Shopify rate limit tracking and automatic backoff.

        Shopify returns ``X-Shopify-Shop-Api-Call-Limit: 32/40`` headers.
        When usage exceeds 80% of the bucket, we sleep to avoid 429s.
        """
        max_retries = 3
        for attempt in range(max_retries):
            response = await client.get(url, headers=headers, params=params)

            if response.status_code == 429:
                retry_after = float(response.headers.get("Retry-After", "2.0"))
                logger.warning("Shopify rate limit hit, sleeping %.1fs", retry_after)
                if attempt == max_retries - 1:
                    raise RateLimitError(
                        "Shopify rate limit exceeded after max retries",
                        retry_after_seconds=int(retry_after),
                    )
                await asyncio.sleep(retry_after)
                continue

            if response.status_code != 200:
                raise DataFetchError(
                    f"Shopify API error: HTTP {response.status_code} — {response.text[:500]}"
                )

            # Proactive backoff: if bucket is >80% full, sleep 0.5s
            call_limit = response.headers.get("X-Shopify-Shop-Api-Call-Limit", "")
            if call_limit:
                try:
                    current, maximum = call_limit.split("/")
                    if int(current) / int(maximum) > 0.8:
                        await asyncio.sleep(0.5)
                except (ValueError, ZeroDivisionError):
                    pass

            return response

        raise DataFetchError("Shopify fetch failed after max retries")

    # ──────────────────── HELPERS ──────────────────────────────────

    @staticmethod
    def _api_url(shop_domain: str, endpoint: str) -> str:
        return f"https://{shop_domain}/admin/api/{SHOPIFY_API_VERSION}/{endpoint}"

    @staticmethod
    def _auth_headers(access_token: str) -> dict[str, str]:
        return {"X-Shopify-Access-Token": access_token}

    @staticmethod
    def _extract_next_page_url(response: httpx.Response) -> str | None:
        """Parse the ``Link`` header for cursor-based pagination.

        Shopify returns: ``<https://...?page_info=xyz>; rel="next"``
        """
        link_header = response.headers.get("Link", "")
        if not link_header:
            return None

        for part in link_header.split(","):
            part = part.strip()
            if 'rel="next"' in part:
                # Extract URL between < and >
                url_start = part.index("<") + 1
                url_end = part.index(">")
                return part[url_start:url_end]
        return None
