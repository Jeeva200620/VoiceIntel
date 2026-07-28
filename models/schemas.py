"""
Pydantic schemas for API request/response validation.
These define the structured output format from LLM analysis.
"""

from pydantic import BaseModel, Field
from typing import List, Optional, Literal


# ─── Live Meeting Schemas ───────────────────────────────────────

class LiveMeetingActionItem(BaseModel):
    task: str
    assigned_to: str
    deadline: str


class LiveMeetingSummary(BaseModel):
    summary_update: str
    key_points: List[str]
    decisions_detected: List[str]
    action_items: List[LiveMeetingActionItem]


# ─── Speaker Analysis Schemas ───────────────────────────────────

class SpeakerPerformance(BaseModel):
    speaker_id: str
    key_contributions: List[str]


class SpeakerActionItem(BaseModel):
    task: str
    assigned_to: str
    deadline: str
    priority: Literal["high", "medium", "low"]


class SpeakerAnalysis(BaseModel):
    speakers: List[SpeakerPerformance]
    action_items: List[SpeakerActionItem]
    decisions: List[str]
    discussion_topics: List[str]


# ─── Core Analysis Schemas ──────────────────────────────────────

class ActionItem(BaseModel):
    task: str
    assignee: Optional[str] = None
    deadline: Optional[str] = None
    priority: Optional[Literal["high", "medium", "low"]] = "medium"
    status: Optional[str] = "pending"


class Event(BaseModel):
    title: str
    date: Optional[str] = None
    time: Optional[str] = None
    location: Optional[str] = None
    attendees: Optional[List[str]] = []


class Deadline(BaseModel):
    description: str
    due_date: Optional[str] = None
    responsible_person: Optional[str] = None
    priority: Optional[Literal["high", "medium", "low"]] = "medium"


class StructuredOutput(BaseModel):
    """Rich structured output from transcript analysis."""
    executive_summary: Optional[str] = Field(default=None, description="1-2 sentence executive briefing")
    key_points: List[str] = Field(default=[], description="All important points discussed")
    deadlines: List[Deadline] = Field(default=[], description="All deadlines mentioned")
    action_items: List[ActionItem] = Field(default=[], description="Tasks assigned during the audio")
    events: List[Event] = Field(default=[], description="Meetings, events, appointments mentioned")
    meeting_type: Optional[str] = Field(default="discussion", description="Type: discussion, decision, brainstorming, etc.")
    total_actions: int = Field(default=0, description="Total count of action items extracted")
    decisions_detected: bool = Field(default=False, description="Whether any clear decisions were made")


# ─── API Response Schemas ───────────────────────────────────────

class JobResponse(BaseModel):
    job_id: str
    status: Literal["processing", "completed", "failed"]
    transcript: Optional[str] = None
    confidence_score: Optional[float] = None
    domain: Optional[str] = None
    duration_seconds: Optional[float] = None
    word_count: Optional[int] = None
    structured_data: Optional[dict] = None
    error: Optional[str] = None
    created_at: Optional[str] = None
    completed_at: Optional[str] = None


class JobListItem(BaseModel):
    """Lightweight job item for listing."""
    job_id: str
    status: str
    domain: Optional[str] = None
    created_at: Optional[str] = None


class HealthResponse(BaseModel):
    """Health check response."""
    status: str = "healthy"
    version: str
    uptime_seconds: float
