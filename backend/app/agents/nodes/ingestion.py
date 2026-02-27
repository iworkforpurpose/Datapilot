"""DataIngestionNode — parallel async data fetching from connected providers.

This node instantiates the correct ``BaseIntegration`` subclass for each
provider in ``state["connected_providers"]``, calls ``.fetch()`` in parallel,
and writes the resulting DataFrames into the graph state.

Each provider is fetched independently — a Shopify failure does NOT prevent
Meta Ads from succeeding.
"""

from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timezone
from typing import Any

import pandas as pd

from app.agents.state import DataPilotState, ProviderResult, ProviderStatus
from app.integrations.doppler import DopplerClient
from app.integrations.exceptions import (
    DataFetchError,
    IntegrationConnectionError,
    IntegrationError,
    RateLimitError,
    TokenRefreshError,
)
from app.integrations.ga4.connector import GA4Integration
from app.integrations.ga4.normalizer import _empty_analytics_df
from app.integrations.meta.fetcher import MetaAdsIntegration
from app.integrations.meta.normalizer import _empty_campaigns_df
from app.integrations.shopify.fetcher import ShopifyIntegration
from app.integrations.shopify.normalizer import _empty_orders_df, _empty_products_df

logger = logging.getLogger(__name__)

# Provider string → (fetcher class, state keys for the returned DataFrames)
_PROVIDER_REGISTRY: dict[str, type] = {
    "shopify": ShopifyIntegration,
    "meta_ads": MetaAdsIntegration,
    "ga4": GA4Integration,
}

ALL_PROVIDERS = ["shopify", "meta_ads", "ga4"]


async def data_ingestion_node(state: DataPilotState) -> dict[str, Any]:
    """Fetch raw data from all connected providers in parallel.

    For each provider in ``connected_providers``:
      1. Instantiate the fetcher with a shared DopplerClient
      2. Call ``fetcher.fetch(start_date, end_date)``
      3. Write DataFrames to state
      4. Record a ``ProviderResult`` (success or failure)

    Providers not listed in ``connected_providers`` are marked SKIPPED.
    """
    workspace_id: str = state["workspace_id"]
    start_date = state["start_date"]
    end_date = state["end_date"]
    connected: list[str] = state["connected_providers"]

    doppler = DopplerClient.from_settings()
    provider_results: dict[str, ProviderResult] = {}
    errors: list[dict[str, Any]] = list(state.get("errors", []))

    # Mark disconnected providers as SKIPPED
    for p in ALL_PROVIDERS:
        if p not in connected:
            provider_results[p] = {"status": ProviderStatus.SKIPPED}

    # Build async tasks for connected providers
    async def _fetch_provider(provider: str) -> tuple[str, dict[str, pd.DataFrame] | Exception]:
        fetcher_cls = _PROVIDER_REGISTRY.get(provider)
        if fetcher_cls is None:
            return provider, ValueError(f"Unknown provider: {provider}")
        # All fetcher constructors accept (workspace_id, integration_id, doppler)
        # We use workspace_id as integration_id placeholder; the fetcher loads
        # the real integration_id from the credentials in Doppler.
        fetcher = fetcher_cls(
            workspace_id=workspace_id,
            integration_id=workspace_id,
            doppler=doppler,
        )
        try:
            data = await fetcher.fetch(start_date, end_date)
            return provider, data
        except Exception as exc:  # noqa: BLE001
            return provider, exc

    tasks = [_fetch_provider(p) for p in connected]
    results = await asyncio.gather(*tasks)

    # Process results
    fetched_frames: dict[str, pd.DataFrame] = {}
    for provider, outcome in results:
        if isinstance(outcome, Exception):
            status, msg = _classify_error(outcome)
            provider_results[provider] = {"status": status, "error_message": msg}
            errors.append({
                "node": "data_ingestion",
                "provider": provider,
                "message": msg,
                "timestamp": datetime.now(timezone.utc).isoformat(),
            })
            logger.error("Provider %s fetch failed: %s", provider, msg)
        else:
            provider_results[provider] = {"status": ProviderStatus.CONNECTED}
            fetched_frames.update({f"{provider}_{k}": v for k, v in outcome.items()})
            logger.info("Provider %s fetched successfully.", provider)

    return {
        "shopify_orders": fetched_frames.get("shopify_orders", _empty_orders_df()),
        "shopify_products": fetched_frames.get("shopify_products", _empty_products_df()),
        "meta_campaigns": fetched_frames.get("meta_ads_campaigns", _empty_campaigns_df()),
        "ga4_analytics": fetched_frames.get("ga4_analytics", _empty_analytics_df()),
        "provider_results": provider_results,
        "errors": errors,
    }


def _classify_error(exc: Exception) -> tuple[ProviderStatus, str]:
    """Map an integration exception to a ``ProviderStatus`` and message."""
    if isinstance(exc, (IntegrationConnectionError, TokenRefreshError)):
        return ProviderStatus.TOKEN_EXPIRED, str(exc)
    if isinstance(exc, (DataFetchError, RateLimitError, IntegrationError)):
        return ProviderStatus.FETCH_FAILED, str(exc)
    return ProviderStatus.FETCH_FAILED, f"Unexpected error: {exc!r}"
