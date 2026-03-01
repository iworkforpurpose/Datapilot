"""InsightGenerationNode — Gemini LLM commentary from computed metrics.

Sends pre-computed metrics to Google Gemini (gemini-2.5-flash) for
boardroom-quality prose.  The LLM receives ONLY JSON numbers and writes
natural language — it never calculates anything.

Uses LangChain's ChatGoogleGenerativeAI for async Gemini calls.
"""

from __future__ import annotations

import asyncio
import json
import logging
from typing import Any

from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_core.messages import HumanMessage, SystemMessage

from app.agents.prompts.advertising_prompt import ADVERTISING_PROMPT
from app.agents.prompts.analytics_prompt import ANALYTICS_PROMPT
from app.agents.prompts.commerce_prompt import COMMERCE_PROMPT
from app.agents.prompts.executive_prompt import (
    EXECUTIVE_PROMPT,
    RECOMMENDATIONS_PROMPT,
    RISKS_PROMPT,
)
from app.agents.prompts.system_prompt import SYSTEM_PROMPT
from app.agents.state import DataPilotState
from app.config import settings

logger = logging.getLogger(__name__)

_FALLBACK_TEXT = "AI commentary unavailable for this section."


async def insight_generation_node(state: DataPilotState) -> dict[str, Any]:
    """Generate LLM commentary for each report section.

    Steps:
      1. Read ``state["computed_metrics"]``
      2. Build prompts per section using templates
      3. Call Gemini for each section sequentially (respects rate limits)
      4. Return ``{"llm_commentary": {...}}``
    """
    print("💡 Insight generation node started!")
    metrics = state.get("computed_metrics", {})
    period = metrics.get("period", {})
    start_date = period.get("start", "")
    end_date = period.get("end", "")

    commentary: dict[str, Any] = {}

    # Build the list of (key, prompt) pairs based on available sections
    section_calls: list[tuple[str, str]] = []

    if "commerce" in metrics:
        section_calls.append((
            "commerce_analysis",
            COMMERCE_PROMPT.format(
                start_date=start_date,
                end_date=end_date,
                metrics_json=json.dumps(metrics["commerce"], indent=2),
            ),
        ))

    if "advertising" in metrics:
        section_calls.append((
            "advertising_performance",
            ADVERTISING_PROMPT.format(
                start_date=start_date,
                end_date=end_date,
                metrics_json=json.dumps(metrics["advertising"], indent=2),
            ),
        ))

    if "web_analytics" in metrics:
        section_calls.append((
            "web_traffic_analysis",
            ANALYTICS_PROMPT.format(
                start_date=start_date,
                end_date=end_date,
                metrics_json=json.dumps(metrics["web_analytics"], indent=2),
            ),
        ))

    # Cross-channel insights (only if present)
    if "cross_channel" in metrics:
        section_calls.append((
            "cross_channel_insights",
            (
                f"Analyze the following cross-channel metrics for {start_date} to {end_date}.\n\n"
                f"Metrics:\n{json.dumps(metrics['cross_channel'], indent=2)}\n\n"
                "Write 1-2 paragraphs highlighting the relationship between ad spend "
                "and revenue, and any efficiency opportunities.\n\n"
                "Use ONLY the numbers provided above. Do NOT calculate any new numbers."
            ),
        ))

    # Executive summary — uses ALL available metrics
    all_metrics_json = json.dumps(
        {k: v for k, v in metrics.items() if k != "period"},
        indent=2,
    )

    section_calls.append((
        "executive_summary",
        EXECUTIVE_PROMPT.format(
            start_date=start_date,
            end_date=end_date,
            metrics_json=all_metrics_json,
        ),
    ))

    # Recommendations
    section_calls.append((
        "recommendations",
        RECOMMENDATIONS_PROMPT.format(
            start_date=start_date,
            end_date=end_date,
            metrics_json=all_metrics_json,
        ),
    ))

    # Risks & flags
    section_calls.append((
        "risks_and_flags",
        RISKS_PROMPT.format(
            start_date=start_date,
            end_date=end_date,
            metrics_json=all_metrics_json,
        ),
    ))

    # Instantiate Gemini LLM
    llm = ChatGoogleGenerativeAI(
        model=settings.GEMINI_MODEL,
        google_api_key=settings.GEMINI_API_KEY,
        temperature=settings.GEMINI_TEMPERATURE,
    )

    for key, prompt in section_calls:
        commentary[key] = await _call_gemini(llm, prompt, key)
        # Small delay between calls to respect rate limits
        await asyncio.sleep(0.5)

    return {"llm_commentary": commentary}


async def _call_gemini(
    llm: ChatGoogleGenerativeAI,
    user_prompt: str,
    section_name: str,
    *,
    max_retries: int = 2,
) -> str:
    """Call Gemini with retry and graceful degradation.

    Returns the LLM response text, or a fallback string on failure.
    """
    messages = [
        SystemMessage(content=SYSTEM_PROMPT),
        HumanMessage(content=user_prompt),
    ]

    for attempt in range(max_retries):
        try:
            response = await asyncio.wait_for(
                llm.ainvoke(messages),
                timeout=60.0,
            )
            result = response.content.strip() if isinstance(response.content, str) else ""
            if result:
                logger.info("Gemini generated %d chars for section '%s'.", len(result), section_name)
                return result
            logger.warning("Gemini returned empty response for '%s'.", section_name)
            return _FALLBACK_TEXT

        except asyncio.TimeoutError:
            logger.warning(
                "Gemini timeout for '%s' (attempt %d/%d).",
                section_name, attempt + 1, max_retries,
            )
        except Exception:
            logger.exception("Gemini error for section '%s' (attempt %d/%d).", section_name, attempt + 1, max_retries)
            if attempt < max_retries - 1:
                wait = 2 ** (attempt + 1)
                logger.info("Retrying in %ds...", wait)
                await asyncio.sleep(wait)
            else:
                break

    logger.error("Gemini failed after %d attempts for '%s'. Using fallback.", max_retries, section_name)
    return _FALLBACK_TEXT
