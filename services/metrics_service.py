"""
Metrics service — In-memory operational metrics for VoiceIntel.

Tracks:
  - Job completion times
  - Failure counts
  - Active job count
"""

import json
from datetime import datetime, timezone
from core.logging_config import get_logger

logger = get_logger("metrics")

# In-memory metrics storage
_metrics = {
    "jobs_active": 0,
    "jobs_total": 0,
    "jobs_succeeded": 0,
    "jobs_failed": 0,
    "failures_by_phase": {"stt": 0, "rag": 0, "llm": 0, "indexing": 0},
    "completions": [],  # List of dicts
    "failure_log": [],  # List of dicts
    "phase_durations": []
}


def record_job_start(job_id: str):
    """Record when a job starts processing."""
    _metrics["jobs_active"] += 1


def record_phase_duration(job_id: str, phase: str, duration_s: float):
    """Record duration for a specific pipeline phase."""
    entry = {
        "job_id": job_id,
        "phase": phase,
        "duration_s": round(duration_s, 2),
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }
    _metrics["phase_durations"].insert(0, entry)
    # Keep only last 1000
    if len(_metrics["phase_durations"]) > 1000:
        _metrics["phase_durations"].pop()


def record_job_completion(job_id: str, total_duration_s: float, success: bool):
    """Record job completion metrics."""
    entry = {
        "job_id": job_id,
        "duration_s": round(total_duration_s, 2),
        "success": success,
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }
    _metrics["completions"].insert(0, entry)
    
    if len(_metrics["completions"]) > 1000:
        _metrics["completions"].pop()

    _metrics["jobs_total"] += 1
    _metrics["jobs_active"] = max(0, _metrics["jobs_active"] - 1)

    if success:
        _metrics["jobs_succeeded"] += 1
    else:
        _metrics["jobs_failed"] += 1


def record_failure(job_id: str, phase: str, error: str):
    """Record a job failure with phase and error details."""
    if phase in _metrics["failures_by_phase"]:
        _metrics["failures_by_phase"][phase] += 1
        
    entry = {
        "job_id": job_id,
        "phase": phase,
        "error": str(error)[:500],
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }
    _metrics["failure_log"].insert(0, entry)
    if len(_metrics["failure_log"]) > 1000:
        _metrics["failure_log"].pop()


def get_metrics_summary() -> dict:
    """Get a summary of all operational metrics."""
    total = _metrics["jobs_total"]
    succeeded = _metrics["jobs_succeeded"]
    
    # Calculate average duration from recent completions
    recent = _metrics["completions"][:100]
    durations = [e["duration_s"] for e in recent if e.get("success")]
    avg_duration = round(sum(durations) / len(durations), 2) if durations else 0

    failure_phases = {k: v for k, v in _metrics["failures_by_phase"].items() if v > 0}

    return {
        "total_jobs": total,
        "succeeded": succeeded,
        "failed": _metrics["jobs_failed"],
        "active": _metrics["jobs_active"],
        "success_rate": f"{(succeeded / total * 100):.1f}%" if total > 0 else "N/A",
        "avg_pipeline_duration_s": avg_duration,
        "failures_by_phase": failure_phases,
        "recent_completions_sampled": len(durations),
    }
