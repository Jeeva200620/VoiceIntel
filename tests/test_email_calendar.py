"""
Unit tests for Email summary notification service.
"""

from services.email_service import send_summary_email


def test_email_summary_generation():
    structured_data = {
        "summary": "Discussed production launch roadmap.",
        "key_points": ["Backend fully tested", "Zero Docker needed"],
        "action_items": ["Deploy on Vercel and Render"],
        "sentiment": "Positive",
    }

    # Should run and return True (either via Resend or log fallback)
    success = send_summary_email(
        to_email="testuser@example.com",
        job_id="job_test_456",
        domain="engineering",
        structured_data=structured_data,
    )
    assert success is True
