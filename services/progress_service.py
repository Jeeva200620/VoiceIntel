"""
In-memory progress tracking service for pipeline jobs (SSE streaming).
"""

import json
from datetime import datetime, timezone, timedelta
from core.logging_config import get_logger

logger = get_logger("progress")

_job_progress = {}
PROGRESS_TTL_SECONDS = 3600  # 1 hour TTL for job state


def update_progress(job_id: str, phase: str, pct: int, **kwargs):
    """Update job progress state in memory."""
    data = {
        "phase": phase,
        "progress_pct": str(pct),
        "updated_at": datetime.now(timezone.utc).isoformat(),
    }
    for k, v in kwargs.items():
        if isinstance(v, (dict, list)):
            data[k] = json.dumps(v, default=str)
        elif v is not None:
            data[k] = str(v)

    _job_progress[job_id] = data
    _clean_expired_progress()


def get_progress(job_id: str) -> dict:
    """Get current progress for a job."""
    if job_id not in _job_progress:
        return {"phase": "queued", "progress_pct": 0}
    return _format_progress_dict(_job_progress[job_id])


def clear_progress(job_id: str):
    """Remove progress data for a completed/failed job."""
    _job_progress.pop(job_id, None)


def _format_progress_dict(data: dict) -> dict:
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
    try:
        if value.startswith("{") or value.startswith("["):
            return json.loads(value)
    except (json.JSONDecodeError, TypeError):
        pass
    return value


def _clean_expired_progress():
    now = datetime.now(timezone.utc)
    expired = []
    for k, v in _job_progress.items():
        updated_str = v.get("updated_at")
        if updated_str:
            try:
                if now - datetime.fromisoformat(updated_str) > timedelta(seconds=PROGRESS_TTL_SECONDS):
                    expired.append(k)
            except ValueError:
                pass
    for k in expired:
        del _job_progress[k]
