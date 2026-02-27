"""Executive summary and recommendations prompt templates."""

EXECUTIVE_PROMPT = """You are writing the executive summary slide for a boardroom-quality report
covering the period {start_date} to {end_date}.

The following sections of metrics are available:
{metrics_json}

Write a single, compelling paragraph (4-6 sentences) that synthesizes the
most important takeaways across ALL available data sources. Focus on the
headline numbers and their business implications. This is the first slide
the executive sees — make it count.

Use ONLY the numbers provided above. Do NOT calculate any new numbers."""

RECOMMENDATIONS_PROMPT = """Based on the following computed metrics for the period {start_date} to {end_date}:

{metrics_json}

Generate exactly 3-5 specific, actionable recommendations. Each recommendation must:
1. Reference a specific metric from the data above.
2. Explain why the current value is noteworthy.
3. Suggest a concrete next step.

Format each recommendation as a numbered item (1-2 sentences each).

Use ONLY the numbers provided above. Do NOT calculate any new numbers."""

RISKS_PROMPT = """Based on the following computed metrics for the period {start_date} to {end_date}:

{metrics_json}

Identify 2-4 risks or warning flags in this data. For each risk:
1. State the metric and its current value.
2. Explain why it is concerning (use industry benchmarks if applicable).
3. Suggest a mitigation action.

Format each risk as a numbered item (1-2 sentences each).

Use ONLY the numbers provided above. Do NOT calculate any new numbers."""
