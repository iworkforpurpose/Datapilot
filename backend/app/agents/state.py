"""DataPilot LangGraph state definition.

The ``DataPilotState`` TypedDict is the single object flowing through every
node in the graph.  Each node reads from it and returns a *partial* update
dict that LangGraph merges back.

Convention (TECH_CONVENTIONS.md §4):
    State must be explicitly defined using Python ``TypedDict``.
"""

from __future__ import annotations

from datetime import date
from enum import Enum
from typing import Any, NotRequired, TypedDict

import pandas as pd


# ─────────────────────────── Enums ───────────────────────────────────────────


class ProviderStatus(str, Enum):
    """Outcome of a single provider fetch attempt."""

    CONNECTED = "connected"
    SKIPPED = "skipped"
    FETCH_FAILED = "fetch_failed"
    TOKEN_EXPIRED = "token_expired"


# ─────────────────────────── Sub-dicts ───────────────────────────────────────


class ProviderResult(TypedDict):
    """Per-provider fetch result written by DataIngestionNode."""

    status: ProviderStatus
    error_message: NotRequired[str]


# ─────────────────────────── Graph State ─────────────────────────────────────


class DataPilotState(TypedDict):
    """Full LangGraph graph state for the report-generation pipeline.

    Lifecycle
    ---------
    1. Caller supplies: workspace_id, start_date, end_date, connected_providers
    2. DataIngestionNode  → raw DataFrames + provider_results
    3. MetricCalcNode     → computed_metrics  (pure Pandas, NO LLM)
    4. InsightGenNode     → llm_commentary    (Claude prose)
    5. ReportCompileNode  → report_payload    (ready for PPTX builder)
    """

    # ── Inputs (set by the caller) ───────────────────────────────────────────
    workspace_id: str
    start_date: date
    end_date: date
    connected_providers: list[str]  # e.g. ["shopify", "meta_ads", "ga4"]

    # ── Data Ingestion outputs ───────────────────────────────────────────────
    shopify_orders: NotRequired[pd.DataFrame]
    shopify_products: NotRequired[pd.DataFrame]
    meta_campaigns: NotRequired[pd.DataFrame]
    ga4_analytics: NotRequired[pd.DataFrame]
    provider_results: NotRequired[dict[str, ProviderResult]]

    # ── Metric Calculation outputs (JSON-serializable dict) ──────────────────
    computed_metrics: NotRequired[dict[str, Any]]

    # ── LLM Commentary outputs (Claude-generated prose) ──────────────────────
    llm_commentary: NotRequired[dict[str, Any]]

    # ── Report Compilation output (consumed by PPTX builder) ─────────────────
    report_payload: NotRequired[dict[str, Any]]
    report_file_path: NotRequired[str]

    # ── Error accumulator ────────────────────────────────────────────────────
    errors: NotRequired[list[dict[str, Any]]]
