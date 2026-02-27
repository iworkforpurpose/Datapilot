from __future__ import annotations

from abc import ABC, abstractmethod
from datetime import date, datetime, timezone
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    import pandas as pd


class BaseIntegration(ABC):
    """Base contract for all provider integrations."""

    def __init__(self, workspace_id: str, integration_id: str) -> None:
        self.workspace_id = workspace_id
        self.integration_id = integration_id
        self._credentials: dict[str, Any] | None = None

    @abstractmethod
    async def load_credentials(self) -> dict[str, Any]:
        """Load provider credentials from secure storage."""

    @abstractmethod
    async def refresh_token(self) -> dict[str, Any]:
        """Refresh provider credentials and persist the new token set."""

    @abstractmethod
    async def test_connection(self) -> bool:
        """Run a lightweight provider call to confirm credentials are valid."""

    @abstractmethod
    async def fetch(self, start_date: date, end_date: date) -> dict[str, "pd.DataFrame"]:
        """Fetch provider data and return normalized DataFrames."""

    async def _ensure_credentials(self) -> dict[str, Any]:
        """Load credentials if needed and refresh when expired."""
        if self._credentials is None:
            self._credentials = await self.load_credentials()
        if self._is_token_expired():
            self._credentials = await self.refresh_token()
        return self._credentials

    def _is_token_expired(self) -> bool:
        """Check token expiry using the optional `expires_at` epoch field."""
        if self._credentials is None:
            return False
        expires_at = self._credentials.get("expires_at")
        if not isinstance(expires_at, (int, float)):
            return False
        return datetime.now(timezone.utc).timestamp() >= float(expires_at)
