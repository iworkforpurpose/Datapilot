"""Reports API — async report generation and email delivery.

POST /api/v1/reports/generate
    Accepts workspace_id and target_email.
    Returns 202 Accepted immediately while dispatching the LangGraph
    pipeline + email delivery as a background task.
"""

from __future__ import annotations

import base64
import logging
from datetime import date, timedelta
from pathlib import Path
from typing import Annotated

import resend
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from pydantic import BaseModel, Field

from app.auth.clerk import require_bearer_token
from app.config import settings

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/v1/reports", tags=["reports"])


# ─────────────────────────── Request / Response Models ───────────────────────


class ReportGenerateRequest(BaseModel):
    workspace_id: str = Field(..., min_length=1, description="Workspace UUID")
    target_email: str = Field(..., description="Email to deliver the report to")
    connected_providers: list[str] = Field(
        default_factory=lambda: ["shopify", "meta_ads", "ga4"],
        description="List of provider keys to include in the report",
    )
    start_date: date | None = Field(
        default=None,
        description="Report period start (defaults to 30 days ago)",
    )
    end_date: date | None = Field(
        default=None,
        description="Report period end (defaults to today)",
    )


class ReportGenerateResponse(BaseModel):
    status: str = "accepted"
    message: str
    workspace_id: str
    target_email: str


# ─────────────────────────── Endpoint ────────────────────────────────────────


@router.post("/generate", response_model=ReportGenerateResponse, status_code=202)
async def generate_report(
    request_data: ReportGenerateRequest,
    background_tasks: BackgroundTasks,
    _token: Annotated[str, Depends(require_bearer_token)],
) -> ReportGenerateResponse:
    """Kick off async report generation and email delivery.

    Returns 202 immediately — the report pipeline runs in the background.
    """
    start = request_data.start_date or (date.today() - timedelta(days=30))
    end = request_data.end_date or date.today()

    background_tasks.add_task(
        _generate_and_deliver,
        workspace_id=request_data.workspace_id,
        target_email=request_data.target_email,
        connected_providers=request_data.connected_providers,
        start_date=start,
        end_date=end,
    )

    return ReportGenerateResponse(
        message=f"Report generation started. It will be delivered to {request_data.target_email}.",
        workspace_id=request_data.workspace_id,
        target_email=request_data.target_email,
    )


# ─────────────────────────── Background Task ─────────────────────────────────


async def _generate_and_deliver(
    *,
    workspace_id: str,
    target_email: str,
    connected_providers: list[str],
    start_date: date,
    end_date: date,
) -> None:
    """Run the full LangGraph pipeline then email the PPTX.

    This runs in a FastAPI BackgroundTask after the 202 response is sent.
    """
    # Import here to avoid circular imports at module level
    from app.agents.graph import run_report

    print(f"🚀 Background task started! workspace={workspace_id} email={target_email}")
    logger.info(
        "Background: starting report for workspace=%s email=%s",
        workspace_id,
        target_email,
    )

    try:
        # ── 1. Execute the LangGraph pipeline ────────────────────────────
        final_state = await run_report(
            workspace_id=workspace_id,
            start_date=start_date,
            end_date=end_date,
            connected_providers=connected_providers,
        )

        report_payload = final_state.get("report_payload", {})
        report_file_path = final_state.get("report_file_path", "")

        # Check for total failure
        if report_payload.get("status") == "failed":
            logger.error("Report generation failed for workspace=%s", workspace_id)
            await _send_failure_email(target_email, workspace_id, report_payload)
            return

        if not report_file_path or not Path(report_file_path).exists():
            logger.error("Report file not found at %s", report_file_path)
            await _send_failure_email(target_email, workspace_id, {
                "errors": [{"message": "Report file was not generated."}],
            })
            return

        # ── 2. Read the PDF file and send via email ────────────────────
        pdf_bytes = Path(report_file_path).read_bytes()
        filename = Path(report_file_path).name

        period = report_payload.get("period", {})
        period_str = f"{period.get('start', '')} to {period.get('end', '')}"
        slide_count = report_payload.get("metadata", {}).get("total_slides", 0)
        providers = report_payload.get("metadata", {}).get("providers_used", [])

        html_body = _build_email_html(
            workspace_id=workspace_id,
            period_str=period_str,
            slide_count=slide_count,
            providers=providers,
        )

        resend.api_key = settings.RESEND_API_KEY

        resend.Emails.send({
            "from": "onboarding@resend.dev",
            "to": [target_email],
            "subject": f"📊 Your DataPilot Report — {period_str}",
            "html": html_body,
            "attachments": [
                {
                    "filename": filename,
                    "content": base64.b64encode(pdf_bytes).decode("utf-8"),
                    "type": "application/pdf",
                },
            ],
        })

        print("✅ Email sent successfully!")
        logger.info(
            "Report delivered to %s for workspace=%s (%d slides, %d bytes)",
            target_email,
            workspace_id,
            slide_count,
            len(pdf_bytes),
        )

    except Exception:
        logger.exception("Background report task failed for workspace=%s", workspace_id)


# ─────────────────────────── Email Templates ─────────────────────────────────


def _build_email_html(
    *,
    workspace_id: str,
    period_str: str,
    slide_count: int,
    providers: list[str],
) -> str:
    """Build a clean HTML email body for report delivery."""
    provider_badges = " · ".join(p.replace("_", " ").title() for p in providers)

    return f"""\
<!DOCTYPE html>
<html>
<head>
  <meta charset="utf-8">
  <style>
    body {{ font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif; color: #1a1a2e; margin: 0; padding: 0; background: #f8f9fa; }}
    .container {{ max-width: 600px; margin: 40px auto; background: #fff; border-radius: 12px; overflow: hidden; box-shadow: 0 2px 12px rgba(0,0,0,0.08); }}
    .header {{ background: linear-gradient(135deg, #667eea 0%, #764ba2 100%); padding: 32px 40px; color: #fff; }}
    .header h1 {{ margin: 0 0 8px; font-size: 24px; font-weight: 700; }}
    .header p {{ margin: 0; opacity: 0.9; font-size: 14px; }}
    .body {{ padding: 32px 40px; }}
    .metric {{ display: inline-block; background: #f0f2ff; border-radius: 8px; padding: 12px 20px; margin: 6px 4px; text-align: center; }}
    .metric .value {{ font-size: 20px; font-weight: 700; color: #667eea; }}
    .metric .label {{ font-size: 11px; color: #666; text-transform: uppercase; letter-spacing: 0.5px; }}
    .footer {{ padding: 20px 40px; background: #f8f9fa; font-size: 12px; color: #999; text-align: center; }}
    .badge {{ display: inline-block; background: #e8eaff; color: #667eea; border-radius: 4px; padding: 4px 10px; font-size: 12px; font-weight: 600; margin: 2px; }}
  </style>
</head>
<body>
  <div class="container">
    <div class="header">
      <h1>📊 Your DataPilot Report is Ready</h1>
      <p>{period_str}</p>
    </div>
    <div class="body">
      <p>Hi there,</p>
      <p>Your automated performance report has been generated and is attached to this email as a PDF file.</p>

      <div style="margin: 24px 0;">
        <div class="metric">
          <div class="value">{slide_count}</div>
          <div class="label">Slides</div>
        </div>
        <div class="metric">
          <div class="value">{len(providers)}</div>
          <div class="label">Data Sources</div>
        </div>
      </div>

      <p><strong>Data Sources:</strong> {provider_badges}</p>

      <p style="margin-top: 24px; color: #666; font-size: 13px;">
        The report contains AI-generated commentary powered by Gemini, with all metrics calculated deterministically from your connected data sources.
      </p>
    </div>
    <div class="footer">
      DataPilot — Automated Domain Analyst for Commerce &amp; Ad-tech<br>
      This is an automated report. Do not reply to this email.
    </div>
  </div>
</body>
</html>"""


async def _send_failure_email(
    target_email: str,
    workspace_id: str,
    report_payload: dict,
) -> None:
    """Send a failure notification email when report generation fails."""
    errors = report_payload.get("errors", [])
    error_list = "<br>".join(
        f"• {e.get('provider', 'System')}: {e.get('message', 'Unknown error')}"
        for e in errors
    ) or "An unknown error occurred."

    html = f"""\
<!DOCTYPE html>
<html>
<head><meta charset="utf-8"></head>
<body style="font-family: -apple-system, sans-serif; color: #1a1a2e; padding: 40px;">
  <h2 style="color: #e74c3c;">⚠ Report Generation Failed</h2>
  <p>We were unable to generate your DataPilot report for workspace <code>{workspace_id}</code>.</p>
  <p><strong>Errors:</strong></p>
  <p style="background: #fff3f3; padding: 16px; border-radius: 8px; color: #c0392b;">{error_list}</p>
  <p style="color: #666; font-size: 13px;">Please check your integration connections and try again.</p>
</body>
</html>"""

    try:
        resend.api_key = settings.RESEND_API_KEY
        resend.Emails.send({
            "from": "onboarding@resend.dev",
            "to": [target_email],
            "subject": "⚠ DataPilot Report — Generation Failed",
            "html": html,
        })
    except Exception:
        logger.exception("Failed to send failure notification email to %s", target_email)
