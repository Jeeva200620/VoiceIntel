"""
CRUD operations for job records in the database.

v3.0: Added user_id support for user-scoped jobs.
"""

from sqlalchemy.orm import Session
from models.database import JobRecord
from core.logging_config import get_logger

logger = get_logger("crud")


def create_job(db: Session, job_id: str, status: str = "processing", user_id: str = None) -> JobRecord:
    """Create a new job record."""
    job = JobRecord(job_id=job_id, status=status, user_id=user_id)
    db.add(job)
    db.commit()
    db.refresh(job)
    logger.info(f"Job {job_id} created with status '{status}' (user: {user_id or 'anonymous'}).")
    return job


def get_job(db: Session, job_id: str) -> JobRecord | None:
    """Retrieve a job by its ID."""
    return db.query(JobRecord).filter(JobRecord.job_id == job_id).first()


def update_job(db: Session, job_id: str, **kwargs) -> JobRecord | None:
    """Update a job record with the given fields."""
    job = get_job(db, job_id)
    if not job:
        return None

    for key, value in kwargs.items():
        if hasattr(job, key):
            setattr(job, key, value)

    db.commit()
    db.refresh(job)
    return job


def list_jobs(db: Session, skip: int = 0, limit: int = 100, user_id: str = None) -> list:
    """List all jobs with optional user filtering and pagination."""
    query = db.query(JobRecord).order_by(JobRecord.created_at.desc())
    if user_id:
        query = query.filter(JobRecord.user_id == user_id)
    return query.offset(skip).limit(limit).all()


def delete_job(db: Session, job_id: str) -> bool:
    """Delete a job record."""
    job = get_job(db, job_id)
    if not job:
        return False
    db.delete(job)
    db.commit()
    return True
