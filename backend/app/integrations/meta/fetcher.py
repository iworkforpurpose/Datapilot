"""Meta Ads data fetcher — implements BaseIntegration for Meta Marketing API.

Uses raw ``httpx`` to pull campaign insights with daily breakdowns.
Handles long-lived token refresh via the separate ``oauth`` module.
"""

from __future__ import annotations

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
    TokenRefreshError,
)
from app.integrations.meta.normalizer import normalize_campaigns
from app.integrations.meta.oauth import refresh_long_lived_token
from app.models.integration import IntegrationProvider

logger = logging.getLogger(__name__)

GRAPH_API_VERSION = "v21.0"
GRAPH_API_BASE = f"https://graph.facebook.com/{GRAPH_API_VERSION}"

# Fields requested from the campaign insights endpoint
INSIGHT_FIELDS = ",".join(
    [
        "campaign_id",
        "campaign_name",
        "impressions",
        "clicks",
        "ctr",
        "spend",
        "cpm",
        "cpc",
        "reach",
        "frequency",
        "actions",
        "action_values",
        "cost_per_action_type",
        "objective",
        "date_start",
    ]
)


class MetaAdsIntegration(BaseIntegration):
    """Meta Ads integration using the Marketing API with daily insights breakdown."""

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
        """Load Meta Ads credentials from Doppler.

        Expected structure:
            {
                "access_token": "EAAx...",
                "ad_account_id": "act_123456",
                "token_type": "long_lived",
                "expires_at": 1735689600
            }
        """
        ref = build_secret_ref(IntegrationProvider.META_ADS, self.workspace_id)
        creds = await self._doppler.get_secret(ref)
        if "access_token" not in creds or "ad_account_id" not in creds:
            raise IntegrationConnectionError(
                f"Meta Ads credentials incomplete for workspace {self.workspace_id}"
            )
        return creds

    async def refresh_token(self) -> dict[str, Any]:
        """Refresh the long-lived Meta token before it expires.

        Meta long-lived tokens last 60 days. This exchanges the current
        valid token for a fresh one and persists it back to Doppler.
        """
        creds = self._credentials or await self.load_credentials()
        current_token = creds["access_token"]

        try:
            new_token_data = await refresh_long_lived_token(current_token)
        except TokenRefreshError:
            logger.error("Meta token refresh failed for workspace %s", self.workspace_id)
            raise

        # Merge new token data with existing creds (preserve ad_account_id)
        updated_creds = {**creds, **new_token_data}

        # Persist refreshed token back to Doppler
        ref = build_secret_ref(IntegrationProvider.META_ADS, self.workspace_id)
        await self._doppler.set_secret(ref, updated_creds)

        self._credentials = updated_creds
        logger.info("Meta token refreshed for workspace %s", self.workspace_id)
        return updated_creds

    # ──────────────────── CONNECTION TESTING ────────────────────

    async def test_connection(self) -> bool:
        """Verify the Meta token by calling GET /me?fields=id,name."""
        creds = await self._ensure_credentials()
        url = f"{GRAPH_API_BASE}/me"
        params = {"fields": "id,name", "access_token": creds["access_token"]}

        async with httpx.AsyncClient(timeout=10.0) as client:
            response = await client.get(url, params=params)

        if response.status_code != 200:
            error_data = response.json().get("error", {})
            error_msg = error_data.get("message", response.text[:300])
            raise IntegrationConnectionError(
                f"Meta connection test failed: {error_msg}"
            )

        return True

    # ──────────────────── DATA FETCHING ────────────────────

    async def fetch(
        self, start_date: date, end_date: date
    ) -> dict[str, pd.DataFrame]:
        """Fetch campaign insights for the given date range.

        Returns: ``{"campaigns": DataFrame}``
        The DataFrame follows the 18-column schema from integrations-plan.md.
        """
        creds = await self._ensure_credentials()
        ad_account_id = creds["ad_account_id"]
        token = creds["access_token"]

        # Fetch campaigns first to get their metadata (objective, effective_status)
        campaigns = await self._fetch_campaigns(ad_account_id, token)
        campaign_meta = {c["id"]: c for c in campaigns}

        # Fetch insights with daily breakdown for each campaign
        raw_insights = await self._fetch_insights(
            ad_account_id, token, start_date, end_date
        )

        # Enrich insights with campaign-level metadata not in the insights response
        for insight in raw_insights:
            cid = insight.get("campaign_id", "")
            meta = campaign_meta.get(cid, {})
            insight.setdefault("objective", meta.get("objective", ""))
            insight.setdefault("effective_status", meta.get("effective_status", "UNKNOWN"))

        return {"campaigns": normalize_campaigns(raw_insights)}

    # ──────────────────── PRIVATE: API FETCHERS ──────────────────

    async def _fetch_campaigns(
        self, ad_account_id: str, token: str
    ) -> list[dict[str, Any]]:
        """Fetch campaign metadata (id, name, objective, status)."""
        url = f"{GRAPH_API_BASE}/{ad_account_id}/campaigns"
        params = {
            "fields": "id,name,objective,effective_status",
            "limit": "500",
            "access_token": token,
        }

        all_campaigns: list[dict[str, Any]] = []

        async with httpx.AsyncClient(timeout=30.0) as client:
            while url:
                response = await client.get(url, params=params)
                self._check_response(response, "campaigns")

                data = response.json()
                all_campaigns.extend(data.get("data", []))

                # Meta cursor-based pagination
                paging = data.get("paging", {})
                url = paging.get("next")
                params = {}  # Next page URL includes all params

        logger.info("Meta campaigns fetched: %d", len(all_campaigns))
        return all_campaigns

    async def _fetch_insights(
        self,
        ad_account_id: str,
        token: str,
        start_date: date,
        end_date: date,
    ) -> list[dict[str, Any]]:
        """Fetch campaign-level insights with daily time breakdown."""
        url = f"{GRAPH_API_BASE}/{ad_account_id}/insights"
        params: dict[str, str] = {
            "fields": INSIGHT_FIELDS,
            "level": "campaign",
            "time_increment": "1",  # Daily breakdown
            "time_range": f'{{"since":"{start_date.isoformat()}","until":"{end_date.isoformat()}"}}',
            "limit": "500",
            "access_token": token,
        }

        all_insights: list[dict[str, Any]] = []

        async with httpx.AsyncClient(timeout=60.0) as client:
            while url:
                response = await client.get(url, params=params)
                self._check_response(response, "insights")

                data = response.json()
                all_insights.extend(data.get("data", []))

                paging = data.get("paging", {})
                url = paging.get("next")
                params = {}

        logger.info("Meta insights fetched: %d rows", len(all_insights))
        return all_insights

    # ──────────────────── HELPERS ──────────────────────────────────

    @staticmethod
    def _check_response(response: httpx.Response, context: str) -> None:
        """Validate a Meta Graph API response and raise on errors."""
        if response.status_code == 200:
            return

        try:
            error_data = response.json().get("error", {})
        except Exception:
            error_data = {}

        error_code = error_data.get("code", response.status_code)
        error_msg = error_data.get("message", response.text[:500])

        if response.status_code == 429 or error_code == 32:
            raise DataFetchError(
                f"Meta API rate limit on {context}: {error_msg}"
            )
        if response.status_code in {401, 403} or error_code in {190, 102}:
            raise IntegrationConnectionError(
                f"Meta token invalid/expired during {context}: {error_msg}"
            )
        raise DataFetchError(
            f"Meta API error on {context}: HTTP {response.status_code} — {error_msg}"
        )
