# DataPilot: Day 8-10 LangGraph Engine Architecture

## Goal
Build the LangGraph-powered agent brain that orchestrates the entire report generation pipeline — fetching data from connected integrations, calculating deterministic commerce/ad-tech metrics with pure Pandas, sending structured metrics to Claude for boardroom-quality commentary, and compiling the final report payload ready for the Day 11-14 output pipeline.

## Project Type
**BACKEND** — FastAPI (Python 3.12, async) + LangGraph + Anthropic Claude + Pandas

---

## 1. LangGraph State (`TypedDict`)

> **Convention (TECH_CONVENTIONS.md §4):** State must be explicitly defined using Python `TypedDict`.

The state is the single object that flows through every node. It is immutable per-step — each node returns a partial update dict that LangGraph merges into the state.

### File: `backend/app/agents/state.py`

```python
from __future__ import annotations

from datetime import date
from typing import TypedDict, NotRequired
from enum import Enum

import pandas as pd


class ProviderStatus(str, Enum):
    """Per-provider fetch outcome."""
    CONNECTED = "connected"
    SKIPPED = "skipped"        # User never connected this provider
    FETCH_FAILED = "fetch_failed"  # API error, rate limit, or timeout
    TOKEN_EXPIRED = "token_expired"


class ProviderResult(TypedDict):
    """Result of a single provider fetch attempt."""
    status: ProviderStatus
    error_message: NotRequired[str]  # Populated only on failure


class DataPilotState(TypedDict):
    """
    The LangGraph graph state. Every node reads from and writes to this dict.

    ── Lifecycle ──
    1. Invoked with: workspace_id, report_date_range, connected_providers
    2. DataIngestionNode populates: raw DataFrames + provider_results
    3. MetricCalculationNode populates: computed_metrics
    4. InsightGenerationNode populates: llm_commentary
    5. ReportCompilationNode populates: report_payload
    """

    # ════════════════════ INPUT (set by the graph caller) ════════════════════
    workspace_id: str
    start_date: date
    end_date: date
    connected_providers: list[str]  # e.g. ["shopify", "meta_ads", "ga4"]

    # ════════════════════ DATA INGESTION OUTPUTS ════════════════════════════
    #
    # Raw normalized DataFrames from each provider fetcher.
    # Keys match the fetcher return signatures exactly:
    #   - Shopify: "orders" (16-col), "products" (8-col)
    #   - Meta Ads: "campaigns" (18-col)
    #   - GA4: "analytics" (15-col)
    #
    # If a provider is disconnected or failed, its DataFrame is empty.
    shopify_orders: NotRequired[pd.DataFrame]
    shopify_products: NotRequired[pd.DataFrame]
    meta_campaigns: NotRequired[pd.DataFrame]
    ga4_analytics: NotRequired[pd.DataFrame]

    # Per-provider fetch status (used by conditional edges)
    provider_results: NotRequired[dict[str, ProviderResult]]

    # ════════════════════ METRIC CALCULATION OUTPUTS ════════════════════════
    #
    # Deterministic metrics computed by pure Pandas math.
    # Structured as a nested dict for clean LLM prompt serialization.
    # The LLM NEVER calculates these — it only receives them.
    computed_metrics: NotRequired[dict]
    # Shape of computed_metrics:
    # {
    #     "period": {"start": "2024-01-01", "end": "2024-01-31"},
    #     "commerce": {                          # Only if Shopify connected
    #         "total_revenue": 125430.50,
    #         "total_orders": 1847,
    #         "aov": 67.91,                      # Average Order Value
    #         "refund_rate": 3.2,                 # % of orders refunded
    #         "repeat_customer_rate": 41.5,       # % repeat customers
    #         "revenue_by_day": [...],            # List of {date, revenue}
    #         "top_products": [...],              # Top 10 by revenue
    #         "fulfillment_breakdown": {...},     # fulfilled/partial/unfulfilled counts
    #         "channel_breakdown": {...},         # revenue by source_name
    #         "avg_items_per_order": 2.3,
    #         "discount_rate": 12.8,              # % of revenue from discounts
    #         "cancellation_rate": 1.4,
    #     },
    #     "advertising": {                       # Only if Meta Ads connected
    #         "total_spend": 8945.20,
    #         "total_impressions": 1_234_567,
    #         "total_clicks": 23456,
    #         "overall_ctr": 1.90,               # %
    #         "overall_cpc": 0.38,
    #         "total_purchases": 312,
    #         "total_purchase_value": 28340.00,
    #         "blended_roas": 3.17,
    #         "cost_per_acquisition": 28.67,
    #         "top_campaigns": [...],            # Top 5 by ROAS
    #         "worst_campaigns": [...],          # Bottom 5 by ROAS (spend > $50)
    #         "spend_by_day": [...],
    #         "spend_by_objective": {...},
    #     },
    #     "web_analytics": {                     # Only if GA4 connected
    #         "total_sessions": 45678,
    #         "total_users": 34567,
    #         "new_user_rate": 62.3,             # %
    #         "avg_bounce_rate": 38.5,           # %
    #         "avg_session_duration": 185.4,     # seconds
    #         "avg_pages_per_session": 3.2,
    #         "total_conversions": 567,
    #         "avg_conversion_rate": 1.24,       # %
    #         "total_transactions": 312,
    #         "total_revenue": 28340.00,
    #         "top_sources": [...],              # Top 10 by sessions
    #         "device_breakdown": {...},         # {desktop: %, mobile: %, tablet: %}
    #         "top_countries": [...],            # Top 10 by sessions
    #         "sessions_by_day": [...],
    #     },
    #     "cross_channel": {                     # Only if Shopify + Meta both connected
    #         "ad_revenue_vs_total_revenue": 22.6,  # % of Shopify revenue from Meta
    #         "cac_to_aov_ratio": 0.42,
    #         "meta_roas_vs_blended_roas": {...},
    #     },
    # }

    # ════════════════════ LLM COMMENTARY OUTPUTS ═══════════════════════════
    #
    # Claude-generated prose. Each key maps to a slide in the final report.
    # These are pure text — the LLM does NOT generate numbers here.
    llm_commentary: NotRequired[dict]
    # Shape of llm_commentary:
    # {
    #     "executive_summary": "Your store generated $125K in revenue...",
    #     "commerce_analysis": "Order volume increased 12% week-over-week...",
    #     "advertising_performance": "Your Meta campaigns achieved a blended ROAS of 3.17x...",
    #     "web_traffic_analysis": "Sessions grew 8% driven by organic search...",
    #     "cross_channel_insights": "Meta Ads drove 22.6% of total Shopify revenue...",
    #     "recommendations": ["1. Reallocate budget from...", "2. Consider..."],
    #     "risks_and_flags": ["Refund rate of 3.2% is above the 2% benchmark...", ...],
    # }

    # ════════════════════ REPORT COMPILATION OUTPUT ════════════════════════
    #
    # The final payload that the Day 11-14 PPTX builder consumes.
    report_payload: NotRequired[dict]
    # Shape:
    # {
    #     "workspace_id": "...",
    #     "period": {"start": "...", "end": "..."},
    #     "generated_at": "2024-01-31T12:00:00Z",
    #     "slides": [
    #         {
    #             "slide_number": 1,
    #             "title": "Executive Summary",
    #             "type": "executive_summary",
    #             "commentary": "...",
    #             "key_metrics": [
    #                 {"label": "Total Revenue", "value": "$125,430", "delta": "+12%"},
    #                 ...
    #             ],
    #         },
    #         {
    #             "slide_number": 2,
    #             "title": "Commerce Performance",
    #             "type": "commerce",
    #             "commentary": "...",
    #             "metrics": {...},
    #             "charts": [
    #                 {"type": "line", "title": "Daily Revenue", "data": [...]},
    #                 {"type": "bar", "title": "Top Products", "data": [...]},
    #             ],
    #         },
    #         # ... up to 8 slides
    #     ],
    #     "metadata": {
    #         "providers_used": ["shopify", "meta_ads"],
    #         "providers_skipped": ["ga4"],
    #         "data_freshness": "2024-01-31T11:30:00Z",
    #     },
    # }

    # ════════════════════ ERROR TRACKING ═══════════════════════════════════
    errors: NotRequired[list[dict]]
    # Each error: {"node": "data_ingestion", "provider": "shopify", "message": "...", "timestamp": "..."}
```

### Why This Shape?
1. **No DataFrame serialization** — DataFrames stay as native Pandas objects within the Python process. They are never sent to the LLM.
2. **Metrics are pre-computed dicts** — The `computed_metrics` dict is JSON-serializable. It gets injected into the LLM prompt as structured context.
3. **Commentary is prose-only** — The LLM generates natural language, not numbers. Numbers come from `computed_metrics`.
4. **Report payload is self-contained** — The PPTX builder (Day 11-14) consumes `report_payload` without needing to understand DataFrames or LLM state.

---

## 2. Node Architecture

> **Convention (TECH_CONVENTIONS.md §4):** Nodes must be pure functions that take a state and return a state update.

### Directory Structure

```
backend/app/agents/
├── __init__.py
├── state.py                 # DataPilotState TypedDict + enums
├── graph.py                 # LangGraph graph definition (nodes, edges, compile)
├── nodes/
│   ├── __init__.py
│   ├── data_ingestion.py    # DataIngestionNode — calls fetchers
│   ├── metric_calculation.py # MetricCalculationNode — pure Pandas math
│   ├── insight_generation.py # InsightGenerationNode — Claude API
│   └── report_compilation.py # ReportCompilationNode — assembles final payload
├── metrics/
│   ├── __init__.py
│   ├── commerce.py          # Shopify metric calculations
│   ├── advertising.py       # Meta Ads metric calculations
│   ├── web_analytics.py     # GA4 metric calculations
│   └── cross_channel.py     # Cross-provider derived metrics
├── prompts/
│   ├── __init__.py
│   ├── system_prompt.py     # Claude system prompt (domain analyst persona)
│   ├── commerce_prompt.py   # Commerce-specific prompt template
│   ├── advertising_prompt.py # Advertising prompt template
│   ├── analytics_prompt.py  # Web analytics prompt template
│   └── executive_prompt.py  # Executive summary prompt template
└── errors.py                # Agent-specific exceptions + ErrorHandlerNode
```

---

### Node 1: `DataIngestionNode`

**File:** `backend/app/agents/nodes/data_ingestion.py`

**Responsibility:** Instantiate the correct `BaseIntegration` subclass for each connected provider, call `.fetch(start_date, end_date)`, and write the resulting DataFrames into state. Handle failures per-provider without crashing the entire graph.

```python
async def data_ingestion_node(state: DataPilotState) -> dict:
    """
    Fetch raw data from all connected providers.

    For each provider in state["connected_providers"]:
      1. Query Supabase for the integration row (get integration_id)
      2. Instantiate the fetcher (ShopifyIntegration / MetaAdsIntegration / GA4Integration)
      3. Call fetcher.fetch(start_date, end_date)
      4. Write DataFrames to state
      5. Record ProviderResult (success or failure)

    Providers NOT in connected_providers are marked as SKIPPED.

    Error handling per-provider:
      - IntegrationConnectionError → ProviderStatus.TOKEN_EXPIRED
      - TokenRefreshError → ProviderStatus.TOKEN_EXPIRED
      - DataFetchError → ProviderStatus.FETCH_FAILED
      - RateLimitError → ProviderStatus.FETCH_FAILED (with retry info logged)
      - Any other exception → ProviderStatus.FETCH_FAILED

    Returns partial state update:
    {
        "shopify_orders": DataFrame | empty,
        "shopify_products": DataFrame | empty,
        "meta_campaigns": DataFrame | empty,
        "ga4_analytics": DataFrame | empty,
        "provider_results": {
            "shopify": {"status": "connected"},
            "meta_ads": {"status": "skipped"},
            "ga4": {"status": "fetch_failed", "error_message": "..."},
        },
        "errors": [...],
    }
    """
```

**Key design decisions:**
- Each provider fetch is wrapped in its own `try/except` block. A Shopify failure does NOT prevent Meta from fetching.
- Uses `asyncio.gather()` with `return_exceptions=True` to parallelize all three provider fetches.
- Empty DataFrames are created using the existing `_empty_*_df()` factories from each normalizer module.
- The DopplerClient is injected at graph invocation time, not instantiated per-node.

---

### Node 2: `MetricCalculationNode`

**File:** `backend/app/agents/nodes/metric_calculation.py`

**Responsibility:** Pure deterministic Pandas math. Takes the raw DataFrames from state, computes all business metrics, and writes `computed_metrics` to state. **NO LLM calls. NO network I/O. NO side effects.**

> **DATAPILOT_CONTEXT.md §4.1:** "The LLM does NOT calculate metrics. Python calculates the metrics and passes the structured data to the LLM solely for writing commentary. This prevents hallucination."

```python
def metric_calculation_node(state: DataPilotState) -> dict:
    """
    Compute all business metrics from raw DataFrames.

    This is a SYNCHRONOUS, PURE function. No async, no network, no LLM.
    Input: raw DataFrames from state
    Output: {"computed_metrics": {...}}

    Metric Categories:
    1. Commerce Metrics (if shopify_orders is non-empty)
       → calls compute_commerce_metrics(orders_df, products_df)
    2. Advertising Metrics (if meta_campaigns is non-empty)
       → calls compute_advertising_metrics(campaigns_df)
    3. Web Analytics Metrics (if ga4_analytics is non-empty)
       → calls compute_web_analytics_metrics(analytics_df)
    4. Cross-Channel Metrics (if multiple providers have data)
       → calls compute_cross_channel_metrics(commerce_metrics, ad_metrics, web_metrics)
    """
```

#### Commerce Metrics (`backend/app/agents/metrics/commerce.py`)

```python
def compute_commerce_metrics(
    orders: pd.DataFrame,
    products: pd.DataFrame,
) -> dict:
    """
    Pure Pandas aggregations on the 16-column shopify_orders DataFrame.

    Calculations:
    ┌───────────────────────────┬────────────────────────────────────────────────┐
    │ Metric                    │ Formula                                        │
    ├───────────────────────────┼────────────────────────────────────────────────┤
    │ total_revenue             │ orders["total_price"].sum()                     │
    │ total_orders              │ len(orders)                                    │
    │ aov (Avg Order Value)     │ total_revenue / total_orders                   │
    │ refund_rate               │ orders[refund_amount > 0].count() / total * 100│
    │ repeat_customer_rate      │ orders[is_repeat_customer].nunique(customer_id) │
    │                           │ / orders.nunique(customer_id) * 100            │
    │ revenue_by_day            │ orders.groupby(order_date.dt.date).total_price  │
    │                           │ .sum().to_dict()                               │
    │ top_products              │ Join orders ↔ products, group by title,         │
    │                           │ sum revenue, sort desc, top 10                 │
    │ fulfillment_breakdown     │ orders.groupby(fulfillment_status).size()       │
    │ channel_breakdown         │ orders.groupby(source_name).total_price.sum()   │
    │ avg_items_per_order       │ orders["line_item_count"].mean()                │
    │ discount_rate             │ orders[total_discounts > 0].total_discounts     │
    │                           │ .sum() / total_revenue * 100                   │
    │ cancellation_rate         │ orders[cancelled_at.notna()].count()            │
    │                           │ / total_orders * 100                           │
    └───────────────────────────┴────────────────────────────────────────────────┘

    Returns JSON-serializable dict (no DataFrames, no Timestamps).
    All dates are ISO-8601 strings. All floats are rounded to 2 decimals.
    """
```

#### Advertising Metrics (`backend/app/agents/metrics/advertising.py`)

```python
def compute_advertising_metrics(campaigns: pd.DataFrame) -> dict:
    """
    Pure Pandas aggregations on the 18-column meta_campaigns DataFrame.

    Calculations:
    ┌───────────────────────────┬────────────────────────────────────────────────┐
    │ Metric                    │ Formula                                        │
    ├───────────────────────────┼────────────────────────────────────────────────┤
    │ total_spend               │ campaigns["spend"].sum()                       │
    │ total_impressions         │ campaigns["impressions"].sum()                  │
    │ total_clicks              │ campaigns["clicks"].sum()                      │
    │ overall_ctr               │ total_clicks / total_impressions * 100          │
    │ overall_cpc               │ total_spend / total_clicks                     │
    │ total_purchases           │ campaigns["purchases"].sum()                   │
    │ total_purchase_value      │ campaigns["purchase_value"].sum()              │
    │ blended_roas              │ total_purchase_value / total_spend             │
    │ cost_per_acquisition      │ total_spend / total_purchases                  │
    │ top_campaigns             │ Group by campaign_id, sum purchase_value,       │
    │                           │ compute ROAS, sort desc, top 5                 │
    │ worst_campaigns           │ Same but filter spend > $50, sort asc, top 5   │
    │ spend_by_day              │ campaigns.groupby(date).spend.sum()             │
    │ spend_by_objective        │ campaigns.groupby(objective).spend.sum()        │
    └───────────────────────────┴────────────────────────────────────────────────┘
    """
```

#### Web Analytics Metrics (`backend/app/agents/metrics/web_analytics.py`)

```python
def compute_web_analytics_metrics(analytics: pd.DataFrame) -> dict:
    """
    Pure Pandas aggregations on the 15-column ga4_analytics DataFrame.

    Calculations:
    ┌───────────────────────────┬────────────────────────────────────────────────┐
    │ Metric                    │ Formula                                        │
    ├───────────────────────────┼────────────────────────────────────────────────┤
    │ total_sessions            │ analytics["sessions"].sum()                    │
    │ total_users               │ analytics["total_users"].sum()                 │
    │ new_user_rate             │ analytics["new_users"].sum()                   │
    │                           │ / total_users * 100                            │
    │ avg_bounce_rate           │ Weighted avg: sum(bounce_rate * sessions)       │
    │                           │ / total_sessions                               │
    │ avg_session_duration      │ Weighted avg: sum(duration * sessions)          │
    │                           │ / total_sessions                               │
    │ avg_pages_per_session     │ Weighted avg: sum(pps * sessions)              │
    │                           │ / total_sessions                               │
    │ total_conversions         │ analytics["conversions"].sum()                  │
    │ avg_conversion_rate       │ total_conversions / total_sessions * 100        │
    │ total_transactions        │ analytics["transactions"].sum()                 │
    │ total_revenue             │ analytics["total_revenue"].sum()                │
    │ top_sources               │ Group by source_medium, sum sessions,           │
    │                           │ sort desc, top 10                              │
    │ device_breakdown          │ Group by device_category, sum sessions,         │
    │                           │ compute % shares                               │
    │ top_countries             │ Group by country, sum sessions,                 │
    │                           │ sort desc, top 10                              │
    │ sessions_by_day           │ analytics.groupby(date).sessions.sum()          │
    └───────────────────────────┴────────────────────────────────────────────────┘
    """
```

#### Cross-Channel Metrics (`backend/app/agents/metrics/cross_channel.py`)

```python
def compute_cross_channel_metrics(
    commerce: dict | None,
    advertising: dict | None,
    web_analytics: dict | None,
) -> dict | None:
    """
    Derived metrics that combine data from multiple providers.
    Only computed if at least 2 providers have data.

    ┌───────────────────────────┬────────────────────────────────────────────────┐
    │ Metric                    │ Formula                                        │
    ├───────────────────────────┼────────────────────────────────────────────────┤
    │ ad_revenue_vs_total       │ advertising.total_purchase_value               │
    │                           │ / commerce.total_revenue * 100                 │
    │ cac_to_aov_ratio          │ advertising.cost_per_acquisition               │
    │                           │ / commerce.aov                                │
    │ meta_roas_vs_blended_roas │ advertising.blended_roas vs                    │
    │                           │ commerce.total_revenue / advertising.total_spend│
    └───────────────────────────┴────────────────────────────────────────────────┘

    Returns None if fewer than 2 providers have data.
    """
```

---

### Node 3: `InsightGenerationNode`

**File:** `backend/app/agents/nodes/insight_generation.py`

**Responsibility:** Send `computed_metrics` to Claude (claude-sonnet-4-6) for boardroom-quality commentary. The LLM receives only pre-computed numbers and writes prose around them. **Zero math in the LLM.**

```python
async def insight_generation_node(state: DataPilotState) -> dict:
    """
    Generate LLM commentary from computed metrics.

    Steps:
    1. Read state["computed_metrics"]
    2. Build structured prompts per section (commerce, advertising, analytics, executive)
    3. Call Claude for each section (can parallelize with asyncio.gather)
    4. Return {"llm_commentary": {...}}

    Claude API config:
      - Model: claude-sonnet-4-6
      - Max tokens: 1024 per section
      - Temperature: 0.3 (factual, not creative)
      - System prompt: Domain analyst persona

    LLM prompt design:
      - The prompt contains ONLY the pre-computed metrics as JSON
      - The prompt explicitly instructs: "Do NOT calculate any numbers.
        Use only the exact numbers provided below."
      - Each section prompt is templated (see prompts/ directory)
    """
```

**Prompt Architecture:**

```
backend/app/agents/prompts/system_prompt.py
────────────────────────────────────────────
SYSTEM = """
You are DataPilot, an automated domain analyst for commerce and ad-tech.
You write boardroom-quality report commentary for e-commerce businesses.

Rules:
1. Use ONLY the exact numbers provided in the metrics JSON below.
   Do NOT calculate, estimate, or infer any numbers on your own.
2. Write in a professional but accessible tone.
3. Always contextualize numbers (e.g., "3.2% refund rate is above
   the industry benchmark of 2%").
4. Structure your analysis: observation → implication → recommendation.
5. Keep each section to 2-3 concise paragraphs.
6. Highlight risks with specific callouts.
"""
```

**Per-section prompt pattern:**

```python
# Example: commerce_prompt.py
COMMERCE_PROMPT = """
Analyze the following commerce performance metrics for the period
{start_date} to {end_date}.

Metrics:
{metrics_json}

Write a 2-3 paragraph analysis covering:
1. Revenue performance and trend
2. Order health (AOV, repeat rate, refund rate)
3. Channel performance highlights
4. One specific, actionable recommendation

Use ONLY the numbers provided above. Do NOT calculate any new numbers.
"""
```

---

### Node 4: `ReportCompilationNode`

**File:** `backend/app/agents/nodes/report_compilation.py`

**Responsibility:** Assemble `computed_metrics` + `llm_commentary` into the final `report_payload` that the PPTX builder (Day 11-14) will consume.

```python
def report_compilation_node(state: DataPilotState) -> dict:
    """
    Assemble the final report payload.

    This is a SYNCHRONOUS, PURE function. No network, no LLM.

    Steps:
    1. Determine which slides to include based on provider_results
    2. Map metrics + commentary to the 8-slide structure
    3. Format key_metrics for each slide (label, formatted value, delta)
    4. Build chart data payloads (line, bar, pie) from computed_metrics
    5. Add metadata (providers used, data freshness, generation timestamp)

    Slide Mapping (up to 8 slides):
    ┌───────┬──────────────────────┬──────────┬──────────────────────────┐
    │ Slide │ Title                │ Required │ Source                   │
    ├───────┼──────────────────────┼──────────┼──────────────────────────┤
    │   1   │ Executive Summary    │ Always   │ All available metrics    │
    │   2   │ Commerce Overview    │ Shopify  │ commerce metrics         │
    │   3   │ Revenue Trends       │ Shopify  │ commerce.revenue_by_day  │
    │   4   │ Top Products         │ Shopify  │ commerce.top_products    │
    │   5   │ Ad Performance       │ Meta     │ advertising metrics      │
    │   6   │ Campaign Breakdown   │ Meta     │ advertising.top_campaigns│
    │   7   │ Web Traffic          │ GA4      │ web_analytics metrics    │
    │   8   │ Recommendations      │ Always   │ llm_commentary.recs     │
    └───────┴──────────────────────┴──────────┴──────────────────────────┘

    If a provider is disconnected, its slides are omitted and remaining
    slides are renumbered. Minimum viable report = Slide 1 + Slide 8
    (requires at least 1 connected provider).

    Returns: {"report_payload": {...}}
    """
```

---

### Error Handler Node

**File:** `backend/app/agents/errors.py`

> **Convention (TECH_CONVENTIONS.md §4):** Always include a fallback/error-handling node for API timeouts.

```python
def error_handler_node(state: DataPilotState) -> dict:
    """
    Global fallback node. Reached if a critical failure occurs mid-graph.

    Behavior:
    1. Log all accumulated errors from state["errors"]
    2. If at least 1 provider succeeded → proceed to metric_calculation
       (graph can still produce a partial report)
    3. If ALL providers failed → mark report as failed, write to report_logs
       table, and halt the graph

    Returns: either routes to metric_calculation or terminates with
    {"report_payload": {"status": "failed", "errors": [...]}}
    """
```

---

## 3. Graph Definition — Edges & Conditional Routing

**File:** `backend/app/agents/graph.py`

### Graph Topology

```
                    ┌─────────────────┐
                    │   START          │
                    └────────┬────────┘
                             │
                             ▼
                    ┌─────────────────┐
                    │ DataIngestion   │
                    │ Node            │
                    └────────┬────────┘
                             │
                     ┌───────┴───────┐
                     │  route_after  │
                     │  _ingestion() │
                     └───┬───────┬───┘
                         │       │
              ┌──────────┘       └──────────┐
              ▼                              ▼
    ┌─────────────────┐           ┌─────────────────┐
    │ MetricCalc      │           │ ErrorHandler     │
    │ Node            │           │ Node             │
    └────────┬────────┘           └────────┬────────┘
             │                             │
             ▼                     ┌───────┴───────┐
    ┌─────────────────┐            │  route_after  │
    │ InsightGen      │            │  _error()     │
    │ Node            │            └──┬─────────┬──┘
    └────────┬────────┘               │         │
             │                        │   ┌─────┘
             ▼                        │   ▼
    ┌─────────────────┐               │  END
    │ ReportCompile   │               │ (failed)
    │ Node            │◄──────────────┘
    └────────┬────────┘  (partial data ok)
             │
             ▼
    ┌─────────────────┐
    │      END        │
    └─────────────────┘
```

### Conditional Edge Definitions

```python
from langgraph.graph import StateGraph, END

from app.agents.state import DataPilotState, ProviderStatus
from app.agents.nodes.data_ingestion import data_ingestion_node
from app.agents.nodes.metric_calculation import metric_calculation_node
from app.agents.nodes.insight_generation import insight_generation_node
from app.agents.nodes.report_compilation import report_compilation_node
from app.agents.errors import error_handler_node


def route_after_ingestion(state: DataPilotState) -> str:
    """
    Conditional router after DataIngestionNode.

    Decision logic:
    1. Count how many providers have status == CONNECTED (successfully fetched)
    2. If at least 1 provider succeeded → "metric_calculation"
    3. If ALL providers failed → "error_handler"
    """
    results = state.get("provider_results", {})
    succeeded = sum(
        1 for r in results.values()
        if r["status"] == ProviderStatus.CONNECTED
    )
    if succeeded > 0:
        return "metric_calculation"
    return "error_handler"


def route_after_error(state: DataPilotState) -> str:
    """
    Conditional router after ErrorHandler.

    Decision logic:
    - If error_handler determined partial data is viable → "metric_calculation"
    - If total failure → END
    """
    # error_handler_node will set a flag in state
    report_payload = state.get("report_payload", {})
    if report_payload.get("status") == "failed":
        return END
    return "metric_calculation"


def build_datapilot_graph() -> StateGraph:
    """
    Construct and compile the DataPilot LangGraph.

    This function is called ONCE at app startup.
    The compiled graph is reused for every report run.
    """
    graph = StateGraph(DataPilotState)

    # ── Register Nodes ──
    graph.add_node("data_ingestion", data_ingestion_node)
    graph.add_node("metric_calculation", metric_calculation_node)
    graph.add_node("insight_generation", insight_generation_node)
    graph.add_node("report_compilation", report_compilation_node)
    graph.add_node("error_handler", error_handler_node)

    # ── Define Edges ──

    # START → DataIngestion (always)
    graph.set_entry_point("data_ingestion")

    # DataIngestion → conditional routing
    graph.add_conditional_edges(
        "data_ingestion",
        route_after_ingestion,
        {
            "metric_calculation": "metric_calculation",
            "error_handler": "error_handler",
        },
    )

    # ErrorHandler → conditional routing
    graph.add_conditional_edges(
        "error_handler",
        route_after_error,
        {
            "metric_calculation": "metric_calculation",
            END: END,
        },
    )

    # MetricCalculation → InsightGeneration (always, deterministic)
    graph.add_edge("metric_calculation", "insight_generation")

    # InsightGeneration → ReportCompilation (always)
    graph.add_edge("insight_generation", "report_compilation")

    # ReportCompilation → END
    graph.add_edge("report_compilation", END)

    return graph.compile()
```

### How the Graph Handles Disconnected Providers

| Scenario | connected_providers | provider_results | Behavior |
|----------|-------------------|------------------|----------|
| All 3 connected, all succeed | `["shopify", "meta_ads", "ga4"]` | All `CONNECTED` | Full 8-slide report |
| Shopify + GA4 only | `["shopify", "ga4"]` | Meta → `SKIPPED` | 6-slide report (no ad slides) |
| Only Meta Ads | `["meta_ads"]` | Shopify/GA4 → `SKIPPED` | 4-slide report (exec + ads + campaign + recs) |
| Shopify connected but API fails | `["shopify"]` | Shopify → `FETCH_FAILED` | → `error_handler` → total failure → `END` |
| Shopify + Meta, Shopify fails | `["shopify", "meta_ads"]` | Shopify → `FETCH_FAILED`, Meta → `CONNECTED` | Partial report with only Ads slides |

---

## 4. Invocation Pattern

How the LangGraph agent gets called from the FastAPI/Celery layer:

```python
# Called from: Celery task or FastAPI endpoint for on-demand reports

from app.agents.graph import build_datapilot_graph
from app.agents.state import DataPilotState

# Build once at app startup
compiled_graph = build_datapilot_graph()


async def run_report(
    workspace_id: str,
    start_date: date,
    end_date: date,
    connected_providers: list[str],
) -> dict:
    """Execute the full LangGraph pipeline for a workspace."""

    initial_state: DataPilotState = {
        "workspace_id": workspace_id,
        "start_date": start_date,
        "end_date": end_date,
        "connected_providers": connected_providers,
    }

    # LangGraph handles the full node traversal
    final_state = await compiled_graph.ainvoke(initial_state)

    # The report_payload is ready for the PPTX builder
    return final_state["report_payload"]
```

---

## 5. Dependencies Required (New for Day 8-10)

Add to `requirements.txt`:

```
langgraph>=0.2.0
langchain-anthropic>=0.3.0
anthropic>=0.40.0
```

Add to `backend/app/config.py`:

```python
# Anthropic / LLM
ANTHROPIC_API_KEY: str = ""
CLAUDE_MODEL: str = "claude-sonnet-4-6"
CLAUDE_MAX_TOKENS: int = 1024
CLAUDE_TEMPERATURE: float = 0.3
```

---

## 6. Risk Register

| Risk | Impact | Mitigation |
|------|--------|------------|
| Claude API timeout mid-insight | Report generation fails | Set 60s timeout per call, retry once with exponential backoff. If still fails, omit that commentary section and note "AI commentary unavailable" in the slide. |
| Claude rate limit (429) | Parallel section calls may exceed RPM | Serialize section calls with 1s delay between them. Only 4-5 calls per report. |
| Large Shopify stores (100k+ orders) | `metric_calculation_node` slow | Pre-filter DataFrame to date range (already done in fetcher). All Pandas ops are O(n) aggregations — 100k rows is ~200ms. |
| Empty DataFrame edge case | Division by zero in metric formulas | Every metric formula guards against zero denominators: `total_revenue / total_orders if total_orders > 0 else 0.0` |
| LLM hallucinates numbers | Report contains incorrect data | System prompt explicitly forbids calculation. Commentary is cross-referenced with `computed_metrics` in `report_compilation_node` — numbers in slides come from metrics, not commentary. |
| State serialization for checkpointing | LangGraph checkpointers cannot serialize DataFrames | Use in-memory execution only (no checkpointing). The entire graph runs in <30s. If it fails, re-run from scratch. |

---

## Done When
- [ ] `DataPilotState` TypedDict defined with all fields
- [ ] `DataIngestionNode` fetches from all connected providers with per-provider error isolation
- [ ] `MetricCalculationNode` computes all metrics with pure Pandas (zero LLM)
- [ ] `InsightGenerationNode` calls Claude and returns structured commentary
- [ ] `ReportCompilationNode` outputs a self-contained `report_payload`
- [ ] Conditional edges correctly route around disconnected/failed providers
- [ ] Error handler prevents total crash on partial failures
- [ ] All metric formulas guard against empty DataFrames and division by zero
