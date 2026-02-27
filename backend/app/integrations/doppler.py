from __future__ import annotations

import json
import re
from typing import Any, Mapping
from uuid import UUID

import httpx

from app.config import settings
from app.models.integration import IntegrationProvider


class DopplerClientError(RuntimeError):
    """Raised when a Doppler API operation fails."""


class DopplerSecretNotFoundError(DopplerClientError):
    """Raised when a Doppler secret reference does not exist."""


def build_secret_ref(provider: IntegrationProvider | str, workspace_id: UUID | str) -> str:
    """Build secret key with `{PROVIDER}_{WORKSPACE_SHORT_ID}` convention."""
    provider_key = provider.value if isinstance(provider, IntegrationProvider) else str(provider)
    normalized_workspace_id = re.sub(r"[^a-zA-Z0-9]", "", str(workspace_id)).lower()
    if len(normalized_workspace_id) < 6:
        raise ValueError("workspace_id must contain at least 6 alphanumeric characters")
    workspace_short_id = f"ws_{normalized_workspace_id[:6]}"
    return f"{provider_key.upper()}_{workspace_short_id}"


class DopplerClient:
    """Async Doppler Secrets API client."""

    def __init__(
        self,
        *,
        token: str,
        project: str,
        config: str,
        base_url: str = "https://api.doppler.com",
        timeout_seconds: float = 10.0,
    ) -> None:
        self._token = token
        self._project = project
        self._config = config
        self._base_url = base_url.rstrip("/")
        self._timeout = timeout_seconds

    @classmethod
    def from_settings(cls) -> "DopplerClient":
        return cls(
            token=settings.DOPPLER_TOKEN,
            project=settings.DOPPLER_PROJECT,
            config=settings.DOPPLER_CONFIG,
            base_url=settings.DOPPLER_API_BASE_URL,
        )

    async def get_secret(self, ref: str) -> dict[str, Any]:
        """Fetch and JSON-decode a secret value by reference key."""
        self._ensure_config()
        response = await self._request(
            method="GET",
            path="/v3/configs/config/secret",
            params={
                "project": self._project,
                "config": self._config,
                "name": ref,
                "include_dynamic_secrets": "true",
            },
        )
        if response.status_code == 404:
            raise DopplerSecretNotFoundError(f"Doppler secret not found: {ref}")
        self._raise_for_status(response)
        payload = response.json()
        secret_value = self._extract_secret_value(payload, ref)
        if secret_value is None:
            raise DopplerSecretNotFoundError(f"Doppler secret not found: {ref}")
        return self._decode_secret_value(ref, secret_value)

    async def set_secret(self, ref: str, value: Mapping[str, Any]) -> None:
        """JSON-encode and store a secret value."""
        self._ensure_config()
        encoded = json.dumps(dict(value), separators=(",", ":"), sort_keys=True)
        attempts = [
            (
                "/v3/configs/config/secrets",
                {"project": self._project, "config": self._config, "secrets": {ref: encoded}},
            ),
            (
                "/v3/configs/config/secret",
                {"project": self._project, "config": self._config, "name": ref, "value": encoded},
            ),
        ]
        last_error: DopplerClientError | None = None
        for path, body in attempts:
            response = await self._request(method="POST", path=path, json=body)
            if response.status_code in {200, 201, 202, 204}:
                return
            last_error = self._response_error(response, "set", ref)
        raise last_error or DopplerClientError(f"Failed to set Doppler secret: {ref}")

    async def delete_secret(self, ref: str) -> None:
        """Delete a secret reference."""
        self._ensure_config()
        response = await self._request(
            method="DELETE",
            path="/v3/configs/config/secret",
            params={"project": self._project, "config": self._config, "name": ref},
        )
        if response.status_code == 404:
            raise DopplerSecretNotFoundError(f"Doppler secret not found: {ref}")
        self._raise_for_status(response)

    async def has_secret(self, ref: str) -> bool:
        """Return True if a secret exists and can be decoded."""
        try:
            await self.get_secret(ref)
            return True
        except DopplerSecretNotFoundError:
            return False

    def _ensure_config(self) -> None:
        if not self._token or not self._project or not self._config:
            raise DopplerClientError(
                "Doppler client misconfigured. Set DOPPLER_TOKEN, DOPPLER_PROJECT, and DOPPLER_CONFIG."
            )

    async def _request(
        self,
        *,
        method: str,
        path: str,
        params: dict[str, str] | None = None,
        json: Mapping[str, Any] | None = None,
    ) -> httpx.Response:
        url = f"{self._base_url}{path}"
        headers = {
            "Authorization": f"Bearer {self._token}",
            "Accept": "application/json",
        }
        async with httpx.AsyncClient(timeout=self._timeout) as client:
            response = await client.request(
                method=method,
                url=url,
                params=params,
                json=json,
                headers=headers,
            )
        return response

    def _extract_secret_value(self, payload: dict[str, Any], ref: str) -> Any | None:
        secret_obj = payload.get("secret")
        if isinstance(secret_obj, dict):
            for key in ("computed", "raw", "value"):
                if key in secret_obj:
                    return secret_obj[key]
        secrets_obj = payload.get("secrets")
        if isinstance(secrets_obj, dict):
            candidate = secrets_obj.get(ref)
            if isinstance(candidate, dict):
                for key in ("computed", "raw", "value"):
                    if key in candidate:
                        return candidate[key]
            return candidate
        return None

    def _decode_secret_value(self, ref: str, value: Any) -> dict[str, Any]:
        if isinstance(value, dict):
            return value
        if not isinstance(value, str):
            raise DopplerClientError(f"Doppler secret {ref} has unsupported value type: {type(value)!r}")
        try:
            parsed = json.loads(value)
        except json.JSONDecodeError as exc:
            raise DopplerClientError(f"Doppler secret {ref} is not valid JSON") from exc
        if not isinstance(parsed, dict):
            raise DopplerClientError(f"Doppler secret {ref} must decode to a JSON object")
        return parsed

    def _raise_for_status(self, response: httpx.Response) -> None:
        if response.is_success:
            return
        raise self._response_error(response, "execute", "request")

    def _response_error(self, response: httpx.Response, action: str, ref: str) -> DopplerClientError:
        message = f"Doppler API failed to {action} secret {ref}: HTTP {response.status_code}"
        body_text = response.text.strip()
        if body_text:
            message = f"{message}; body={body_text}"
        return DopplerClientError(message)
