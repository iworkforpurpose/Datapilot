"""GA4 data fetcher — implements BaseIntegration for Google Analytics Data API v1beta.

Uses the official ``google-analytics-data`` library for JWT-based service account
authentication. GA4 does **not** use OAuth redirect flows — the user provides a
service account JSON key which is stored in Doppler.

The library handles JWT signing, token caching, and automatic refresh internally,
so ``refresh_token()`` is a no-op here.
"""

from __future__ import annotations

import json
import logging
from datetime import date
from typing import Any

import pandas as pd
from google.analytics.data_v1beta import BetaAnalyticsDataClient
from google.analytics.data_v1beta.types import (
    DateRange,
    Dimension,
    Metric,
    RunReportRequest,
    RunReportResponse,
)
from google.oauth2.service_account import Credentials as ServiceAccountCredentials

from app.integrations.base import BaseIntegration
from app.integrations.doppler import DopplerClient, build_secret_ref
from app.integrations.exceptions import (
    DataFetchError,
    IntegrationConnectionError,
)
from app.integrations.ga4.normalizer import normalize_analytics
from app.models.integration import IntegrationProvider

logger = logging.getLogger(__name__)

# All metrics and dimensions we request from GA4
GA4_METRICS = [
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

GA4_DIMENSIONS = [
    "date",
    "sessionSourceMedium",
    "deviceCategory",
    "country",
]

# Required fields that must be present in the service account JSON
_REQUIRED_SA_FIELDS = {"project_id", "private_key", "client_email", "type"}


class GA4Integration(BaseIntegration):
    """GA4 integration using service account credentials and the Analytics Data API."""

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
        """Load GA4 credentials from Doppler.

        Expected Doppler secret structure::

            {
                "service_account_json": { <full Google service account key dict> },
                "property_id": "properties/123456789"
            }

        Validates that the service account JSON has the required fields.
        """
        ref = build_secret_ref(IntegrationProvider.GA4, self.workspace_id)
        creds = await self._doppler.get_secret(ref)

        if "service_account_json" not in creds or "property_id" not in creds:
            raise IntegrationConnectionError(
                f"GA4 credentials incomplete for workspace {self.workspace_id}. "
                "Expected 'service_account_json' and 'property_id'."
            )

        sa_json = creds["service_account_json"]
        if isinstance(sa_json, str):
            try:
                sa_json = json.loads(sa_json)
                creds["service_account_json"] = sa_json
            except json.JSONDecodeError as exc:
                raise IntegrationConnectionError(
                    "GA4 service_account_json is not valid JSON"
                ) from exc

        validate_service_account_json(sa_json)
        return creds

    async def refresh_token(self) -> dict[str, Any]:
        """GA4 service accounts use self-signed JWTs — no manual refresh needed.

        The ``google-auth`` library handles token creation and caching internally.
        This method just reloads from Doppler in case the key was rotated.
        """
        self._credentials = None
        return await self.load_credentials()

    # ──────────────────── CONNECTION TESTING ────────────────────

    async def test_connection(self) -> bool:
        """Run a minimal 1-row report to verify the service account can access the property."""
        creds = await self._ensure_credentials()
        ga_client = self._build_client(creds["service_account_json"])
        property_id = creds["property_id"]

        try:
            request = RunReportRequest(
                property=property_id,
                date_ranges=[DateRange(start_date="yesterday", end_date="yesterday")],
                metrics=[Metric(name="sessions")],
                limit=1,
            )
            response: RunReportResponse = ga_client.run_report(request)  # type: ignore[assignment]
        except Exception as exc:
            raise IntegrationConnectionError(
                f"GA4 connection test failed: {exc}"
            ) from exc

        logger.info(
            "GA4 connection test passed for property %s (rows: %d)",
            property_id,
            response.row_count,
        )
        return True

    # ──────────────────── DATA FETCHING ────────────────────

    async def fetch(
        self, start_date: date, end_date: date
    ) -> dict[str, pd.DataFrame]:
        """Fetch analytics data for the given date range.

        Returns: ``{"analytics": DataFrame}``
        The DataFrame follows the 15-column schema from integrations-plan.md.

        GA4 Data API supports a max of 100,000 rows per request. For large
        properties with many dimension combinations, we paginate using ``offset``.
        """
        creds = await self._ensure_credentials()
        ga_client = self._build_client(creds["service_account_json"])
        property_id = creds["property_id"]

        all_rows: list[dict[str, Any]] = []
        dimension_headers: list[dict[str, Any]] = []
        metric_headers: list[dict[str, Any]] = []

        offset = 0
        page_size = 10_000  # GA4 max is 100k, 10k keeps memory reasonable

        while True:
            try:
                request = RunReportRequest(
                    property=property_id,
                    date_ranges=[
                        DateRange(
                            start_date=start_date.isoformat(),
                            end_date=end_date.isoformat(),
                        )
                    ],
                    metrics=[Metric(name=m) for m in GA4_METRICS],
                    dimensions=[Dimension(name=d) for d in GA4_DIMENSIONS],
                    limit=page_size,
                    offset=offset,
                )
                response: RunReportResponse = ga_client.run_report(request)  # type: ignore[assignment]
            except Exception as exc:
                raise DataFetchError(f"GA4 data fetch failed: {exc}") from exc

            # Capture headers from first page
            if not dimension_headers:
                dimension_headers = [
                    {"name": h.name} for h in response.dimension_headers
                ]
                metric_headers = [
                    {"name": h.name} for h in response.metric_headers
                ]

            # Serialize rows to dicts for the normalizer
            page_rows = _serialize_rows(response)
            all_rows.extend(page_rows)

            logger.info(
                "GA4 fetch: +%d rows (total: %d / %d)",
                len(page_rows),
                len(all_rows),
                response.row_count,
            )

            # Check if there are more pages
            if len(all_rows) >= response.row_count or len(page_rows) < page_size:
                break

            offset += page_size

        return {
            "analytics": normalize_analytics(
                dimension_headers, metric_headers, all_rows
            )
        }

    # ──────────────────── HELPERS ──────────────────────────────────

    @staticmethod
    def _build_client(service_account_json: dict[str, Any]) -> BetaAnalyticsDataClient:
        """Build a GA4 Data API client from a service account JSON dict.

        The ``google-auth`` library handles JWT signing, caching, and auto-refresh.
        """
        credentials = ServiceAccountCredentials.from_service_account_info(
            service_account_json,
            scopes=["https://www.googleapis.com/auth/analytics.readonly"],
        )
        return BetaAnalyticsDataClient(credentials=credentials)


def validate_service_account_json(sa_json: dict[str, Any]) -> None:
    """Validate that a service account JSON dict has all required fields.

    Raises ``IntegrationConnectionError`` if any required field is missing.
    """
    missing = _REQUIRED_SA_FIELDS - set(sa_json.keys())
    if missing:
        raise IntegrationConnectionError(
            f"GA4 service account JSON missing required fields: {', '.join(sorted(missing))}"
        )
    if sa_json.get("type") != "service_account":
        raise IntegrationConnectionError(
            f"GA4 credential 'type' must be 'service_account', got '{sa_json.get('type')}'"
        )


def _serialize_rows(response: RunReportResponse) -> list[dict[str, Any]]:
    """Convert a ``RunReportResponse`` rows into plain dicts for the normalizer."""
    rows: list[dict[str, Any]] = []
    for row in response.rows:
        rows.append(
            {
                "dimensionValues": [{"value": dv.value} for dv in row.dimension_values],
                "metricValues": [{"value": mv.value} for mv in row.metric_values],
            }
        )
    return rows
