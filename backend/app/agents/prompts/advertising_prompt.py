"""Advertising analysis prompt template."""

ADVERTISING_PROMPT = """Analyze the following advertising performance metrics for the period {start_date} to {end_date}.

Metrics (JSON):
{metrics_json}

Write a 2-3 paragraph analysis covering:
1. Overall ad spend efficiency: ROAS, CPC, CTR, and cost per acquisition.
2. Top-performing and underperforming campaigns with specific callouts.
3. Budget allocation insights across objectives.
4. One specific, actionable recommendation to improve ad performance.

Use ONLY the numbers provided above. Do NOT calculate any new numbers."""
