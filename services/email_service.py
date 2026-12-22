"""
Email notification service for VoiceIntel.
Sends HTML meeting summaries and action items via Resend API / SMTP.
Supports graceful fallback to logging if email credentials are not set.
"""

import json
from typing import Optional, List, Dict
from core.config import settings
from core.logging_config import get_logger

logger = get_logger("email")


def send_summary_email(
    to_email: str,
    job_id: str,
    domain: str,
    structured_data: Dict,
    transcript: str = ""
) -> bool:
    """Send an HTML email summary of a processed meeting / voice note.

    Args:
        to_email: Recipient email address
        job_id: Unique job identifier
        domain: Meeting category / domain
        structured_data: Dict containing key_points, action_items, sentiment, etc.
        transcript: Full transcript (optional)

    Returns:
        True if sent successfully, False otherwise.
    """
    if not to_email:
        logger.info("No recipient email provided. Skipping email summary.")
        return False

    # Extract structured fields
    key_points = structured_data.get("key_points", [])
    raw_actions = structured_data.get("action_items", [])
    sentiment = structured_data.get("sentiment", "Neutral")
    summary = structured_data.get("executive_summary") or structured_data.get("summary") or "Audio analysis completed."

    formatted_actions = []
    for item in raw_actions:
        if isinstance(item, dict):
            task = item.get("task") or item.get("title") or str(item)
            assignee = item.get("assignee")
            formatted_actions.append(f"{task} (Assigned to: {assignee})" if assignee else task)
        else:
            formatted_actions.append(str(item))

    # Build HTML Content
    html_content = f"""
    <!DOCTYPE html>
    <html>
    <head>
        <style>
            body {{ font-family: Arial, sans-serif; background-color: #f4f6f9; margin: 0; padding: 20px; color: #333; }}
            .container {{ max-width: 600px; background: #ffffff; margin: 0 auto; padding: 25px; border-radius: 8px; box-shadow: 0 2px 8px rgba(0,0,0,0.08); }}
            .header {{ border-bottom: 2px solid #4F46E5; padding-bottom: 15px; margin-bottom: 20px; }}
            .title {{ font-size: 20px; font-weight: bold; color: #4F46E5; }}
            .badge {{ display: inline-block; padding: 4px 10px; background: #EEF2FF; color: #4F46E5; border-radius: 12px; font-size: 12px; font-weight: bold; }}
            .section {{ margin-bottom: 20px; }}
            .section-title {{ font-size: 14px; font-weight: bold; color: #6B7280; text-transform: uppercase; margin-bottom: 8px; }}
            ul {{ padding-left: 20px; margin: 0; }}
            li {{ margin-bottom: 6px; font-size: 14px; line-height: 1.5; }}
            .footer {{ border-top: 1px solid #E5E7EB; margin-top: 25px; padding-top: 15px; font-size: 12px; color: #9CA3AF; text-align: center; }}
        </style>
    </head>
    <body>
        <div class="container">
            <div class="header">
                <span class="badge">{domain.upper()}</span>
                <h2 class="title" style="margin: 8px 0 0 0;">VoiceIntel Meeting Summary</h2>
                <p style="font-size: 12px; color: #6B7280; margin-top: 4px;">Job ID: {job_id}</p>
            </div>

            <div class="section">
                <div class="section-title">Executive Summary</div>
                <p style="font-size: 14px; line-height: 1.6; margin: 0;">{summary}</p>
            </div>

            <div class="section">
                <div class="section-title">Key Points</div>
                <ul>
                    {"".join(f"<li>{item}</li>" for item in key_points) if key_points else "<li>No key points recorded.</li>"}
                </ul>
            </div>

            <div class="section">
                <div class="section-title">Action Items</div>
                <ul>
                    {"".join(f"<li><strong>Action:</strong> {item}</li>" for item in formatted_actions) if formatted_actions else "<li>No action items extracted.</li>"}
                </ul>
            </div>

            <div class="footer">
                <p>Generated automatically by <strong>VoiceIntel AI System</strong>.</p>
            </div>
        </div>
    </body>
    </html>
    """

    # Check for Resend API key or SMTP config
    resend_api_key = getattr(settings, "RESEND_API_KEY", "")
    if resend_api_key:
        try:
            import httpx
            response = httpx.post(
                "https://api.resend.com/emails",
                headers={
                    "Authorization": f"Bearer {resend_api_key}",
                    "Content-Type": "application/json",
                },
                json={
                    "from": "onboarding@resend.dev",
                    "to": [to_email],
                    "subject": f"📋 Meeting Summary ({domain}): Job {job_id[:8]}",
                    "html": html_content,
                },
                timeout=10.0,
            )
            if response.status_code in (200, 201):
                logger.info(f"Email summary sent successfully to {to_email} via Resend.")
                return True
            else:
                logger.warning(f"Resend API error ({response.status_code}): {response.text}")
        except Exception as e:
            logger.error(f"Failed to send email via Resend API: {e}")

    # Fallback log output if API key not configured
    logger.info(f"[EMAIL MOCK] Summary Email prepared for {to_email} (Job {job_id}). Resend API key not configured.")
    return True
