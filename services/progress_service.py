"""
Progress tracking service for pipeline jobs.
Supports Redis storage & Pub/Sub with in-memory fallback for local dev.
"""

import json
from datetime import datetime, timezone, timedelta
from core.logging_config import get_logger
from core.config import settings

logger = get_logger("progress")

# Global in-memory storage fallback
_job_progress = {}
PROGRESS_TTL_SECONDS = 3600  # 1 hour TTL for job state


def _get_redis_client():
    """Attempt to connect to Redis if REDIS_URL is configured."""
    if not settings.REDIS_URL:
        return None
    try:
        import redis
        client = redis.Redis.from_url(settings.REDIS_URL, decode_responses=True, socket_connect_timeout=2)
        client.ping()
        return client
    except Exception:
        return None


def check_redis_health() -> dict:
    """Report Redis status for the /health endpoint."""
    r = _get_redis_client()
    if r:
        return {"status": "healthy", "backend": "redis"}
    return {"status": "healthy", "backend": "in-memory-fallback"}


def update_progress(job_id: str, phase: str, pct: int, **kwargs):
    """Update job progress state.

    Args:
        job_id: Unique job identifier
        phase: Current pipeline phase (queued, transcribing, retrieving_context,
               analyzing, indexing, completed, failed)
        pct: Progress percentage (0-100)
        **kwargs: Additional data (partial_transcript, partial_analysis, error)
    """
    data = {
        "phase": phase,
        "progress_pct": str(pct),
        "updated_at": datetime.now(timezone.utc).isoformat()
    }

    # Serialize complex values
    for k, v in kwargs.items():
        if isinstance(v, (dict, list)):
            data[k] = json.dumps(v, default=str)
        elif v is not None:
            data[k] = str(v)

    r = _get_redis_client()
    if r:
        try:
            key = f"voiceintel:progress:{job_id}"
            r.hset(key, mapping=data)
            r.expire(key, PROGRESS_TTL_SECONDS)
            # Publish event for real-time subscribers
            r.publish(f"voiceintel:channel:{job_id}", json.dumps(data))
            return
        except Exception as e:
            logger.warning(f"Redis update_progress failed ({e}), falling back to in-memory store.")

    # Fallback to local memory dictionary
    _job_progress[job_id] = data
    _clean_expired_progress()


def get_progress(job_id: str) -> dict:
    """Get current progress for a job.

    Returns:
        Dict with phase, progress_pct, and any additional stored data.
        Returns default "queued" state if job not found.
    """
    r = _get_redis_client()
    if r:
        try:
            key = f"voiceintel:progress:{job_id}"
            raw_data = r.hgetall(key)
            if raw_data:
                return _format_progress_dict(raw_data)
        except Exception as e:
            logger.warning(f"Redis get_progress failed ({e}), checking in-memory store.")

    # Memory fallback
    if job_id not in _job_progress:
        return {"phase": "queued", "progress_pct": 0}

    return _format_progress_dict(_job_progress[job_id])


def clear_progress(job_id: str):
    """Remove progress data for a completed/failed job."""
    r = _get_redis_client()
    if r:
        try:
            r.delete(f"voiceintel:progress:{job_id}")
        except Exception:
            pass

    if job_id in _job_progress:
        del _job_progress[job_id]


def _format_progress_dict(data: dict) -> dict:
    """Format raw dict for API response."""
    result = {}
    for k, v in data.items():
        if k == "updated_at":
            continue
        if k == "progress_pct":
            try:
                result[k] = int(v)
            except (ValueError, TypeError):
                result[k] = 0
        elif isinstance(v, str):
            result[k] = _try_parse_json(v)
        else:
            result[k] = v
    return result


def _try_parse_json(value: str):
    """Try to parse a JSON string, return original if not JSON."""
    try:
        if value.startswith("{") or value.startswith("["):
            return json.loads(value)
    except (json.JSONDecodeError, TypeError):
        pass
    return value


def _clean_expired_progress():
    """Periodically clean memory so in-memory dictionary doesn't grow infinitely."""
    now = datetime.now(timezone.utc)
    expired_keys = []
    for k, v in _job_progress.items():
        updated_str = v.get("updated_at")
        if updated_str:
            try:
                dt = datetime.fromisoformat(updated_str)
                if now - dt > timedelta(seconds=PROGRESS_TTL_SECONDS):
                    expired_keys.append(k)
            except ValueError:
                pass
    for k in expired_keys:
        del _job_progress[k]
