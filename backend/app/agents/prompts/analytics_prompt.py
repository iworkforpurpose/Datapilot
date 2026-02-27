"""Web analytics analysis prompt template."""

ANALYTICS_PROMPT = """Analyze the following web analytics metrics for the period {start_date} to {end_date}.

Metrics (JSON):
{metrics_json}

Write a 2-3 paragraph analysis covering:
1. Traffic volume and user acquisition: sessions, users, new user rate.
2. Engagement quality: bounce rate, session duration, pages per session.
3. Conversion performance and revenue contribution.
4. Traffic source and device insights with specific highlights.

Use ONLY the numbers provided above. Do NOT calculate any new numbers."""
