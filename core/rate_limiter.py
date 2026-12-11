"""
Rate limiting for FastAPI endpoints using slowapi.

Uses proxy-aware client IP extraction (X-Forwarded-For) so users behind
Render/Vercel reverse proxies each get their own rate-limit bucket.
"""

from fastapi import Request
from slowapi import Limiter
from slowapi.util import get_remote_address
from core.config import settings


def get_client_ip(request: Request) -> str:
    """Extract real client IP behind reverse proxies (Render, Vercel, Cloudflare)."""
    forwarded_for = request.headers.get("x-forwarded-for")
    if forwarded_for:
        first_ip = forwarded_for.split(",")[0].strip()
        if first_ip:
            return first_ip
    real_ip = request.headers.get("x-real-ip")
    if real_ip:
        return real_ip.strip()
    return get_remote_address(request)


limiter = Limiter(
    key_func=get_client_ip,
    default_limits=[settings.RATE_LIMIT],
    strategy="fixed-window",
)
