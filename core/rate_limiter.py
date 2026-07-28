"""
Rate limiting for FastAPI endpoints using slowapi.

Protects critical endpoints from abuse natively in-memory:
  - /upload:   10 requests/minute
  - /ask-ai:   20 requests/minute
  - Default:   60 requests/minute
"""

from slowapi import Limiter
from slowapi.util import get_remote_address
from core.config import settings

limiter = Limiter(
    key_func=get_remote_address,
    default_limits=[settings.RATE_LIMIT],
    strategy="fixed-window",
)
