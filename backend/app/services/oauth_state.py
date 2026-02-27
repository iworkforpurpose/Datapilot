from __future__ import annotations

import base64
import hashlib
import secrets
from uuid import UUID

from cryptography.fernet import Fernet, InvalidToken
from pydantic import BaseModel, Field

from app.models.integration import IntegrationProvider


class OAuthStateError(ValueError):
    """Raised when OAuth state generation or validation fails."""


class OAuthStatePayload(BaseModel):
    workspace_id: UUID
    provider: IntegrationProvider
    nonce: str = Field(min_length=16)
    issued_at: int


class OAuthStateManager:
    """Create and validate encrypted OAuth state payloads."""

    def __init__(self, secret: str, ttl_seconds: int = 600) -> None:
        if not secret:
            raise OAuthStateError("OAUTH_STATE_SECRET must be configured.")
        digest = hashlib.sha256(secret.encode("utf-8")).digest()
        self._fernet = Fernet(base64.urlsafe_b64encode(digest))
        self._ttl_seconds = ttl_seconds

    async def create_state(
        self,
        *,
        workspace_id: UUID,
        provider: IntegrationProvider,
        issued_at: int,
    ) -> str:
        payload = OAuthStatePayload(
            workspace_id=workspace_id,
            provider=provider,
            nonce=secrets.token_urlsafe(16),
            issued_at=issued_at,
        )
        token = self._fernet.encrypt(payload.model_dump_json().encode("utf-8"))
        return token.decode("utf-8")

    async def validate_state(
        self,
        *,
        state: str,
        expected_provider: IntegrationProvider,
    ) -> OAuthStatePayload:
        try:
            raw_payload = self._fernet.decrypt(state.encode("utf-8"), ttl=self._ttl_seconds)
        except InvalidToken as exc:
            raise OAuthStateError("Invalid or expired OAuth state.") from exc

        payload = OAuthStatePayload.model_validate_json(raw_payload)
        if payload.provider != expected_provider:
            raise OAuthStateError("OAuth state provider mismatch.")
        return payload
