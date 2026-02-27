from __future__ import annotations

from enum import Enum
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class IntegrationProvider(str, Enum):
    SHOPIFY = "shopify"
    META_ADS = "meta_ads"
    GA4 = "ga4"


class IntegrationStatus(str, Enum):
    PENDING = "pending"
    CONNECTED = "connected"
    ERROR = "error"
    REVOKED = "revoked"


class IntegrationConnectRequest(BaseModel):
    workspace_id: UUID
    shop_domain: str | None = Field(default=None, max_length=255)


class IntegrationConnectResponse(BaseModel):
    provider: IntegrationProvider
    workspace_id: UUID
    redirect_url: str
    state: str


class OAuthCallbackParams(BaseModel):
    model_config = ConfigDict(extra="ignore")

    state: str = Field(min_length=12)
    code: str | None = None
    error: str | None = None
    error_description: str | None = None
    shop: str | None = None


class IntegrationTestRequest(BaseModel):
    workspace_id: UUID


class IntegrationTestResponse(BaseModel):
    provider: IntegrationProvider
    workspace_id: UUID
    connected: bool
    error: str | None = None


class IntegrationDisconnectRequest(BaseModel):
    workspace_id: UUID


class IntegrationDisconnectResponse(BaseModel):
    provider: IntegrationProvider
    workspace_id: UUID
    success: bool


class IntegrationResponse(BaseModel):
    provider: IntegrationProvider
    workspace_id: UUID
    status: IntegrationStatus
    doppler_secret_ref: str
    details: dict[str, Any] = Field(default_factory=dict)
