"""
JWT Authentication service for VoiceIntel.

Provides:
  - Password hashing (bcrypt)
  - JWT token creation / verification
  - FastAPI dependency for protected endpoints
"""

from datetime import datetime, timedelta, timezone
from typing import Optional

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials, APIKeyHeader
from jose import JWTError, jwt
from passlib.context import CryptContext

from core.config import settings
from core.logging_config import get_logger

logger = get_logger("auth")

import bcrypt
if not hasattr(bcrypt, "__about__"):
    class _BcryptAbout:
        __version__ = getattr(bcrypt, "__version__", "4.0.0")
    bcrypt.__about__ = _BcryptAbout()

# Password hashing
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

# Bearer token scheme
bearer_scheme = HTTPBearer(auto_error=False)


def hash_password(password: str) -> str:
    """Hash a plaintext password."""
    return pwd_context.hash(password)


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """Verify a plaintext password against its hash."""
    return pwd_context.verify(plain_password, hashed_password)


def create_access_token(user_id: str, username: str, expires_delta: Optional[timedelta] = None) -> str:
    """Create a JWT access token.

    Args:
        user_id: The user's unique identifier
        username: The user's username (included in token payload)
        expires_delta: Optional custom expiry duration

    Returns:
        Encoded JWT string
    """
    if expires_delta is None:
        expires_delta = timedelta(hours=settings.JWT_EXPIRY_HOURS)

    payload = {
        "sub": user_id,
        "username": username,
        "exp": datetime.now(timezone.utc) + expires_delta,
        "iat": datetime.now(timezone.utc),
    }
    return jwt.encode(payload, settings.JWT_SECRET, algorithm=settings.JWT_ALGORITHM)


def verify_token(token: str) -> dict:
    """Verify and decode a JWT token.

    Returns:
        Token payload dict with 'sub' (user_id) and 'username'

    Raises:
        HTTPException 401 if token is invalid or expired
    """
    try:
        payload = jwt.decode(token, settings.JWT_SECRET, algorithms=[settings.JWT_ALGORITHM])
        user_id = payload.get("sub")
        if user_id is None:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid token: missing user ID",
            )
        return payload
    except JWTError as e:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=f"Invalid or expired token: {e}",
        )


async def get_current_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(bearer_scheme),
) -> Optional[dict]:
    """FastAPI dependency: extract and verify the current user from JWT.

    Returns None if no token is provided (allows both authenticated and
    unauthenticated access). Use `require_auth` for strictly protected endpoints.
    """
    if credentials is None:
        return None

    return verify_token(credentials.credentials)


# API Key header scheme (for admin/webhook endpoints)
api_key_header = APIKeyHeader(name="X-API-Key", auto_error=False)


async def verify_api_key(api_key: str = Depends(api_key_header)):
    """Verify API key if one is configured; open mode when API_KEY is empty."""
    if not settings.API_KEY:
        return None
    if not api_key or api_key != settings.API_KEY:
        logger.warning("Unauthorized API request attempted.")
        raise HTTPException(status_code=401, detail="Invalid or missing API key")
    return api_key


async def require_auth(
    credentials: HTTPAuthorizationCredentials = Depends(bearer_scheme),
) -> dict:
    """FastAPI dependency: require a valid JWT token.

    Raises HTTPException 401 if no token or invalid token.
    """
    if credentials is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return verify_token(credentials.credentials)


# API Key header scheme (for admin/webhook endpoints)
api_key_header = APIKeyHeader(name="X-API-Key", auto_error=False)


async def verify_api_key(api_key: str = Depends(api_key_header)):
    """Verify API key if one is configured; open mode when API_KEY is empty."""
    if not settings.API_KEY:
        return None
    if not api_key or api_key != settings.API_KEY:
        logger.warning("Unauthorized API request attempted.")
        raise HTTPException(status_code=401, detail="Invalid or missing API key")
    return api_key
