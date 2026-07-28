"""
Unit tests for Email summary notification & Google Calendar link generation.
"""

from services.email_service import send_summary_email
from services.calendar_service import generate_google_calendar_link, schedule_action_item_events


def test_google_calendar_link_generation():
    title = "Complete backend testing"
    link = generate_google_calendar_link(title, description="Unit test task")

    assert "calendar.google.com/calendar/render" in link
    assert "Complete+backend+testing" in link or "Complete%20backend%20testing" in link


def test_schedule_action_item_events():
    action_items = [
        "Deploy FastAPI backend to production",
        "Configure Resend API key"
    ]
    events = schedule_action_item_events("job_test_123", action_items)

    assert len(events) == 2
    assert events[0]["task_index"] == 1
    assert "calendar_url" in events[0]
    assert "calendar.google.com" in events[0]["calendar_url"]


def test_email_summary_generation():
    structured_data = {
        "summary": "Discussed production launch roadmap.",
        "key_points": ["Backend fully tested", "Zero Docker needed"],
        "action_items": ["Deploy on Vercel and Render"],
        "sentiment": "Positive"
    }

    # Should run and return True (either via Resend or log fallback)
    success = send_summary_email(
        to_email="testuser@example.com",
        job_id="job_test_456",
        domain="engineering",
        structured_data=structured_data
    )
    assert success is True
