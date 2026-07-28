"""
Security utilities: API key authentication and rate limiting.
"""

from fastapi import Request, HTTPException, Depends
from fastapi.security import APIKeyHeader
from core.config import settings
from core.logging_config import get_logger

logger = get_logger("security")

# API Key header scheme
api_key_header = APIKeyHeader(name="X-API-Key", auto_error=False)


async def verify_api_key(api_key: str = Depends(api_key_header)):
    """
    Verify API key if one is configured.
    If no API_KEY is set in .env, all requests are allowed (open mode).
    """
    if not settings.API_KEY:
        # No API key configured — open access
        return None

    if not api_key or api_key != settings.API_KEY:
        logger.warning("Unauthorized API request attempted.")
        raise HTTPException(status_code=401, detail="Invalid or missing API key")

    return api_key
