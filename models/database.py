"""
SQLAlchemy database models for persistent job storage.

v3.0: Added user_id for user-scoped jobs, processing_time for metrics,
      and retry_count for fault tolerance tracking.
"""

import json
from datetime import datetime, timezone
from sqlalchemy import Column, String, Float, Integer, Text, DateTime
from database.connection import Base


class JobRecord(Base):
    """Persistent job record — survives server restarts."""

    __tablename__ = "jobs"

    job_id = Column(String(36), primary_key=True, index=True)
    status = Column(String(20), default="processing", index=True)  # processing | completed | failed
    title = Column(String(255), nullable=True) # Human-friendly name

    # User ownership (nullable for backward compatibility)
    user_id = Column(String(36), nullable=True, index=True)

    # Transcript data
    transcript = Column(Text, nullable=True)
    confidence_score = Column(Float, nullable=True)
    domain = Column(String(50), nullable=True)
    duration_seconds = Column(Float, nullable=True)
    word_count = Column(Integer, nullable=True)

    # Structured output (stored as JSON string)
    structured_data_json = Column(Text, nullable=True)

    # Error info
    error = Column(Text, nullable=True)

    # Performance tracking
    processing_time = Column(Float, nullable=True)  # Total pipeline time in seconds
    retry_count = Column(Integer, default=0)         # Number of retries before success/failure



    # Timestamps
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))
    completed_at = Column(DateTime, nullable=True)

    @property
    def structured_data(self) -> dict | None:
        """Deserialize structured data from JSON."""
        if self.structured_data_json:
            return json.loads(self.structured_data_json)
        return None

    @structured_data.setter
    def structured_data(self, value):
        """Serialize structured data to JSON for storage."""
        if value is not None:
            if hasattr(value, "model_dump"):
                self.structured_data_json = json.dumps(value.model_dump())
            elif hasattr(value, "dict"):
                self.structured_data_json = json.dumps(value.dict())
            elif isinstance(value, dict):
                self.structured_data_json = json.dumps(value)
            else:
                self.structured_data_json = json.dumps(value)
        else:
            self.structured_data_json = None

    @property
    def friendly_title(self) -> str:
        """Get a human-readable title for the meeting."""
        if self.title:
            return self.title
        if self.transcript:
            # Try to get first few words
            parts = self.transcript.split()[:5]
            if parts:
                return " ".join(parts).title() + "..."
        return f"Meeting {self.job_id[:8]}"

    def to_response_dict(self) -> dict:
        """Convert to API response format."""
        return {
            "job_id": self.job_id,
            "title": self.friendly_title,
            "status": self.status,
            "transcript": self.transcript,
            "confidence_score": self.confidence_score,
            "domain": self.domain,
            "duration_seconds": self.duration_seconds,
            "word_count": self.word_count,
            "structured_data": self.structured_data,
            "error": self.error,
            "processing_time": self.processing_time,
            "user_id": self.user_id,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "completed_at": self.completed_at.isoformat() if self.completed_at else None,
        }
