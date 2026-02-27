"""Shopify OAuth 2.0 helpers — auth URL construction and token exchange."""

from __future__ import annotations

from urllib.parse import urlencode

import httpx

from app.config import settings
from app.integrations.exceptions import IntegrationError

SHOPIFY_API_VERSION = "2024-01"
SHOPIFY_SCOPES = "read_orders,read_products,read_analytics"


def build_auth_url(shop_domain: str, redirect_uri: str, state: str) -> str:
    """Build the Shopify OAuth authorization URL.

    Args:
        shop_domain: Validated ``*.myshopify.com`` domain.
        redirect_uri: The FastAPI callback URL.
        state: Encrypted CSRF state parameter.
    """
    params = urlencode(
        {
            "client_id": settings.SHOPIFY_CLIENT_ID,
            "scope": SHOPIFY_SCOPES,
            "redirect_uri": redirect_uri,
            "state": state,
        }
    )
    return f"https://{shop_domain}/admin/oauth/authorize?{params}"


async def exchange_code_for_token(
    shop_domain: str,
    code: str,
) -> dict[str, str]:
    """Exchange a temporary OAuth code for a permanent Shopify access token.

    Shopify offline access tokens do not expire — no refresh is needed.
    Returns: ``{"access_token": "shpat_...", "scope": "read_orders,..."}``
    """
    url = f"https://{shop_domain}/admin/oauth/access_token"
    payload = {
        "client_id": settings.SHOPIFY_CLIENT_ID,
        "client_secret": settings.SHOPIFY_CLIENT_SECRET,
        "code": code,
    }

    async with httpx.AsyncClient(timeout=15.0) as client:
        response = await client.post(url, json=payload)

    if response.status_code != 200:
        raise IntegrationError(
            f"Shopify token exchange failed: HTTP {response.status_code} — {response.text}"
        )

    data = response.json()
    if "access_token" not in data:
        raise IntegrationError("Shopify token exchange response missing access_token")

    return {
        "access_token": data["access_token"],
        "scope": data.get("scope", ""),
        "shop_domain": shop_domain,
    }
