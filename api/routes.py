"""
API Routes — REST endpoints, SSE streaming, and admin metrics.

v3.0 Changes:
  - Standardized API responses {success, data, error}
  - Added rate limiting on critical endpoints
  - Admin metrics endpoint
"""

import os
import glob
import uuid
import json
import shutil
import asyncio
from datetime import datetime, timezone
from fastapi import APIRouter, UploadFile, File, Request, Depends, Query, BackgroundTasks, HTTPException
from fastapi.responses import HTMLResponse, FileResponse, JSONResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy import text
from sqlalchemy.orm import Session
from typing import Optional

from core.config import settings
from core.logging_config import get_logger
from core.rate_limiter import limiter
from core.auth import get_current_user, require_auth
from core.security import verify_api_key
from core.privacy import redact_sensitive_text
from database.connection import get_db
from database import crud

from services.llm_service import analyze_transcript, check_llm_health
from services.rag_service import index_transcript, query_context, search_meetings, delete_job_vectors, check_vector_db_health
from services.tts_service import generate_summary_audio, get_voice_models
from services.progress_service import get_progress, check_redis_health
from services.metrics_service import get_metrics_summary

logger = get_logger("api")

router = APIRouter()
templates = Jinja2Templates(directory="templates")

_ALLOWED_VOICES = {"us", "uk", "au"}


def _get_owned_job(db: Session, job_id: str, user_id: str):
    """Fetch a job and verify that it belongs to the authenticated user."""
    job = crud.get_job(db, job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    if job.user_id != user_id:
        raise HTTPException(status_code=403, detail="Access denied")
    return job


# ─── Web Dashboard ─────────────────────────────────────────────

@router.get("/", response_class=HTMLResponse)
async def home(request: Request):
    """Serve the web dashboard."""
    return templates.TemplateResponse(request=request, name="index.html")

@router.get("/login", response_class=HTMLResponse)
async def login_page(request: Request):
    """Serve the login/signup page."""
    return templates.TemplateResponse(request=request, name="login.html")


@router.get("/account", response_class=HTMLResponse)
async def account_page(request: Request):
    """Serve the Account settings page."""
    return templates.TemplateResponse(request=request, name="account.html")

@router.get("/settings", response_class=HTMLResponse)
async def settings_page(request: Request):
    """Serve the Settings page."""
    return templates.TemplateResponse(request=request, name="settings.html")

@router.get("/help", response_class=HTMLResponse)
async def help_page(request: Request):
    """Serve the Help Center page."""
    return templates.TemplateResponse(request=request, name="help.html")


# ─── Health Check ──────────────────────────────────────────────

@router.get("/health")
@limiter.exempt
async def health_check(db: Session = Depends(get_db)):
    """Health check endpoint with LLM and database status."""
    llm_health = check_llm_health()

    # Check database status
    db_status = "healthy"
    db_type = "sqlite" if settings.USE_SQLITE else "postgresql"
    fallback_active = False

    try:
        db.execute(text("SELECT 1"))
        # Check if the connection has fallen back to sqlite
        from database.connection import engine
        if engine.url.drivername == "sqlite" and not settings.USE_SQLITE:
            db_type = "sqlite"
            fallback_active = True
    except Exception as e:
        db_status = "unhealthy"
        logger.error(f"Database health check query failed: {e}")

    overall_status = "healthy"
    if llm_health.get("status") != "healthy" or db_status != "healthy":
        overall_status = "degraded"

    return {
        "success": True,
        "data": {
            "status": overall_status,
            "version": settings.API_VERSION,
            "llm": llm_health,
            "database": {
                "status": db_status,
                "type": db_type,
                "fallback_active": fallback_active,
            },
            "vector_db": check_vector_db_health(),
            "cache": check_redis_health(),
            "task_queue": "background_tasks",
        }
    }


# ─── Audio Upload ─────────────────────────────────────────────

@router.post("/upload")
@limiter.limit("10/minute")
async def upload_audio(
    request: Request,
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_auth),
):
    """Upload audio file for processing."""
    # Validate file extension
    ext = os.path.splitext(file.filename or "")[1].lower()
    if ext not in settings.allowed_extensions_set:
        return JSONResponse(
            status_code=400,
            content={
                "success": False,
                "error": f"Invalid file type '{ext}'. Allowed: {', '.join(settings.allowed_extensions_set)}"
            }
        )

    job_id = str(uuid.uuid4())
    user_id = current_user["sub"]

    # Check quota limit
    from models.user import UserRecord
    user = db.query(UserRecord).filter(UserRecord.user_id == user_id).first()
    if user:
        if user.transcriptions_used >= user.transcriptions_limit:
            return JSONResponse(
                status_code=403,
                content={
                    "success": False,
                    "error": f"Quota limit reached. You have used {user.transcriptions_used}/{user.transcriptions_limit} transcriptions."
                }
            )
        user.transcriptions_used += 1
        db.commit()

    # Save file with streaming size check
    os.makedirs(settings.UPLOAD_DIR, exist_ok=True)
    file_path = os.path.join(settings.UPLOAD_DIR, f"{job_id}{ext}")
    total_bytes = 0
    chunk_size = 1024 * 1024  # 1 MB
    try:
        with open(file_path, "wb") as f:
            while True:
                chunk = await file.read(chunk_size)
                if not chunk:
                    break
                total_bytes += len(chunk)
                if total_bytes > settings.max_file_size_bytes:
                    f.close()
                    if os.path.exists(file_path):
                        os.remove(file_path)
                    return JSONResponse(
                        status_code=413,
                        content={"success": False, "error": f"File exceeds maximum size of {settings.MAX_FILE_SIZE_MB}MB"}
                    )
                f.write(chunk)
    except Exception:
        if os.path.exists(file_path):
            os.remove(file_path)
        raise

    # Create job in database
    job = crud.create_job(db, job_id, status="processing", user_id=user_id)

    logger.info(f"File uploaded: {file.filename} → job {job_id}")

    # Enqueue to BackgroundTasks
    from workers.audio_worker import process_audio_pipeline
    background_tasks.add_task(process_audio_pipeline, job_id, file_path)

    return {
        "success": True,
        "data": job.to_response_dict(),
    }


# ─── Job Status ───────────────────────────────────────────────

@router.get("/status/{job_id}")
@limiter.limit("120/minute")
async def get_job_status(
    request: Request,
    job_id: str,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_auth),
):
    """Poll job status and results (tenant-isolated)."""
    job = _get_owned_job(db, job_id, current_user["sub"])
    return {"success": True, "data": job.to_response_dict()}


# ─── List Jobs ────────────────────────────────────────────────

@router.get("/jobs")
async def list_jobs(
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_auth),
):
    """List jobs belonging to the authenticated user."""
    jobs = crud.list_jobs(db, user_id=current_user["sub"])

    return {
        "success": True,
        "data": {
            job.job_id: {
                "status": job.status,
                "domain": job.domain,
                "processing_time": job.processing_time,
                "created_at": job.created_at.isoformat() if job.created_at else None
            }
            for job in jobs
        }
    }


# ─── Voice Models Discovery ───────────────────────────────────

@router.get("/voice-models")
async def list_voice_models():
    """Return the available TTS voice models."""
    return {"success": True, "data": {"voice_models": get_voice_models()}}


# ─── Audio Summary ────────────────────────────────────────────

@router.get("/audio-summary/{job_id}")
@limiter.limit("15/minute")
async def get_audio_summary(
    request: Request,
    job_id: str,
    voice: str = Query("us", description="Voice model ID: 'us', 'uk', or 'au'"),
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_auth),
):
    """Retrieve or generate TTS audio summary for a completed job (tenant-isolated)."""
    if voice not in _ALLOWED_VOICES:
        return JSONResponse(
            status_code=400,
            content={"success": False, "error": f"Invalid voice '{voice}'. Allowed: {', '.join(sorted(_ALLOWED_VOICES))}"}
        )

    job = _get_owned_job(db, job_id, current_user["sub"])

    if job.status != "completed":
        return JSONResponse(status_code=400, content={"success": False, "error": "Job not completed yet"})

    # Each (job, voice) pair has its own cached file
    audio_path = os.path.join(settings.UPLOAD_DIR, "audio_summaries", f"{job_id}_{voice}.mp3")

    if not os.path.exists(audio_path):
        # Generate on the fly for this voice
        structured_data_dict = job.structured_data
        audio_path = generate_summary_audio(job_id, structured_data_dict, voice=voice)

    if not audio_path or not os.path.exists(audio_path):
        return JSONResponse(status_code=500, content={"success": False, "error": "Failed to generate audio summary"})

    return FileResponse(
        audio_path,
        media_type="audio/mpeg",
        filename=f"summary_{job_id}_{voice}.mp3",
    )


# ─── Download Report ──────────────────────────────────────────

@router.get("/download-report/{job_id}")
async def download_report(
    job_id: str,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_auth),
):
    """Download the full analysis report as a readable TXT file (tenant-isolated)."""
    job = _get_owned_job(db, job_id, current_user["sub"])

    if job.status != "completed":
        return JSONResponse(status_code=400, content={"success": False, "error": "Job not completed yet"})

    report = job.to_response_dict()
    sd = report.get("structured_data", {}) or {}

    # Build human-readable text report
    lines = []
    lines.append("=" * 60)
    lines.append("  VOICEINTEL ONLINE — MEETING INTELLIGENCE REPORT")
    lines.append("=" * 60)
    lines.append("")
    lines.append(f"  Job ID      : {job_id[:8]}")
    lines.append(f"  Domain      : {report.get('domain', 'N/A')}")
    lines.append(f"  Words       : {report.get('word_count', 0)}")
    lines.append(f"  Duration    : {int((report.get('duration_seconds', 0) or 0) // 60)}m {int((report.get('duration_seconds', 0) or 0) % 60)}s")
    lines.append(f"  Confidence  : {((report.get('confidence_score', 0) or 0) * 100):.1f}%")
    lines.append(f"  Processed   : {report.get('completed_at', 'N/A')}")
    lines.append("")

    # Executive Summary
    if sd.get("executive_summary"):
        lines.append("-" * 60)
        lines.append("  EXECUTIVE SUMMARY")
        lines.append("-" * 60)
        lines.append("")
        lines.append(sd["executive_summary"])
        lines.append("")

    # Key Points
    key_points = sd.get("key_points", [])
    if key_points:
        lines.append("-" * 60)
        lines.append("  KEY POINTS")
        lines.append("-" * 60)
        lines.append("")
        for i, point in enumerate(key_points, 1):
            lines.append(f"  {i}. {point}")
        lines.append("")

    # Action Items
    action_items = sd.get("action_items", [])
    if action_items:
        lines.append("-" * 60)
        lines.append("  ACTION ITEMS")
        lines.append("-" * 60)
        lines.append("")
        for i, item in enumerate(action_items, 1):
            task = item.get("task") or item.get("title") or "Action"
            assignee = item.get("assignee", "")
            line = f"  [ ] {i}. {task}"
            if assignee:
                line += f"  —  Assigned to: {assignee}"
            lines.append(line)
        lines.append("")

    # Deadlines
    deadlines = sd.get("deadlines", [])
    if deadlines:
        lines.append("-" * 60)
        lines.append("  DEADLINES")
        lines.append("-" * 60)
        lines.append("")
        for d in deadlines:
            if isinstance(d, dict):
                lines.append(f"  • {d.get('description', d.get('task', str(d)))}")
            else:
                lines.append(f"  • {d}")
        lines.append("")

    # Full Transcription
    transcript = report.get("transcript", "")
    if transcript:
        lines.append("-" * 60)
        lines.append("  FULL TRANSCRIPTION")
        lines.append("-" * 60)
        lines.append("")
        lines.append(transcript)
        lines.append("")

    lines.append("=" * 60)
    lines.append("  Generated by VoiceIntel Online")
    lines.append("=" * 60)

    full_text = "\n".join(lines)

    # Save report
    report_path = os.path.join(settings.UPLOAD_DIR, "reports", f"report_{job_id}.txt")
    os.makedirs(os.path.dirname(report_path), exist_ok=True)
    with open(report_path, "w", encoding="utf-8") as f:
        f.write(full_text)

    return FileResponse(
        report_path,
        media_type="text/plain; charset=utf-8",
        filename=f"VoiceIntel_Report_{job_id[:8]}.txt",
        headers={"Content-Disposition": f"attachment; filename=VoiceIntel_Report_{job_id[:8]}.txt"}
    )


# ─── Meeting Semantic Search (single, deduplicated route) ────

@router.get("/search-meetings")
async def search_meetings_endpoint(
    q: str = Query(..., description="Search query"),
    n: int = Query(5, ge=1, le=20, description="Number of results"),
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_auth),
):
    """Search past meeting transcripts semantically (tenant-isolated)."""
    if not q.strip():
        return JSONResponse(
            status_code=400,
            content={"success": False, "error": "Search query cannot be empty"}
        )

    user_id = current_user["sub"]
    results = search_meetings(q, n_results=n, user_id=user_id, db=db)
    filtered_results = []

    # Cross-reference with database to enforce ownership
    for result in results:
        job = crud.get_job(db, result["job_id"])
        if job and job.status == "completed" and job.user_id == user_id:
            result["job_available"] = True
            result["domain"] = job.domain
            result["created_at"] = job.created_at.isoformat() if job.created_at else None
            filtered_results.append(result)

    return {
        "success": True,
        "data": {
            "query": q,
            "total_results": len(filtered_results),
            "results": filtered_results,
        }
    }



# ─── Progress Stream (SSE) — Redis-backed ───────────────────

@router.get("/stream/{job_id}")
async def stream_progress(
    job_id: str,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_auth),
):
    """Server-Sent Events endpoint for real-time pipeline progress (tenant-isolated)."""
    _get_owned_job(db, job_id, current_user["sub"])
    from sse_starlette.sse import EventSourceResponse

    async def event_generator():
        while True:
            progress = get_progress(job_id)
            yield {
                "event": "progress",
                "data": json.dumps(progress, default=str),
            }

            if progress.get("phase") in ("completed", "failed"):
                break

            await asyncio.sleep(1)

    return EventSourceResponse(event_generator())


# ─── Ask AI Intelligence (Groq) ─────────────────────────────

@router.post("/ask-ai")
@limiter.limit("20/minute")
async def ask_ai(
    request: Request,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_auth),
):
    """Chat with AI Intelligence via Groq (tenant-isolated & PII-redacted)."""
    try:
        data = await request.json()
        prompt = data.get("prompt", "")
        job_id = data.get("job_id")
        
        if not prompt:
            return JSONResponse(status_code=400, content={"success": False, "error": "Prompt required"})

        # Build context from meeting transcript if job_id is provided (verify ownership)
        context_str = ""
        if job_id:
            job = _get_owned_job(db, job_id, current_user["sub"])
            if job.transcript:
                snippet = job.transcript[:5000]
                if settings.PRIVACY_REDACT_PII:
                    snippet = redact_sensitive_text(snippet, settings.confidential_terms_list)
                context_str = f"\n\nCONTEXT FROM CURRENT MEETING:\n{snippet}"

        safe_prompt = (
            redact_sensitive_text(prompt, settings.confidential_terms_list)
            if settings.PRIVACY_REDACT_PII
            else prompt
        )

        from groq import Groq
        system = (
            "You are VoiceIntel AI, acting consistently as an elite Meeting Head and a Strategic Manager across various sector industries. "
            "Your persona is that of a high-level executive who provides professional analysis, industry management insights, and strategic meeting coordination. "
            "STRICT RULE: You must ONLY answer questions related to meetings, business strategy, cross-industry management, or professional context. "
            "If the user asks questions outside of this professional executive scope, politely decline and indicate you are optimized only for Meeting Intelligence and Industry Management."
            f"{context_str}"
        )
        
        client = Groq(api_key=settings.GROQ_API_KEY)
        completion = client.chat.completions.create(
            model=settings.LLM_MODEL,
            messages=[
                {"role": "system", "content": system},
                {"role": "user", "content": safe_prompt}
            ],
            temperature=0.3,
            max_tokens=2000,
            timeout=settings.LLM_TIMEOUT,
        )
        reply = completion.choices[0].message.content
        return {"success": True, "data": {"response": reply}}
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"AI Chat Error: {e}")
        return JSONResponse(status_code=500, content={"success": False, "error": "AI service temporarily unavailable"})


# ─── Delete Job (Right-to-Be-Forgotten) ──────────────────────

@router.delete("/jobs/{job_id}")
async def delete_job_endpoint(
    job_id: str,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_auth),
):
    """Permanently delete a job, its vectors, cached report, and TTS audio files."""
    _get_owned_job(db, job_id, current_user["sub"])
    delete_job_vectors(job_id)

    report_path = os.path.join(settings.UPLOAD_DIR, "reports", f"report_{job_id}.txt")
    if os.path.exists(report_path):
        os.remove(report_path)

    for audio_file in glob.glob(os.path.join(settings.UPLOAD_DIR, "audio_summaries", f"{job_id}_*.mp3")):
        os.remove(audio_file)

    crud.delete_job(db, job_id)
    logger.info(f"Job {job_id} permanently deleted by user {current_user['sub']}")
    return {"success": True, "data": {"deleted": job_id}}


# ─── Admin Metrics ───────────────────────────────────────────

@router.get("/admin/metrics")
async def admin_metrics(
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_auth),
    _api_key: Optional[str] = Depends(verify_api_key),
):
    """Get operational metrics (requires authentication)."""
    return {
        "success": True,
        "data": get_metrics_summary(db),
    }
