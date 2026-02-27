from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import RedirectResponse

from app.auth.clerk import require_bearer_token
from app.models.integration import (
    IntegrationConnectRequest,
    IntegrationConnectResponse,
    IntegrationDisconnectRequest,
    IntegrationDisconnectResponse,
    IntegrationProvider,
    IntegrationResponse,
    IntegrationTestRequest,
    IntegrationTestResponse,
    OAuthCallbackParams,
)
from app.services.integration_service import IntegrationService, get_integration_service

router = APIRouter(prefix="/api/v1/integrations", tags=["integrations"])


@router.post("/{provider}/connect", response_model=IntegrationConnectResponse)
async def connect_provider(
    provider: IntegrationProvider,
    request_data: IntegrationConnectRequest,
    request: Request,
    _token: Annotated[str, Depends(require_bearer_token)],
    service: Annotated[IntegrationService, Depends(get_integration_service)],
) -> IntegrationConnectResponse:
    api_base_url = str(request.base_url).rstrip("/")
    return await service.build_connect_response(
        provider=provider,
        request_data=request_data,
        api_base_url=api_base_url,
    )


@router.get("/{provider}/callback", response_class=RedirectResponse)
async def oauth_callback(
    provider: IntegrationProvider,
    params: Annotated[OAuthCallbackParams, Depends()],
    service: Annotated[IntegrationService, Depends(get_integration_service)],
) -> RedirectResponse:
    result = await service.handle_callback(provider=provider, params=params)
    return RedirectResponse(url=result.redirect_url, status_code=302)


@router.post("/{provider}/test", response_model=IntegrationTestResponse)
async def test_provider_connection(
    provider: IntegrationProvider,
    request_data: IntegrationTestRequest,
    _token: Annotated[str, Depends(require_bearer_token)],
    service: Annotated[IntegrationService, Depends(get_integration_service)],
) -> IntegrationTestResponse:
    return await service.test_connection(provider=provider, request_data=request_data)


@router.delete("/{provider}/disconnect", response_model=IntegrationDisconnectResponse)
async def disconnect_provider(
    provider: IntegrationProvider,
    request_data: IntegrationDisconnectRequest,
    _token: Annotated[str, Depends(require_bearer_token)],
    service: Annotated[IntegrationService, Depends(get_integration_service)],
) -> IntegrationDisconnectResponse:
    return await service.disconnect(provider=provider, workspace_id=request_data.workspace_id)


@router.get("/", response_model=list[IntegrationResponse])
async def list_workspace_integrations(
    workspace_id: Annotated[UUID, Query()],
    _token: Annotated[str, Depends(require_bearer_token)],
    service: Annotated[IntegrationService, Depends(get_integration_service)],
) -> list[IntegrationResponse]:
    return await service.list_integrations(workspace_id=workspace_id)
