# DataPilot: Day 4-7 Integrations Architecture

## Goal
Build the complete integration subsystem — a base abstract class, OAuth route flows, and data-fetching classes for Shopify, Meta Ads, and GA4 — that normalizes raw API responses into standardized Pandas DataFrames ready for the LangGraph agent.

## Project Type
**BACKEND** — FastAPI (Python 3.12, async) + Supabase + Doppler

---

## 1. Base Integration Class Design

All three connectors inherit from a single abstract base class. This enforces a uniform contract: every integration must be connectable, testable, refreshable, and fetchable.

### `backend/app/integrations/base.py`

```python
from abc import ABC, abstractmethod
from datetime import date
from typing import Any
import pandas as pd

class BaseIntegration(ABC):
    """Abstract base for all DataPilot integrations.
    
    Lifecycle: init → authorize (OAuth) → test_connection → fetch → normalize
    
    Subclasses: ShopifyIntegration, MetaAdsIntegration, GA4Integration
    """

    def __init__(self, workspace_id: str, integration_id: str):
        self.workspace_id = workspace_id
        self.integration_id = integration_id
        self._credentials: dict | None = None

    # ──────────────────── CREDENTIAL MANAGEMENT ────────────────────

    @abstractmethod
    async def load_credentials(self) -> dict:
        """Load OAuth tokens from Doppler using the doppler_secret_ref.
        Returns dict with at minimum: { access_token: str }
        May also include: refresh_token, expires_at, shop_domain, etc.
        """
        ...

    @abstractmethod
    async def refresh_token(self) -> dict:
        """Refresh an expired OAuth token. 
        Returns the new credential dict.
        Must also persist the refreshed token back to Doppler.
        Raises TokenRefreshError if refresh fails (token revoked, etc.)
        """
        ...

    # ──────────────────── CONNECTION TESTING ────────────────────

    @abstractmethod
    async def test_connection(self) -> bool:
        """Make a lightweight API call to verify the token is still valid.
        Shopify: GET /admin/api/2024-01/shop.json
        Meta:    GET /me?fields=id,name (Graph API)
        GA4:     analyticsdata.properties.runReport (1-row test)
        
        Returns True if connection is alive.
        Raises IntegrationConnectionError with details on failure.
        """
        ...

    # ──────────────────── DATA FETCHING ────────────────────

    @abstractmethod
    async def fetch(self, start_date: date, end_date: date) -> dict[str, pd.DataFrame]:
        """Fetch raw data from the provider API for the given date range.
        
        Returns a dict of named DataFrames. The keys are standardized:
          - "orders"       (Shopify)
          - "campaigns"    (Meta Ads)
          - "analytics"    (GA4)
          - "products"     (Shopify, optional)
        
        Each DataFrame follows the Normalized Schema (see section 4).
        The LangGraph agent receives these DataFrames directly.
        """
        ...

    # ──────────────────── SHARED HELPERS ────────────────────

    async def _ensure_credentials(self) -> dict:
        """Load credentials if not cached, refresh if expired."""
        if self._credentials is None:
            self._credentials = await self.load_credentials()
        if self._is_token_expired():
            self._credentials = await self.refresh_token()
        return self._credentials

    def _is_token_expired(self) -> bool:
        """Check if token is expired based on `expires_at` field."""
        if not self._credentials or "expires_at" not in self._credentials:
            return False
        from datetime import datetime, timezone
        return datetime.now(timezone.utc).timestamp() >= self._credentials["expires_at"]
```

### Custom Exceptions (`backend/app/integrations/exceptions.py`)

```python
class IntegrationError(Exception):
    """Base for all integration errors."""

class TokenRefreshError(IntegrationError):
    """OAuth token could not be refreshed (likely revoked)."""

class IntegrationConnectionError(IntegrationError):
    """Connection test failed — invalid token, rate limit, or API down."""

class DataFetchError(IntegrationError):
    """API returned an error during data fetching."""

class RateLimitError(IntegrationError):
    """Provider rate limit hit. Includes retry_after_seconds."""
    def __init__(self, message: str, retry_after_seconds: int = 60):
        super().__init__(message)
        self.retry_after_seconds = retry_after_seconds
```

### Directory Structure for Integrations

```
backend/app/integrations/
├── __init__.py
├── base.py               # BaseIntegration ABC
├── exceptions.py          # Custom exception hierarchy
├── doppler.py             # Doppler API client (get/set secrets)
├── shopify/
│   ├── __init__.py
│   ├── oauth.py           # Shopify OAuth helpers (auth URL, token exchange)
│   ├── fetcher.py         # ShopifyIntegration(BaseIntegration)
│   └── normalizer.py      # Raw JSON → Pandas DataFrame transformation
├── meta/
│   ├── __init__.py
│   ├── oauth.py           # Meta OAuth helpers
│   ├── fetcher.py         # MetaAdsIntegration(BaseIntegration)
│   └── normalizer.py      # Raw JSON → Pandas DataFrame transformation
└── ga4/
    ├── __init__.py
    ├── connector.py        # GA4Integration(BaseIntegration) — uses service account, not OAuth
    └── normalizer.py       # Raw JSON → Pandas DataFrame transformation
```

---

## 2. FastAPI OAuth Route Architecture

### Route Hierarchy

All integration routes live under `/api/v1/integrations/` and are **workspace-scoped**. The `workspace_id` is resolved from the authenticated user's active workspace.

```
POST   /api/v1/integrations/{provider}/connect     → Initiate OAuth (returns redirect URL)
GET    /api/v1/integrations/{provider}/callback     → Handle OAuth callback (exchange code for token)
POST   /api/v1/integrations/{provider}/test         → Test the stored connection
DELETE /api/v1/integrations/{provider}/disconnect    → Revoke token, delete integration row
GET    /api/v1/integrations/                         → List all integrations for the workspace
```

### Route: `backend/app/routes/integrations.py`

| Endpoint | Method | Auth | Request | Response | Logic |
|----------|--------|------|---------|----------|-------|
| `/{provider}/connect` | POST | Clerk JWT | `{ workspace_id }` | `{ redirect_url }` | Build OAuth URL with required scopes, include `state` param (encrypted workspace_id + nonce) |
| `/{provider}/callback` | GET | None (redirect) | Query params: `code`, `state`, `shop` (Shopify only) | 302 redirect to frontend | Decode `state`, exchange `code` for tokens, store tokens in Doppler, upsert `integrations` row, redirect to frontend success URL |
| `/{provider}/test` | POST | Clerk JWT | `{ workspace_id }` | `{ connected: bool, error?: str }` | Load credentials from Doppler, call `test_connection()` on the fetcher |
| `/{provider}/disconnect` | DELETE | Clerk JWT | `{ workspace_id }` | `{ success: bool }` | Revoke token with provider API, delete Doppler secret, update integration status to `revoked` |
| `/` | GET | Clerk JWT | Query: `workspace_id` | `IntegrationResponse[]` | List all integrations for the workspace with their statuses |

### OAuth Flow Detail (Shopify Example)

```
┌────────────┐     ┌───────────┐     ┌────────────┐     ┌─────────┐     ┌──────────┐
│  Frontend  │     │  FastAPI   │     │   Shopify   │     │ Doppler │     │ Supabase │
└─────┬──────┘     └─────┬─────┘     └──────┬─────┘     └────┬────┘     └────┬─────┘
      │ 1. Click           │                  │               │               │
      │ "Connect Shopify"  │                  │               │               │
      │────────────────────>                  │               │               │
      │                    │                  │               │               │
      │  2. POST /connect  │                  │               │               │
      │  { workspace_id,   │                  │               │               │
      │    shop_domain }   │                  │               │               │
      │                    │ 3. Build OAuth   │               │               │
      │ <──────────────────│    URL with      │               │               │
      │   { redirect_url } │    state param   │               │               │
      │                    │                  │               │               │
      │ 4. Redirect user ──────────────────>  │               │               │
      │    to Shopify      │                  │               │               │
      │                    │                  │               │               │
      │                    │ 5. Shopify       │               │               │
      │                    │ <────────────────│               │               │
      │                    │  callback with   │               │               │
      │                    │  code + state    │               │               │
      │                    │                  │               │               │
      │                    │ 6. Exchange code ──────────────> │               │
      │                    │    for token     │               │               │
      │                    │                  │               │               │
      │                    │ 7. Store token ─────────────────>│               │
      │                    │    in Doppler    │               │               │
      │                    │                  │               │               │
      │                    │ 8. Upsert integration row ─────────────────────>│
      │                    │    (status=connected,            │               │
      │                    │     doppler_secret_ref)          │               │
      │                    │                  │               │               │
      │ <──────────────────│ 9. 302 Redirect  │               │               │
      │   to /dashboard    │    to frontend   │               │               │
      │   ?integration=ok  │                  │               │               │
```

### State Parameter Security

The `state` param in OAuth flows must prevent CSRF attacks:

```python
# Encode: workspace_id + nonce + timestamp → encrypted string
state = encrypt(json.dumps({
    "workspace_id": "uuid-...",
    "nonce": secrets.token_urlsafe(16),
    "ts": int(time.time())
}))

# Decode on callback: decrypt → validate timestamp < 10 min → extract workspace_id
```

### Provider-Specific OAuth Details

| Provider | OAuth Type | Scopes Required | Token Lifetime | Refresh? |
|----------|-----------|-----------------|---------------|----------|
| **Shopify** | OAuth 2.0 (custom app) | `read_orders`, `read_products`, `read_analytics` | Permanent (offline access token) | No refresh needed — token is permanent unless uninstalled |
| **Meta Ads** | OAuth 2.0 (Facebook Login) | `ads_read`, `ads_management`, `read_insights` | 60-day long-lived token | Yes — exchange short-lived (1hr) → long-lived (60d), then refresh before expiry |
| **GA4** | Service Account (JWT) | Google Analytics Data API v1 | N/A — JWT-based | No OAuth flow — user uploads service account JSON key, stored in Doppler |

> **GA4 architectural note:** GA4 does **not** use OAuth for server-side access. The user provides a service account JSON key file. The frontend uploads this file, the backend validates it and stores it in Doppler. No OAuth redirect flow needed — just a file upload endpoint.

---

## 3. Doppler Client (`backend/app/integrations/doppler.py`)

All token operations are centralized in a Doppler API client:

```python
class DopplerClient:
    """Manages OAuth token storage in Doppler Secrets Manager.
    
    Secret naming convention: {PROVIDER}_{WORKSPACE_SHORT_ID}
    Example: SHOPIFY_ws_a1b2c3, META_ADS_ws_a1b2c3, GA4_ws_a1b2c3
    
    Each secret stores a JSON-encoded dict with provider-specific fields.
    """

    async def get_secret(self, ref: str) -> dict:
        """Fetch and JSON-decode a secret by its reference key."""

    async def set_secret(self, ref: str, value: dict) -> None:
        """JSON-encode and store a secret."""

    async def delete_secret(self, ref: str) -> None:
        """Remove a secret (on disconnect/revoke)."""
```

### Secret Value Structures

| Provider | Doppler Secret Value (JSON) |
|----------|-----------------------------|
| **Shopify** | `{ "access_token": "shpat_...", "shop_domain": "mystore.myshopify.com", "scopes": ["read_orders", ...] }` |
| **Meta Ads** | `{ "access_token": "EAAx...", "expires_at": 1735689600, "ad_account_id": "act_123456", "token_type": "long_lived" }` |
| **GA4** | `{ "service_account_json": { ... }, "property_id": "properties/123456" }` |

---

## 4. Data Normalization — Raw API Responses → Pandas DataFrames

### Architectural Directive
> **DATAPILOT_CONTEXT.md §4.1:** "The LLM does NOT calculate metrics. Python calculates the metrics and passes the structured data to the LLM solely for writing commentary."

The fetchers return raw data. The **normalizers** transform raw JSON into typed Pandas DataFrames with a consistent column naming convention. The **LangGraph metric calculator** (Day 8-10) consumes these DataFrames.

---

### Shopify → Commerce DataFrames

**API Source:** Shopify Admin REST API (2024-01)

#### Orders DataFrame (`shopify_orders`)

| Column | Type | Source Field | Description |
|--------|------|-------------|-------------|
| `order_id` | str | `id` | Unique order identifier |
| `order_date` | datetime | `created_at` | When the order was placed |
| `financial_status` | str | `financial_status` | paid, pending, refunded, etc. |
| `fulfillment_status` | str | `fulfillment_status` | fulfilled, partial, null |
| `total_price` | float | `total_price` | Order total (incl. tax, shipping) |
| `subtotal_price` | float | `subtotal_price` | Subtotal (excl. tax, shipping) |
| `total_discounts` | float | `total_discounts` | Total discount amount applied |
| `total_tax` | float | `total_tax` | Tax amount |
| `total_shipping` | float | `total_shipping_price_set.shop_money.amount` | Shipping cost |
| `currency` | str | `currency` | ISO currency code |
| `line_item_count` | int | `len(line_items)` | Number of items in order |
| `customer_id` | str | `customer.id` | Customer identifier |
| `is_repeat_customer` | bool | `customer.orders_count > 1` | Whether customer has ordered before |
| `source_name` | str | `source_name` | Sales channel (web, pos, mobile) |
| `cancelled_at` | datetime | `cancelled_at` | Null if not cancelled |
| `refund_amount` | float | `refunds[].transactions[].amount` | Total refund amount (aggregated) |

#### Products DataFrame (`shopify_products`) — Supplementary

| Column | Type | Source Field |
|--------|------|-------------|
| `product_id` | str | `id` |
| `title` | str | `title` |
| `product_type` | str | `product_type` |
| `vendor` | str | `vendor` |
| `total_inventory` | int | `sum(variants[].inventory_quantity)` |
| `variant_count` | int | `len(variants)` |
| `avg_price` | float | `mean(variants[].price)` |
| `created_at` | datetime | `created_at` |

---

### Meta Ads → Advertising DataFrames

**API Source:** Meta Marketing API v21.0

#### Campaigns DataFrame (`meta_campaigns`)

| Column | Type | Source Field | Description |
|--------|------|-------------|-------------|
| `campaign_id` | str | `campaign_id` | Meta campaign ID |
| `campaign_name` | str | `campaign_name` | Campaign display name |
| `date` | date | `date_start` | Metric date (daily breakdown) |
| `impressions` | int | `impressions` | Total impressions |
| `clicks` | int | `clicks` | Total clicks (all types) |
| `ctr` | float | `ctr` | Click-through rate (%) |
| `spend` | float | `spend` | Amount spent (account currency) |
| `cpm` | float | `cpm` | Cost per 1000 impressions |
| `cpc` | float | `cpc` | Cost per click |
| `reach` | int | `reach` | Unique users reached |
| `frequency` | float | `frequency` | Avg times each user saw the ad |
| `purchases` | int | `actions[type=purchase]` | Purchase conversions |
| `purchase_value` | float | `action_values[type=purchase]` | Revenue from purchases |
| `roas` | float | `purchase_value / spend` | Calculated return on ad spend |
| `add_to_cart` | int | `actions[type=add_to_cart]` | Add to cart conversions |
| `cost_per_purchase` | float | `cost_per_action_type[type=purchase]` | Cost per acquisition |
| `objective` | str | `objective` | Campaign objective |
| `status` | str | `effective_status` | ACTIVE, PAUSED, etc. |

---

### GA4 → Web Analytics DataFrames

**API Source:** Google Analytics Data API v1beta

#### Analytics DataFrame (`ga4_analytics`)

| Column | Type | Source Field | Description |
|--------|------|-------------|-------------|
| `date` | date | `dateRange` dimension | Metric date |
| `sessions` | int | `sessions` metric | Total sessions |
| `total_users` | int | `totalUsers` metric | Unique users |
| `new_users` | int | `newUsers` metric | First-time users |
| `page_views` | int | `screenPageViews` metric | Total page views |
| `bounce_rate` | float | `bounceRate` metric | Single-page session % |
| `avg_session_duration` | float | `averageSessionDuration` metric | Avg session length (seconds) |
| `pages_per_session` | float | `screenPageViewsPerSession` metric | Avg pages per session |
| `conversions` | int | `conversions` metric | Conversion events |
| `conversion_rate` | float | `sessionConversionRate` metric | Session-to-conversion % |
| `transactions` | int | `transactions` metric | E-commerce transactions |
| `total_revenue` | float | `totalRevenue` metric | Total revenue |
| `source_medium` | str | `sessionSourceMedium` dimension | Traffic source (e.g. google/organic) |
| `device_category` | str | `deviceCategory` dimension | desktop, mobile, tablet |
| `country` | str | `country` dimension | User country |

---

### Normalization Pattern

Every normalizer follows the same pattern:

```python
# Example: shopify/normalizer.py

def normalize_orders(raw_orders: list[dict]) -> pd.DataFrame:
    """Transform raw Shopify order JSON into the standardized orders DataFrame.
    
    Steps:
    1. Extract flat fields directly (order_id, total_price, etc.)
    2. Compute derived fields (is_repeat_customer, refund_amount, line_item_count)
    3. Parse datetime strings to pandas Timestamp
    4. Set column dtypes explicitly
    5. Return DataFrame with standardized column names
    """
    rows = []
    for order in raw_orders:
        rows.append({
            "order_id": str(order["id"]),
            "order_date": pd.to_datetime(order["created_at"]),
            "financial_status": order.get("financial_status", "unknown"),
            "total_price": float(order.get("total_price", 0)),
            # ... remaining fields
        })
    
    df = pd.DataFrame(rows)
    return df.astype({
        "order_id": "str",
        "total_price": "float64",
        "line_item_count": "int32",
        # ...explicit dtypes for every column
    })
```

---

## 5. Env Vars Required (New for Day 4-7)

Add these to `backend/.env` and `backend/app/config.py`:

| Variable | Purpose | Where Used |
|----------|---------|-----------|
| `SHOPIFY_CLIENT_ID` | Shopify app API key | OAuth connect flow |
| `SHOPIFY_CLIENT_SECRET` | Shopify app secret | Token exchange |
| `META_APP_ID` | Meta app ID | OAuth connect flow |
| `META_APP_SECRET` | Meta app secret | Token exchange |
| `DOPPLER_PROJECT` | Doppler project name | Doppler client |
| `DOPPLER_CONFIG` | Doppler config (dev/staging/prod) | Doppler client |
| `OAUTH_STATE_SECRET` | Encryption key for state parameter | CSRF protection |
| `FRONTEND_URL` | Frontend base URL for OAuth redirect | Callback redirect |

GA4 does not need env vars — the service account JSON is stored per-workspace in Doppler.

---

## 6. Dependencies Required (New)

Add to `requirements.txt`:

```
pandas>=2.1.0
google-analytics-data>=0.18.0
cryptography>=41.0.0
```

> `httpx` is already installed. Shopify and Meta APIs are consumed via raw HTTP (httpx), not vendor SDKs — this keeps dependencies minimal and gives full control over pagination, rate limiting, and retry logic.

---

## Risk Register

| Risk | Impact | Mitigation |
|------|--------|-----------|
| Shopify rate limit (2 req/s for REST API) | Data fetch fails mid-pull | Implement `asyncio.sleep()` backoff + `X-Shopify-Shop-Api-Call-Limit` header tracking |
| Meta token expiry mid-report | LangGraph agent fails at fetch node | `_ensure_credentials()` auto-refreshes before every fetch; long-lived tokens last 60 days |
| GA4 service account key misformat | Connection test fails | Validate JSON structure on upload (required fields: `project_id`, `private_key`, `client_email`) |
| Doppler API outage | Cannot load tokens | Cache credentials in-memory for the duration of a single report run; log the incident |
| Large Shopify stores (100k+ orders) | Memory/timeout issues | Paginate with cursor-based pagination, streaming into DataFrame chunks |

---

## Done When
- [ ] `BaseIntegration` ABC enforces `load_credentials`, `refresh_token`, `test_connection`, `fetch`
- [ ] `ShopifyIntegration`, `MetaAdsIntegration`, `GA4Integration` all implement the base class
- [ ] OAuth routes handle connect → callback → token storage for Shopify and Meta
- [ ] GA4 handles service account JSON upload and validation
- [ ] All three normalizers produce typed Pandas DataFrames matching the schemas above
- [ ] `test_connection()` works for each provider with real credentials
- [ ] Doppler client can get/set/delete secrets
- [ ] Integration status in Supabase updates correctly through the lifecycle
