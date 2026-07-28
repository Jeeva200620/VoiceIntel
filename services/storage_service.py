"""
Cloud & Local Storage Service for VoiceIntel.
Supports local filesystem storage (dev mode) and S3 / Cloudflare R2 / Supabase Storage (production mode).
"""

import os
import shutil
from typing import Optional
from core.config import settings
from core.logging_config import get_logger

logger = get_logger("storage")


def get_s3_client():
    """Initialize boto3 S3 client if configured for cloud storage."""
    if settings.STORAGE_BACKEND not in ("s3", "r2"):
        return None

    try:
        import boto3
        session = boto3.session.Session()
        client = session.client(
            service_name="s3",
            endpoint_url=settings.S3_ENDPOINT_URL or None,
            aws_access_key_id=settings.S3_ACCESS_KEY or None,
            aws_secret_access_key=settings.S3_SECRET_KEY or None,
            region_name=settings.S3_REGION_NAME,
        )
        return client
    except Exception as e:
        logger.warning(f"Could not initialize S3/R2 client: {e}. Falling back to local storage.")
        return None


def save_file(source_path: str, destination_key: str) -> str:
    """Save a local file to storage (Cloud S3/R2 or local uploads).

    Args:
        source_path: Path to file on local disk.
        destination_key: Relative storage path/key (e.g. 'uploads/job123.mp3').

    Returns:
        Storage location path or URL.
    """
    s3 = get_s3_client()
    if s3 and settings.S3_BUCKET_NAME:
        try:
            logger.info(f"Uploading {source_path} to Cloud Storage bucket '{settings.S3_BUCKET_NAME}' key '{destination_key}'...")
            s3.upload_file(source_path, settings.S3_BUCKET_NAME, destination_key)
            if settings.S3_ENDPOINT_URL:
                return f"{settings.S3_ENDPOINT_URL.rstrip('/')}/{settings.S3_BUCKET_NAME}/{destination_key}"
            return destination_key
        except Exception as e:
            logger.error(f"Cloud Storage upload failed: {e}. Keeping local file.")

    # Local storage fallback
    local_target = os.path.join(".", destination_key)
    os.makedirs(os.path.dirname(local_target), exist_ok=True)
    if source_path != local_target and os.path.exists(source_path):
        shutil.copy2(source_path, local_target)
    return local_target


def delete_file(storage_key_or_path: str):
    """Delete a file from storage."""
    s3 = get_s3_client()
    if s3 and settings.S3_BUCKET_NAME and not storage_key_or_path.startswith("."):
        try:
            s3.delete_object(Bucket=settings.S3_BUCKET_NAME, Key=storage_key_or_path)
            logger.info(f"Deleted {storage_key_or_path} from Cloud Storage.")
            return
        except Exception as e:
            logger.warning(f"Cloud Storage deletion failed: {e}")

    # Local file deletion
    if os.path.exists(storage_key_or_path):
        try:
            os.remove(storage_key_or_path)
            logger.info(f"Deleted local file {storage_key_or_path}.")
        except Exception as e:
            logger.warning(f"Local file deletion failed: {e}")
