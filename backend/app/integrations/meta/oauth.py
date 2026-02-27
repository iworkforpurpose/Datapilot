"""Meta Ads OAuth 2.0 helpers — auth URL, token exchange, and long-lived token swap."""

from __future__ import annotations

import time
from urllib.parse import urlencode

import httpx

from app.config import settings
from app.integrations.exceptions import IntegrationError, TokenRefreshError

GRAPH_API_VERSION = "v21.0"
META_SCOPES = "ads_read,ads_management,read_insights"


def build_auth_url(redirect_uri: str, state: str) -> str:
    """Build the Facebook Login OAuth authorization URL."""
    params = urlencode(
        {
            "client_id": settings.META_APP_ID,
            "redirect_uri": redirect_uri,
            "scope": META_SCOPES,
            "state": state,
            "response_type": "code",
        }
    )
    return f"https://www.facebook.com/{GRAPH_API_VERSION}/dialog/oauth?{params}"


async def exchange_code_for_token(code: str, redirect_uri: str) -> dict[str, str | int]:
    """Exchange a temporary OAuth code for a short-lived Meta access token.

    Returns: ``{"access_token": "EAAx...", "token_type": "bearer", "expires_in": 3600}``
    """
    url = f"https://graph.facebook.com/{GRAPH_API_VERSION}/oauth/access_token"
    params = {
        "client_id": settings.META_APP_ID,
        "client_secret": settings.META_APP_SECRET,
        "redirect_uri": redirect_uri,
        "code": code,
    }

    async with httpx.AsyncClient(timeout=15.0) as client:
        response = await client.get(url, params=params)

    if response.status_code != 200:
        raise IntegrationError(
            f"Meta token exchange failed: HTTP {response.status_code} — {response.text}"
        )

    data = response.json()
    if "access_token" not in data:
        raise IntegrationError("Meta token exchange response missing access_token")
    return data


async def exchange_for_long_lived_token(short_lived_token: str) -> dict[str, str | int | float]:
    """Exchange a short-lived (1 hr) token for a long-lived (60 day) token.

    Returns a credential dict ready for Doppler storage:
    ``{"access_token": "...", "token_type": "long_lived", "expires_at": <epoch>}``
    """
    url = f"https://graph.facebook.com/{GRAPH_API_VERSION}/oauth/access_token"
    params = {
        "grant_type": "fb_exchange_token",
        "client_id": settings.META_APP_ID,
        "client_secret": settings.META_APP_SECRET,
        "fb_exchange_token": short_lived_token,
    }

    async with httpx.AsyncClient(timeout=15.0) as client:
        response = await client.get(url, params=params)

    if response.status_code != 200:
        raise IntegrationError(
            f"Meta long-lived token exchange failed: HTTP {response.status_code} — {response.text}"
        )

    data = response.json()
    if "access_token" not in data:
        raise IntegrationError("Meta long-lived token exchange response missing access_token")

    expires_in = int(data.get("expires_in", 5_184_000))  # default 60 days
    return {
        "access_token": data["access_token"],
        "token_type": "long_lived",
        "expires_at": time.time() + expires_in,
    }


async def refresh_long_lived_token(current_token: str) -> dict[str, str | int | float]:
    """Refresh a long-lived token before expiry.

    Meta allows refreshing a valid, non-expired long-lived token for a new one.
    Raises ``TokenRefreshError`` if the current token is already expired or revoked.
    """
    url = f"https://graph.facebook.com/{GRAPH_API_VERSION}/oauth/access_token"
    params = {
        "grant_type": "fb_exchange_token",
        "client_id": settings.META_APP_ID,
        "client_secret": settings.META_APP_SECRET,
        "fb_exchange_token": current_token,
    }

    async with httpx.AsyncClient(timeout=15.0) as client:
        response = await client.get(url, params=params)

    if response.status_code != 200:
        raise TokenRefreshError(
            f"Meta token refresh failed: HTTP {response.status_code} — {response.text}"
        )

    data = response.json()
    if "access_token" not in data:
        raise TokenRefreshError("Meta token refresh response missing access_token")

    expires_in = int(data.get("expires_in", 5_184_000))
    return {
        "access_token": data["access_token"],
        "token_type": "long_lived",
        "expires_at": time.time() + expires_in,
    }
