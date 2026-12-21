"""
Background audio processing worker.
Runs the full pipeline: STT → RAG → LLM Analysis → Index → Store Results

v3.0 Changes:
  - In-memory global progress tracking via progress_service
  - Added per-phase timing metrics
  - Added fault tolerance with structured error handling
  - Progress is now visible across all processes
"""

import os
import time
from datetime import datetime, timezone
from database.connection import SessionLocal
from database import crud
from services.stt_service import transcribe_audio
from services.llm_service import analyze_transcript
from services.rag_service import index_transcript, query_context
from services.progress_service import update_progress, get_progress
from services.metrics_service import record_job_start, record_phase_duration, record_job_completion, record_failure
from core.config import settings
from core.privacy import redact_sensitive_text
from core.logging_config import get_logger

import logging

logger = get_logger("worker")


# ─── Main Pipeline ───────────────────────────────────────────

def process_audio_pipeline(job_id: str, file_path: str):
    """Full processing pipeline: STT → RAG → LLM Analysis → Index → Store.
    Uses its own database session.
    Progress is tracked in-memory for SSE streaming visibility.
    """
    # Create a logger adapter with trace_id for this job
    trace_logger = logging.LoggerAdapter(logger, {"trace_id": job_id})

    db = SessionLocal()
    start_time = time.time()
    job_record_init = crud.get_job(db, job_id)
    job_user_id = job_record_init.user_id if job_record_init else None

    # Record metrics
    record_job_start(job_id)

    try:
        trace_logger.info(f"{'='*60}")
        trace_logger.info(f"Starting pipeline for job: {job_id}")
        trace_logger.info(f"{'='*60}")

        # === PHASE 1: Speech-to-Text ===
        phase_start = time.time()
        update_progress(job_id, "transcribing", 10)
        trace_logger.info("Phase 1: Transcribing audio...")

        try:
            stt_result = transcribe_audio(file_path)
        except Exception as e:
            phase_duration = time.time() - phase_start
            record_phase_duration(job_id, "stt", phase_duration)
            record_failure(job_id, "stt", str(e))
            update_progress(job_id, "failed", 0, error=f"Transcription failed: {e}")
            crud.update_job(db, job_id, status="failed", error=f"Transcription failed after retries: {e}")
            raise

        transcript = stt_result["text"]
        confidence = stt_result["confidence"]
        duration = stt_result["duration_seconds"]
        word_count = stt_result["word_count"]

        phase_duration = time.time() - phase_start
        record_phase_duration(job_id, "stt", phase_duration)
        update_progress(job_id, "transcribing", 30, partial_transcript=transcript[:500])
        trace_logger.info(f"Phase 1 complete: {word_count} words, {duration:.0f}s duration ({phase_duration:.1f}s)")

        llm_transcript = (
            redact_sensitive_text(transcript, settings.confidential_terms_list)
            if settings.PRIVACY_REDACT_PII
            else transcript
        )

        # === PHASE 2: RAG Context Retrieval ===
        phase_start = time.time()
        update_progress(job_id, "retrieving_context", 40)
        trace_logger.info("Phase 2: Retrieving contextual data...")

        try:
            context = query_context(llm_transcript, user_id=job_user_id, db=db)
        except Exception as e:
            trace_logger.warning(f"RAG context retrieval failed (non-fatal): {e}")
            context = []  # RAG failure is non-fatal — continue with empty context

        phase_duration = time.time() - phase_start
        record_phase_duration(job_id, "rag", phase_duration)
        trace_logger.info(f"Phase 2 complete ({phase_duration:.1f}s)")

        # === PHASE 3: LLM Analysis ===
        phase_start = time.time()
        update_progress(job_id, "analyzing", 50)
        trace_logger.info("Phase 3: Running LLM analysis...")

        try:
            analysis_result = analyze_transcript(llm_transcript, context=context)
        except Exception as e:
            phase_duration = time.time() - phase_start
            record_phase_duration(job_id, "llm", phase_duration)
            record_failure(job_id, "llm", str(e))
            update_progress(job_id, "failed", 0, error=f"LLM analysis failed: {e}")
            crud.update_job(db, job_id, status="failed", error=f"LLM analysis failed after retries: {e}")
            raise

        phase_duration = time.time() - phase_start
        record_phase_duration(job_id, "llm", phase_duration)
        update_progress(job_id, "analyzing", 80)
        trace_logger.info(f"Phase 3 complete ({phase_duration:.1f}s)")

        # === PHASE 4: Index for Future RAG ===
        phase_start = time.time()
        update_progress(job_id, "indexing", 90)
        trace_logger.info("Phase 4: Indexing transcript for future context...")

        try:
            index_transcript(
                job_id,
                llm_transcript,
                domain=analysis_result["domain"],
                user_id=job_user_id,
            )
        except Exception as e:
            trace_logger.warning(f"RAG indexing failed (non-fatal): {e}")
            record_failure(job_id, "indexing", str(e))
            # Indexing failure is non-fatal — job still succeeds

        phase_duration = time.time() - phase_start
        record_phase_duration(job_id, "indexing", phase_duration)
        trace_logger.info(f"Phase 4 complete ({phase_duration:.1f}s)")

        # === Update Job in Database ===
        total_time = time.time() - start_time
        update_progress(job_id, "completed", 100)
        stored_transcript = None if settings.PRIVACY_EPHEMERAL_TRANSCRIPT else llm_transcript
        crud.update_job(
            db, job_id,
            status="completed",
            transcript=stored_transcript,
            confidence_score=confidence,
            domain=analysis_result["domain"],
            duration_seconds=duration,
            word_count=word_count,
            structured_data_json=_serialize_structured(analysis_result["structured_data"]),
            processing_time=round(total_time, 2),
            completed_at=datetime.now(timezone.utc)
        )

        record_job_completion(job_id, total_time, success=True)

        trace_logger.info(f"{'='*60}")
        trace_logger.info(f"Job {job_id} COMPLETED in {total_time:.1f}s")
        trace_logger.info(f"{'='*60}")

        # === PHASE 5: Pre-generate default TTS audio (non-blocking) ===
        try:
            from services.tts_service import generate_summary_audio
            sd = analysis_result["structured_data"]
            sd_dict = sd.model_dump() if hasattr(sd, "model_dump") else (sd.dict() if hasattr(sd, "dict") else sd)
            generate_summary_audio(job_id, sd_dict, voice="us")
            trace_logger.info("Default audio summary pre-generated (us)")
        except Exception as e:
            trace_logger.warning(f"TTS pre-generation failed (non-fatal): {e}")

        # === PHASE 6: Calendar & Email Summary Integration ===
        try:
            from services.calendar_service import schedule_action_item_events
            from services.email_service import send_summary_email

            sd = analysis_result["structured_data"]
            sd_dict = sd.model_dump() if hasattr(sd, "model_dump") else (sd.dict() if hasattr(sd, "dict") else sd)
            action_items = sd_dict.get("action_items", [])

            # Generate Google Calendar links for action items
            events = schedule_action_item_events(job_id, action_items)
            trace_logger.info(f"Generated {len(events)} calendar reminder links.")

            # Send Email Notification to registered user email
            job_record = crud.get_job(db, job_id)
            recipient_email = None
            if job_record:
                recipient_email = getattr(job_record, "user_email", None)
                if not recipient_email and getattr(job_record, "user_id", None):
                    from models.user import UserRecord
                    u = db.query(UserRecord).filter(UserRecord.user_id == job_record.user_id).first()
                    if u and u.email:
                        recipient_email = u.email

            # Only email the verified job owner — never fall back to another user's email
            if recipient_email:
                send_summary_email(
                    to_email=recipient_email,
                    job_id=job_id,
                    domain=analysis_result["domain"],
                    structured_data=sd_dict,
                    transcript=stored_transcript or ""
                )
                trace_logger.info(f"Summary email dispatched to {recipient_email}")
        except Exception as e:
            trace_logger.warning(f"Calendar/Email integration step failed (non-fatal): {e}")


    except Exception as e:
        total_time = time.time() - start_time
        trace_logger.error(f"Pipeline error for job {job_id}: {str(e)}")
        import traceback
        traceback.print_exc()
        update_progress(job_id, "failed", 0, error=str(e))
        crud.update_job(db, job_id, status="failed", error=str(e))
        record_job_completion(job_id, total_time, success=False)

    finally:
        if os.path.exists(file_path):
            os.remove(file_path)
        db.close()


def _serialize_structured(structured_data) -> str:
    """Serialize StructuredOutput to JSON string for database storage."""
    import json
    if hasattr(structured_data, "model_dump"):
        return json.dumps(structured_data.model_dump())
    elif hasattr(structured_data, "dict"):
        return json.dumps(structured_data.dict())
    elif isinstance(structured_data, dict):
        return json.dumps(structured_data)
    return json.dumps({})


