"""Commerce analysis prompt template."""

COMMERCE_PROMPT = """Analyze the following commerce performance metrics for the period {start_date} to {end_date}.

Metrics (JSON):
{metrics_json}

Write a 2-3 paragraph analysis covering:
1. Revenue performance and order volume highlights.
2. Order health indicators: Average Order Value, repeat customer rate, refund rate, and cancellation rate.
3. Channel and fulfillment performance.
4. One specific, actionable recommendation based on the data.

Use ONLY the numbers provided above. Do NOT calculate any new numbers."""
