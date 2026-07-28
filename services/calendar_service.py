"""
Google Calendar Service for VoiceIntel.
Parses action items and creates Google Calendar events / shareable Google Calendar links.
"""

import urllib.parse
from datetime import datetime, timedelta, timezone
from typing import List, Dict, Optional
from core.logging_config import get_logger

logger = get_logger("calendar")


def generate_google_calendar_link(title: str, description: str = "", duration_hours: int = 1) -> str:
    """Generate a 1-click Google Calendar event creation URL.

    Args:
        title: Event title / task summary
        description: Additional details or meeting context
        duration_hours: Event duration in hours

    Returns:
        Google Calendar web template URL
    """
    now = datetime.now(timezone.utc) + timedelta(days=1)
    start_str = now.strftime("%Y%m%dT%H0000Z")
    end_str = (now + timedelta(hours=duration_hours)).strftime("%Y%m%dT%H0000Z")

    params = {
        "action": "TEMPLATE",
        "text": f"📋 {title}",
        "details": f"{description}\n\nCreated automatically by VoiceIntel AI Assistant.",
        "dates": f"{start_str}/{end_str}",
    }
    return f"https://calendar.google.com/calendar/render?{urllib.parse.urlencode(params)}"


def schedule_action_item_events(job_id: str, action_items: List[str]) -> List[Dict]:
    """Process a list of action items and generate calendar event links / records.

    Args:
        job_id: Unique job identifier
        action_items: List of action item strings extracted by LLM

    Returns:
        List of dicts with task, calendar_link, and scheduled_time
    """
    scheduled_events = []
    if not action_items:
        return scheduled_events

    for idx, item in enumerate(action_items):
        title = item if len(item) <= 60 else item[:57] + "..."
        link = generate_google_calendar_link(
            title=title,
            description=f"Action Item from VoiceIntel Job {job_id[:8]}:\n{item}"
        )
        scheduled_events.append({
            "task_index": idx + 1,
            "title": title,
            "action_item": item,
            "calendar_url": link,
        })
        logger.info(f"Generated Google Calendar link for action item: '{title}'")

    return scheduled_events
