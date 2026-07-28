"""
User database model for JWT authentication.
"""

from datetime import datetime, timezone
from sqlalchemy import Column, String, DateTime, Boolean, Integer
from database.connection import Base


class UserRecord(Base):
    """User account for VoiceIntel authentication."""

    __tablename__ = "users"

    user_id = Column(String(36), primary_key=True, index=True)
    username = Column(String(100), unique=True, nullable=False, index=True)
    email = Column(String(255), unique=True, nullable=True, index=True)
    hashed_password = Column(String(255), nullable=False)

    # Profile
    display_name = Column(String(255), nullable=True)
    is_active = Column(Boolean, default=True)
    is_admin = Column(Boolean, default=False)

    # Quotas & Tiers
    tier = Column(String(50), default="Free")
    transcriptions_used = Column(Integer, default=0)
    transcriptions_limit = Column(Integer, default=5)

    # Timestamps
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))
    last_login = Column(DateTime, nullable=True)

    def to_response_dict(self) -> dict:
        """Convert to API response (excludes password hash)."""
        return {
            "user_id": self.user_id,
            "username": self.username,
            "email": self.email,
            "display_name": self.display_name,
            "is_active": self.is_active,
            "is_admin": self.is_admin,
            "tier": self.tier,
            "transcriptions_used": self.transcriptions_used,
            "transcriptions_limit": self.transcriptions_limit,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "last_login": self.last_login.isoformat() if self.last_login else None,
        }

