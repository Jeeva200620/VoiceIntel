"""
Authentication API routes — registration, login, and user management.
"""

import os
import glob
import uuid
from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session
from pydantic import BaseModel, Field
from typing import Optional

from database.connection import get_db
from database import crud
from models.database import JobRecord
from models.user import UserRecord
from core.config import settings
from core.rate_limiter import limiter
from core.security import verify_api_key
from core.auth import (
    hash_password,
    verify_password,
    create_access_token,
    require_auth,
    get_current_user,
)
from core.logging_config import get_logger

logger = get_logger("auth_api")

auth_router = APIRouter(prefix="/auth", tags=["Authentication"])


# ─── Request Schemas ─────────────────────────────────────────

class RegisterRequest(BaseModel):
    username: str = Field(..., min_length=3, max_length=50)
    password: str = Field(..., min_length=6, max_length=128)
    email: Optional[str] = None
    display_name: Optional[str] = None


class LoginRequest(BaseModel):
    username: str
    password: str


# ─── Register ────────────────────────────────────────────────

@auth_router.post("/register")
@limiter.limit("3/minute")
async def register(request: Request, data: RegisterRequest, db: Session = Depends(get_db)):
    """Register a new user account."""
    # Check if username already exists
    existing = db.query(UserRecord).filter(UserRecord.username == data.username).first()
    if existing:
        return JSONResponse(
            status_code=400,
            content={"success": False, "error": "Username already taken"}
        )

    # Check email uniqueness if provided
    if data.email:
        existing_email = db.query(UserRecord).filter(UserRecord.email == data.email).first()
        if existing_email:
            return JSONResponse(
                status_code=400,
                content={"success": False, "error": "Email already registered"}
            )

    user = UserRecord(
        user_id=str(uuid.uuid4()),
        username=data.username,
        email=data.email,
        display_name=data.display_name or data.username,
        hashed_password=hash_password(data.password),
    )
    db.add(user)
    db.commit()
    db.refresh(user)

    # Create token immediately after registration
    token = create_access_token(user.user_id, user.username)

    logger.info(f"User registered: {user.username} ({user.user_id})")

    return {
        "success": True,
        "data": {
            "user": user.to_response_dict(),
            "access_token": token,
            "token_type": "bearer",
        }
    }


# ─── Login ───────────────────────────────────────────────────

@auth_router.post("/login")
@limiter.limit("5/minute")
async def login(request: Request, data: LoginRequest, db: Session = Depends(get_db)):
    """Authenticate and receive a JWT token."""
    user = db.query(UserRecord).filter(UserRecord.username == data.username).first()
    if not user or not verify_password(data.password, user.hashed_password):
        return JSONResponse(
            status_code=401,
            content={"success": False, "error": "Invalid username or password"}
        )

    if not user.is_active:
        return JSONResponse(
            status_code=403,
            content={"success": False, "error": "Account is disabled"}
        )

    # Update last login
    user.last_login = datetime.now(timezone.utc)
    db.commit()

    token = create_access_token(user.user_id, user.username)

    logger.info(f"User logged in: {user.username}")

    return {
        "success": True,
        "data": {
            "user": user.to_response_dict(),
            "access_token": token,
            "token_type": "bearer",
        }
    }


# ─── Current User Profile ───────────────────────────────────

@auth_router.get("/me")
async def get_profile(
    current_user: dict = Depends(require_auth),
    db: Session = Depends(get_db),
):
    """Get the authenticated user's profile."""
    user = db.query(UserRecord).filter(UserRecord.user_id == current_user["sub"]).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    return {"success": True, "data": user.to_response_dict()}


# ─── Upgrade User to Enterprise ──────────────────────────────

@auth_router.post("/upgrade")
async def upgrade_user(
    current_user: dict = Depends(require_auth),
    _api_key: Optional[str] = Depends(verify_api_key),
    db: Session = Depends(get_db),
):
    """Upgrade user tier to Enterprise (requires admin X-API-Key)."""
    if not settings.API_KEY:
        raise HTTPException(
            status_code=403,
            detail="Self-service Enterprise upgrade is disabled. Contact administrator.",
        )
    user = db.query(UserRecord).filter(UserRecord.user_id == current_user["sub"]).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    user.tier = "Enterprise"
    user.transcriptions_limit = 9999
    db.commit()
    db.refresh(user)

    logger.info(f"User upgraded to Enterprise: {user.username}")

    return {"success": True, "data": user.to_response_dict()}


@auth_router.delete("/me")
async def delete_account(
    current_user: dict = Depends(require_auth),
    db: Session = Depends(get_db),
):
    """Right-to-be-forgotten: permanently delete user account and all associated data."""
    user_id = current_user["sub"]
    user = db.query(UserRecord).filter(UserRecord.user_id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    jobs = db.query(JobRecord).filter(JobRecord.user_id == user_id).all()
    from services.rag_service import delete_job_vectors
    for job in jobs:
        delete_job_vectors(job.job_id)
        report_path = os.path.join(settings.UPLOAD_DIR, "reports", f"report_{job.job_id}.txt")
        if os.path.exists(report_path):
            os.remove(report_path)
        for audio_file in glob.glob(os.path.join(settings.UPLOAD_DIR, "audio_summaries", f"{job.job_id}_*.mp3")):
            os.remove(audio_file)
        db.delete(job)

    db.delete(user)
    db.commit()
    logger.info(f"User account and all associated data deleted: {user_id}")
    return {"success": True, "data": {"message": "Account and all associated data permanently deleted."}}

    return {"success": True, "data": user.to_response_dict()}

