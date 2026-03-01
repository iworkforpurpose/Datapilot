"""ReportCompilationNode — generates the actual PDF report file.

Takes computed metrics and LLM commentary, outputs a robust multi-page PDF formatted cleanly,
then saves the output backward-compatible to disk so delivery processes natively pick it up.
"""

from __future__ import annotations

import logging
import re
import textwrap
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from fpdf import FPDF

from app.agents.state import DataPilotState, ProviderStatus

logger = logging.getLogger(__name__)

_OUTPUT_DIR = Path("/tmp/datapilot_reports")


class DataPilotPDF(FPDF):
    def header(self):
        # Fallback to standard Helvetica which comes shipped to all PDF viewers.
        self.set_font("helvetica", "B", 14)
        self.set_text_color(102, 126, 234)
        self.cell(0, 10, "DataPilot Executive Report", border=0, align="R")
        self.ln(15)

    def footer(self):
        self.set_y(-15)
        self.set_font("helvetica", "I", 8)
        self.set_text_color(128, 128, 128)
        self.cell(0, 10, f"Page {self.page_no()}", align="C")


def report_compilation_node(state: DataPilotState) -> dict[str, Any]:
    """Compile the PDF report from metrics + commentary and save to disk.

    Returns ``{"report_payload": {...}, "report_file_path": "..."}``
    """
    print("📄 Compiling PDF report...")
    metrics = state.get("computed_metrics", {})
    commentary = state.get("llm_commentary", {})
    provider_results = state.get("provider_results", {})
    period = metrics.get("period", {})
    workspace_id = state["workspace_id"]

    providers_used: list[str] = []
    providers_skipped: list[str] = []
    for provider, result in provider_results.items():
        if result["status"] == ProviderStatus.CONNECTED:
            providers_used.append(provider)
        else:
            providers_skipped.append(provider)

    # ── Load PDF Engine ────────────────────────────────────────────────────────
    pdf = DataPilotPDF()
    pdf.set_margins(15, 15, 15)
    pdf.set_auto_page_break(auto=True, margin=15)
    pdf.add_page()
    pdf.set_font("helvetica", size=11)

    slide_data: list[dict[str, Any]] = []
    sections: list[str] = []

    # ── 1. Title Section ─────────────────────────────────────
    start = period.get('start', '')
    end = period.get('end', '')
    sections.append(f"# DataPilot Report\n\n**Period:** {start} to {end}\n\n**Data Sources:** {', '.join(providers_used).title()}")
    slide_data.append({"type": "title", "title": "DataPilot Report"})

    # ── 2. Executive Summary ──────────────────────
    exec_metrics = _build_executive_key_metrics(metrics)
    exec_commentary = commentary.get("executive_summary", "")
    sections.append(f"## Executive Summary\n\n" + _format_exec_body(exec_metrics, exec_commentary))
    slide_data.append({"type": "executive_summary", "title": "Executive Summary"})

    # ── 3. Commerce Section ────────────────────────────
    commerce = metrics.get("commerce")
    if commerce is not None:
        sections.append(f"## Commerce Performance\n\n" + _format_commerce_body(commerce, commentary.get("commerce_analysis", "")))
        slide_data.append({"type": "commerce", "title": "Commerce Performance"})

    # ── 4. Advertising Section ────────────────────────
    advertising = metrics.get("advertising")
    if advertising is not None:
        sections.append(f"## Advertising Performance\n\n" + _format_advertising_body(advertising, commentary.get("advertising_performance", "")))
        slide_data.append({"type": "advertising", "title": "Advertising Performance"})

    # ── 5. Web Analytics Section ───────────────────────────
    web = metrics.get("web_analytics")
    if web is not None:
        sections.append(f"## Web Traffic & Analytics\n\n" + _format_web_analytics_body(web, commentary.get("web_traffic_analysis", "")))
        slide_data.append({"type": "web_traffic", "title": "Web Traffic & Analytics"})

    # ── 6. Cross-Channel Insights ─────────────────────────────
    cross_channel = metrics.get("cross_channel")
    cross_commentary = commentary.get("cross_channel_insights", "")
    if cross_channel is not None and cross_commentary:
        sections.append(f"## Cross-Channel Insights\n\n" + _format_cross_channel_body(cross_channel, cross_commentary))
        slide_data.append({"type": "cross_channel", "title": "Cross-Channel Insights"})

    # ── 7. Recommendations & Risks ──────────────────────────────────
    recs = commentary.get("recommendations", "")
    risks = commentary.get("risks_and_flags", "")
    recs_body = ""
    if recs:
        recs_body += f"{recs}\n\n"
    if risks:
        recs_body += f"### ! Risks & Flags\n{risks}"
    recs_body = recs_body.strip() or "No recommendations generated."
    sections.append(f"## Recommendations & Risks\n\n{recs_body}")
    slide_data.append({"type": "recommendations", "title": "Recommendations & Risks"})

    # ── Render all markdown sections to PDF ───────────────────────
    for content in sections:
        content = _normalize_unicode(content)
        # Parse text line by line to guarantee perfect text flow
        for line in content.split("\n"):
            line = line.strip()
            if not line:
                pdf.ln(4)
                continue
            
            # Simple Markdown parsing natively with FPDF multi_cell, using textwrap to strictly enforce line lengths
            if line.startswith("### "):
                pdf.set_font("helvetica", "B", 12)
                wrapped = textwrap.wrap(_sanitize_fpdf_text(line[4:]), width=85, break_long_words=True)
                for w in wrapped:
                    pdf.cell(0, 8, w, ln=True)
                pdf.set_font("helvetica", "", 11)
            elif line.startswith("## "):
                pdf.set_font("helvetica", "B", 14)
                wrapped = textwrap.wrap(_sanitize_fpdf_text(line[3:]), width=85, break_long_words=True)
                for w in wrapped:
                    pdf.cell(0, 10, w, ln=True)
                pdf.set_font("helvetica", "", 11)
            elif line.startswith("# "):
                pdf.set_font("helvetica", "B", 16)
                wrapped = textwrap.wrap(_sanitize_fpdf_text(line[2:]), width=85, break_long_words=True)
                for w in wrapped:
                    pdf.cell(0, 12, w, ln=True)
                pdf.set_font("helvetica", "", 11)
            elif line.startswith("- ") or line.startswith("* ") and len(line) > 2:
                old_x = pdf.get_x()
                pdf.set_x(old_x + 5)
                clean_line = _sanitize_fpdf_text(line[2:])
                wrapped = textwrap.wrap("- " + clean_line, width=80, break_long_words=True) # Slightly narrower for indent
                for w in wrapped:
                    pdf.cell(0, 6, w, ln=True)
                    pdf.set_x(old_x + 5) # Maintain indent on wrapped bullet lines
                pdf.set_x(old_x)
            else:
                clean_line = _sanitize_fpdf_text(line)
                if not clean_line:
                    continue
                pdf.set_font("helvetica", "", 11)
                wrapped = textwrap.wrap(clean_line, width=85, break_long_words=True)
                for w in wrapped:
                    pdf.cell(0, 6, w, ln=True)
        
        pdf.ln(10)

    # ── Save to disk ─────────────────────────────────────────────────────────
    _OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    filename = f"{workspace_id}_{timestamp}.pdf"
    output_path = _OUTPUT_DIR / filename
    pdf.output(str(output_path))
    logger.info("PDF saved to %s", output_path)

    # Re-number purely logical "slides" for downstream references (email counts, etc.)
    for idx, sd in enumerate(slide_data, start=1):
        sd["slide_number"] = idx

    report_payload: dict[str, Any] = {
        "workspace_id": workspace_id,
        "period": period,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "slides": slide_data,
        "metadata": {
            "providers_used": providers_used,
            "providers_skipped": providers_skipped,
            "total_slides": len(slide_data),  # Keeps legacy compat with "pages"
            "data_freshness": datetime.now(timezone.utc).isoformat(),
            "file_path": str(output_path),
        },
    }

    return {
        "report_payload": report_payload,
        "report_file_path": str(output_path),
    }


# ═════════════════════════════════════════════════════════════════════════════
# Body formatters — convert metrics dicts into readable markdown text
# ═════════════════════════════════════════════════════════════════════════════

def _fmt_currency(value: float | int) -> str:
    return f"${value:,.2f}"

def _build_executive_key_metrics(metrics: dict[str, Any]) -> list[dict[str, str]]:
    res: list[dict[str, str]] = []
    commerce = metrics.get("commerce")
    if commerce:
        res.append({"label": "Total Revenue", "value": _fmt_currency(commerce.get("total_revenue", 0))})
    ads = metrics.get("advertising")
    if ads:
        res.append({"label": "Ad Spend", "value": _fmt_currency(ads.get("total_spend", 0))})
        res.append({"label": "Blended ROAS", "value": f"{ads.get('blended_roas', 0)}x"})
    web_metrics = metrics.get("web_analytics")
    if web_metrics:
        res.append({"label": "Total Traffic", "value": str(web_metrics.get("total_sessions", 0))})
        res.append({"label": "Bounce Rate", "value": f"{web_metrics.get('bounce_rate', 0)}%"})
    return res

def _format_exec_body(key_metrics: list[dict[str, str]], commentary: str) -> str:
    lines: list[str] = []
    if key_metrics:
        lines.append("### Key Metrics\n")
        for m in key_metrics:
            lines.append(f"- {m['label']}: {m['value']}")
        lines.append("")
    if commentary:
        lines.append(commentary)
    return "\n".join(lines)

def _format_commerce_body(commerce: dict[str, Any], commentary: str) -> str:
    lines = [
        "### Key Metrics\n",
        f"- Revenue: {_fmt_currency(commerce.get('total_revenue', 0))}",
        f"- Orders: {commerce.get('total_orders', 0):,}",
        f"- AOV: {_fmt_currency(commerce.get('aov', 0))}",
        f"- Refund Rate: {commerce.get('refund_rate', 0)}%",
        f"- Repeat Customer Rate: {commerce.get('repeat_customer_rate', 0)}%",
        f"- Avg Items/Order: {commerce.get('avg_items_per_order', 0)}",
        f"- Discount Rate: {commerce.get('discount_rate', 0)}%",
        f"- Cancellation Rate: {commerce.get('cancellation_rate', 0)}%",
        "\n",
    ]
    top_products = commerce.get("top_products", [])
    if top_products:
        lines.append("### Top Products\n")
        for p in top_products[:5]:
            lines.append(f"- {p.get('title', 'N/A')} - {_fmt_currency(p.get('price', 0))}")
        lines.append("")
    if commentary:
        lines.append("### Analysis\n")
        lines.append(commentary)
    return "\n".join(lines)

def _format_advertising_body(advertising: dict[str, Any], commentary: str) -> str:
    lines = [
        "### Key Metrics\n",
        f"- Total Spend: {_fmt_currency(advertising.get('total_spend', 0))}",
        f"- ROAS: {advertising.get('blended_roas', 0)}x",
        f"- CTR: {advertising.get('overall_ctr', 0)}%",
        f"- CPC: {_fmt_currency(advertising.get('overall_cpc', 0))}",
        f"- CPA: {_fmt_currency(advertising.get('cost_per_acquisition', 0))}",
        f"- Purchases: {advertising.get('total_purchases', 0):,}",
        f"- Purchase Value: {_fmt_currency(advertising.get('total_purchase_value', 0))}",
        "\n",
    ]
    top_campaigns = advertising.get("top_campaigns", [])
    if top_campaigns:
        lines.append("### Top Campaigns\n")
        for c in top_campaigns[:5]:
            lines.append(f"- {c.get('campaign_name', 'N/A')} - {_fmt_currency(c.get('spend', 0))} spend, {c.get('roas', 0)}x ROAS")
        lines.append("")
    if commentary:
        lines.append("### Analysis\n")
        lines.append(commentary)
    return "\n".join(lines)

def _format_web_analytics_body(web: dict[str, Any], commentary: str) -> str:
    lines = [
        "### Key Metrics\n",
        f"- Sessions: {web.get('total_sessions', 0):,}",
        f"- Pageviews: {web.get('total_pageviews', 0):,}",
        f"- Users: {web.get('total_users', 0):,}",
        f"- Bounce Rate: {web.get('bounce_rate', 0)}%",
        "\n",
    ]
    top_channels = web.get("top_channels", [])
    if top_channels:
        lines.append("### Top Acquisition Channels\n")
        for ch in top_channels[:5]:
            lines.append(f"- {ch.get('session_default_channel_group', 'N/A')} - {ch.get('sessions', 0):,} sessions")
        lines.append("")
    if commentary:
        lines.append("### Analysis\n")
        lines.append(commentary)
    return "\n".join(lines)

def _format_cross_channel_body(cross: dict[str, Any], commentary: str) -> str:
    lines = [
        "### Key Metrics\n",
        f"- MER (Marketing Efficiency Ratio): {cross.get('marketing_efficiency_ratio', 0)}x",
        f"- Total Revenue: {_fmt_currency(cross.get('total_revenue', 0))}",
        f"- Total Ad Spend: {_fmt_currency(cross.get('total_ad_spend', 0))}",
        "\n",
    ]
    if commentary:
        lines.append("### Analysis\n")
        lines.append(commentary)
    return "\n".join(lines)

def _normalize_unicode(text: str) -> str:
    """Safely cast Unicode chars to ASCII equivalents for FPDF latin-1 fonts."""
    replacements = {
        "\u2014": "-", "\u2013": "-",
        "\u2018": "'", "\u2019": "'",
        "\u201c": '"', "\u201d": '"',
        "\u2026": "...", "⚠": "!", "\u200b": ""
    }
    for s, r in replacements.items():
        text = text.replace(s, r)
    return text.encode('latin-1', 'replace').decode('latin-1')

def _sanitize_fpdf_text(text: str) -> str:
    """Strip unpredictable markdown chars, break long words, and force encoding."""
    # Strip markdown asterisks and hashes
    text = text.replace("**", "").replace("__", "").replace("*", "").replace("#", "")
    # Evaporate horizontal dividers
    text = re.sub(r'[-_=]{3,}', '', text).strip()
    # Break huge continuous words (e.g. URLs) that exceed 50 characters so they wrap safely
    text = re.sub(r'(\S{50})', r'\1 ', text)
    # Force pure latin-1 ascii equivalents right before rendering so FPDF doesn't choke
    return text.encode('latin-1', 'replace').decode('latin-1')

