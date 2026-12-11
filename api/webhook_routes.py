"""
Webhook Routes — Endpoints for n8n ↔ VoiceIntel integration.
Enables Telegram bot automation via n8n workflow engine.

v3.0: Replaced BackgroundTasks with Celery task queue.

Endpoints:
  POST /webhook/upload-from-url  → Accept audio file URL, download & process
  GET  /webhook/job-result/{id}  → Return formatted text for Telegram
  GET  /webhook/search           → Semantic search formatted for Telegram
"""

import os
import uuid
import httpx
from fastapi import APIRouter, Depends, Query, BackgroundTasks, Request
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from core.config import settings
from core.logging_config import get_logger
from core.rate_limiter import limiter
from core.security import verify_api_key
from database.connection import get_db
from database import crud
from services.rag_service import search_meetings

logger = get_logger("webhook")

webhook_router = APIRouter(
    prefix="/webhook",
    tags=["Webhook — n8n Integration"],
    dependencies=[Depends(verify_api_key)],
)

_ALLOWED_TELEGRAM_PREFIX = "https://api.telegram.org/file/bot"


# ─── Upload from URL (n8n sends Telegram file URL) ──────────

@webhook_router.post("/upload-from-url")
@limiter.limit("10/minute")
async def upload_from_url(
    request: Request,
    request_data: dict = None,
    background_tasks: BackgroundTasks = None,
    db: Session = Depends(get_db),
):
    """
    n8n sends the Telegram file download URL here.
    VoiceIntel downloads the audio and starts the full pipeline via Celery.

    Expected JSON body from n8n:
    {
        "file_url": "https://api.telegram.org/file/bot<TOKEN>/...",
        "chat_id": "123456789",
        "file_name": "voice.ogg"
    }
    """
    try:
        if not request_data:
            return JSONResponse(
                status_code=400,
                content={"success": False, "error": "Request body is required"}
            )

        file_url = request_data.get("file_url", "")
        chat_id = request_data.get("chat_id", "")
        file_name = request_data.get("file_name", "audio.ogg")

        if not file_url:
            return JSONResponse(
                status_code=400,
                content={"success": False, "error": "file_url is required"}
            )

        if not file_url.startswith(_ALLOWED_TELEGRAM_PREFIX):
            return JSONResponse(
                status_code=400,
                content={"success": False, "error": "Invalid file_url: only Telegram Bot file URLs are permitted"}
            )

        # Determine extension
        ext = os.path.splitext(file_name)[1].lower()
        if not ext:
            ext = ".ogg"  # Default for Telegram voice messages

        # Generate job
        job_id = str(uuid.uuid4())

        # Download the file from Telegram servers
        os.makedirs(settings.UPLOAD_DIR, exist_ok=True)
        file_path = os.path.join(settings.UPLOAD_DIR, f"{job_id}{ext}")

        async with httpx.AsyncClient(timeout=60.0) as client:
            response = await client.get(file_url)
            if response.status_code != 200:
                return JSONResponse(
                    status_code=400,
                    content={"success": False, "error": f"Failed to download file from URL (HTTP {response.status_code})"}
                )
            if len(response.content) > settings.max_file_size_bytes:
                return JSONResponse(
                    status_code=413,
                    content={"success": False, "error": f"File exceeds maximum size of {settings.MAX_FILE_SIZE_MB}MB"}
                )
            with open(file_path, "wb") as f:
                f.write(response.content)

        logger.info(f"Downloaded audio from Telegram → {file_path} (chat: {chat_id})")

        # Create job in database
        job = crud.create_job(db, job_id, status="processing")

        # Enqueue to BackgroundTasks
        from workers.audio_worker import process_audio_pipeline
        background_tasks.add_task(process_audio_pipeline, job_id, file_path)

        return {
            "success": True,
            "data": {
                "job_id": job_id,
                "status": "processing",
                "chat_id": chat_id,
                "message": "Audio received. VoiceIntel pipeline started.",
            }
        }

    except Exception as e:
        logger.error(f"Webhook upload error: {str(e)}")
        return JSONResponse(
            status_code=500,
            content={"success": False, "error": str(e)}
        )


# ─── Get Job Result (formatted for Telegram) ────────────────

@webhook_router.get("/job-result/{job_id}")
async def get_job_result_formatted(job_id: str, db: Session = Depends(get_db)):
    """
    Returns job results formatted as a text message for Telegram.
    n8n calls this after the job completes and sends the text to Telegram.
    """
    job = crud.get_job(db, job_id)
    if not job:
        return JSONResponse(
            status_code=404,
            content={"error": "Job not found", "text": "❌ Job not found."}
        )

    if job.status == "processing":
        return {
            "status": "processing",
            "text": "⏳ Still processing... Please wait."
        }

    if job.status == "failed":
        return {
            "status": "failed",
            "text": f"❌ Processing failed: {job.error or 'Unknown error'}"
        }

    # Build rich formatted text for Telegram
    structured = job.structured_data or {}
    lines = []

    lines.append("🧠 *VoiceIntel Analysis Complete*")
    lines.append(f"━━━━━━━━━━━━━━━━━━━━━━")

    # Domain
    if job.domain:
        lines.append(f"📂 *Domain:* {job.domain}")

    # Duration & Words
    if job.duration_seconds:
        mins = int(job.duration_seconds // 60)
        secs = int(job.duration_seconds % 60)
        lines.append(f"⏱ *Duration:* {mins}m {secs}s | 📝 {job.word_count or 0} words")

    # Processing time
    if job.processing_time:
        lines.append(f"⚡ *Pipeline Time:* {job.processing_time:.1f}s")

    lines.append("")

    # Executive Summary
    summary = structured.get("executive_summary", "")
    if summary:
        lines.append(f"📋 *Executive Summary*")
        lines.append(f"{summary}")
        lines.append("")

    # Key Points
    key_points = structured.get("key_points", [])
    if key_points:
        lines.append(f"🔑 *Key Points*")
        for i, point in enumerate(key_points[:8], 1):
            if isinstance(point, dict):
                point = point.get("text", point.get("point", str(point)))
            lines.append(f"  {i}. {point}")
        if len(key_points) > 8:
            lines.append(f"  ... and {len(key_points) - 8} more")
        lines.append("")

    # Action Items
    action_items = structured.get("action_items", [])
    if action_items:
        lines.append(f"✅ *Action Items*")
        for item in action_items[:6]:
            if isinstance(item, dict):
                task = item.get("task", item.get("description", str(item)))
                assignee = item.get("assignee", "")
                deadline = item.get("deadline", "")
                line = f"  • {task}"
                if assignee:
                    line += f" → {assignee}"
                if deadline:
                    line += f" (by {deadline})"
                lines.append(line)
            else:
                lines.append(f"  • {item}")
        if len(action_items) > 6:
            lines.append(f"  ... and {len(action_items) - 6} more")
        lines.append("")

    # Deadlines
    deadlines = structured.get("deadlines", [])
    if deadlines:
        lines.append(f"📅 *Deadlines*")
        for d in deadlines[:5]:
            if isinstance(d, dict):
                lines.append(f"  🔸 {d.get('description', d.get('text', str(d)))} — {d.get('date', '')}")
            else:
                lines.append(f"  🔸 {d}")
        lines.append("")

    # Events
    events = structured.get("events", [])
    if events:
        lines.append(f"📆 *Events*")
        for e in events[:5]:
            if isinstance(e, dict):
                lines.append(f"  📌 {e.get('title', e.get('name', str(e)))} — {e.get('date', e.get('time', ''))}")
            else:
                lines.append(f"  📌 {e}")
        lines.append("")

    # Transcript preview
    if job.transcript:
        preview = job.transcript[:300]
        if len(job.transcript) > 300:
            preview += "..."
        lines.append(f"🎙 *Transcript Preview*")
        lines.append(f"_{preview}_")
        lines.append("")

    # Confidence
    if job.confidence_score:
        lines.append(f"📊 *Confidence:* {job.confidence_score:.0%}")

    lines.append(f"━━━━━━━━━━━━━━━━━━━━━━")
    lines.append(f"🆔 `{job_id[:8]}`")

    return {
        "status": "completed",
        "job_id": job_id,
        "text": "\n".join(lines),
        "domain": job.domain,
        "word_count": job.word_count,
        "duration_seconds": job.duration_seconds,
    }


# ─── Semantic Search (from Telegram) ────────────────────────

@webhook_router.get("/search")
async def webhook_search(
    q: str = Query(..., description="Search query from Telegram"),
    n: int = Query(5, ge=1, le=10, description="Number of results"),
):
    """
    Semantic search across past meetings.
    n8n calls this when user sends /search command in Telegram.
    Returns formatted text for Telegram.
    """
    if not q.strip():
        return {
            "text": "❌ Please provide a search query.\nUsage: /search quarterly review",
            "total_results": 0
        }

    try:
        results = search_meetings(query=q, n_results=n)

        if not results:
            return {
                "text": f"🔍 No results found for: *{q}*\nTry a different query.",
                "total_results": 0
            }

        lines = [f"🔍 *Search Results for:* _{q}_"]
        lines.append(f"Found {len(results)} matches:")
        lines.append("")

        for i, r in enumerate(results, 1):
            snippet = r.get("snippet", r.get("chunk_text", ""))[:150]
            job_id = r.get("job_id", "")
            lines.append(f"*{i}.* {snippet}...")
            if job_id:
                lines.append(f"   🆔 `{job_id[:8]}`")
            lines.append("")

        return {
            "text": "\n".join(lines),
            "total_results": len(results),
            "results": results
        }

    except Exception as e:
        logger.error(f"Webhook search error: {str(e)}")
        return {
            "text": "❌ Search failed. Please try again later.",
            "total_results": 0
        }
