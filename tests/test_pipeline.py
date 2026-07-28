"""
Unit tests for progress tracking and storage service logic.
"""

from services.progress_service import update_progress, get_progress, clear_progress


def test_progress_service_lifecycle():
    job_id = "test_job_999"

    # Initial progress update
    update_progress(job_id, phase="transcribing", pct=30, partial_transcript="Hello world")
    
    status = get_progress(job_id)
    assert status["phase"] == "transcribing"
    assert status["progress_pct"] == 30
    assert status["partial_transcript"] == "Hello world"

    # Clear progress
    clear_progress(job_id)
    cleared_status = get_progress(job_id)
    assert cleared_status["phase"] == "queued"
    assert cleared_status["progress_pct"] == 0
