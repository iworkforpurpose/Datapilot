from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlencode
from uuid import UUID

from fastapi import HTTPException, status

from app.config import settings
from app.integrations.doppler import (
    DopplerClient,
    DopplerClientError,
    DopplerSecretNotFoundError,
    build_secret_ref,
)
from app.models.integration import (
    IntegrationConnectRequest,
    IntegrationConnectResponse,
    IntegrationDisconnectResponse,
    IntegrationProvider,
    IntegrationResponse,
    IntegrationStatus,
    IntegrationTestRequest,
    IntegrationTestResponse,
    OAuthCallbackParams,
)
from app.services.oauth_state import OAuthStateError, OAuthStateManager


@dataclass(frozen=True)
class OAuthCallbackResult:
    workspace_id: UUID
    redirect_url: str


class IntegrationService:
    """Integration flow orchestration without provider fetcher implementation."""

    def __init__(
        self,
        *,
        doppler_client: DopplerClient,
        state_manager: OAuthStateManager,
        frontend_url: str,
    ) -> None:
        self._doppler = doppler_client
        self._state_manager = state_manager
        self._frontend_url = frontend_url.rstrip("/")

    async def build_connect_response(
        self,
        *,
        provider: IntegrationProvider,
        request_data: IntegrationConnectRequest,
        api_base_url: str,
    ) -> IntegrationConnectResponse:
        state = await self._state_manager.create_state(
            workspace_id=request_data.workspace_id,
            provider=provider,
            issued_at=int(time.time()),
        )
        callback_url = f"{api_base_url}/api/v1/integrations/{provider.value}/callback"
        redirect_url = self._build_provider_redirect_url(
            provider=provider,
            callback_url=callback_url,
            state=state,
            request_data=request_data,
        )
        return IntegrationConnectResponse(
            provider=provider,
            workspace_id=request_data.workspace_id,
            redirect_url=redirect_url,
            state=state,
        )

    async def handle_callback(
        self,
        *,
        provider: IntegrationProvider,
        params: OAuthCallbackParams,
    ) -> OAuthCallbackResult:
        try:
            state_payload = await self._state_manager.validate_state(
                state=params.state,
                expected_provider=provider,
            )
        except OAuthStateError as exc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=str(exc),
            ) from exc

        redirect_query: dict[str, str] = {
            "provider": provider.value,
            "workspace_id": str(state_payload.workspace_id),
        }

        if params.error:
            redirect_query["status"] = "error"
            redirect_query["message"] = params.error_description or params.error
        elif provider in {IntegrationProvider.SHOPIFY, IntegrationProvider.META_ADS} and not params.code:
            redirect_query["status"] = "error"
            redirect_query["message"] = "Missing OAuth code."
        else:
            redirect_query["status"] = "pending"
            redirect_query["message"] = "OAuth callback validated. Token exchange scaffolded only."

        redirect_url = f"{self._frontend_url}/onboarding/integrations?{urlencode(redirect_query)}"
        return OAuthCallbackResult(workspace_id=state_payload.workspace_id, redirect_url=redirect_url)

    async def test_connection(
        self,
        *,
        provider: IntegrationProvider,
        request_data: IntegrationTestRequest,
    ) -> IntegrationTestResponse:
        # Provider-specific fetchers are intentionally not implemented in this foundation step.
        return IntegrationTestResponse(
            provider=provider,
            workspace_id=request_data.workspace_id,
            connected=False,
            error="Provider test_connection() implementation pending.",
        )

    async def disconnect(
        self,
        *,
        provider: IntegrationProvider,
        workspace_id: UUID,
    ) -> IntegrationDisconnectResponse:
        secret_ref = build_secret_ref(provider, workspace_id)
        try:
            await self._doppler.delete_secret(secret_ref)
        except DopplerSecretNotFoundError:
            pass
        except DopplerClientError as exc:
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail=str(exc),
            ) from exc
        return IntegrationDisconnectResponse(provider=provider, workspace_id=workspace_id, success=True)

    async def list_integrations(self, *, workspace_id: UUID) -> list[IntegrationResponse]:
        responses: list[IntegrationResponse] = []
        for provider in IntegrationProvider:
            secret_ref = build_secret_ref(provider, workspace_id)
            status_value = IntegrationStatus.PENDING
            details: dict[str, Any] = {"scaffolded": True}
            try:
                has_secret = await self._doppler.has_secret(secret_ref)
                if has_secret:
                    status_value = IntegrationStatus.CONNECTED
            except DopplerClientError:
                details["doppler_check"] = "unavailable"
            responses.append(
                IntegrationResponse(
                    provider=provider,
                    workspace_id=workspace_id,
                    status=status_value,
                    doppler_secret_ref=secret_ref,
                    details=details,
                )
            )
        return responses

    def _build_provider_redirect_url(
        self,
        *,
        provider: IntegrationProvider,
        callback_url: str,
        state: str,
        request_data: IntegrationConnectRequest,
    ) -> str:
        if provider == IntegrationProvider.SHOPIFY:
            shop_domain = self._normalize_shop_domain(request_data.shop_domain)
            params = urlencode(
                {
                    "client_id": settings.SHOPIFY_CLIENT_ID,
                    "scope": "read_orders,read_products,read_analytics",
                    "redirect_uri": callback_url,
                    "state": state,
                }
            )
            return f"https://{shop_domain}/admin/oauth/authorize?{params}"

        if provider == IntegrationProvider.META_ADS:
            params = urlencode(
                {
                    "client_id": settings.META_APP_ID,
                    "redirect_uri": callback_url,
                    "scope": "ads_read,ads_management,read_insights",
                    "state": state,
                    "response_type": "code",
                }
            )
            return f"https://www.facebook.com/v20.0/dialog/oauth?{params}"

        return f"{self._frontend_url}/onboarding/integrations?provider=ga4&mode=service-account-upload"

    def _normalize_shop_domain(self, shop_domain: str | None) -> str:
        if shop_domain is None or not shop_domain.strip():
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="shop_domain is required for Shopify connect.",
            )
        domain = shop_domain.strip().lower().removeprefix("https://").removeprefix("http://")
        domain = domain.split("/")[0]
        if not domain.endswith(".myshopify.com"):
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="shop_domain must be a valid *.myshopify.com domain.",
            )
        return domain


async def get_integration_service() -> IntegrationService:
    try:
        state_manager = OAuthStateManager(
            secret=settings.OAUTH_STATE_SECRET,
            ttl_seconds=settings.OAUTH_STATE_TTL_SECONDS,
        )
    except OAuthStateError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(exc),
        ) from exc
    return IntegrationService(
        doppler_client=DopplerClient.from_settings(),
        state_manager=state_manager,
        frontend_url=settings.FRONTEND_URL,
    )
