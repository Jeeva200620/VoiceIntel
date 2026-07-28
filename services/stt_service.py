"""
Speech-to-Text service — Groq Whisper API (cloud).
Supports audio splitting for large files via pydub.

v3.0: Added tenacity retry logic with exponential backoff for Groq API failures.
"""

import os
import math
import logging
import tempfile
import shutil
from groq import Groq
from tenacity import (
    retry,
    stop_after_attempt,
    wait_exponential,
    retry_if_exception_type,
    before_sleep_log,
)
from core.config import settings
from core.logging_config import get_logger

logger = get_logger("stt")

# Check if pydub and ffmpeg are available for large file splitting
PYDUB_AVAILABLE = False
try:
    from pydub import AudioSegment
    # Try standard PATH first
    _ffmpeg_path = shutil.which("ffmpeg")
    # If not found, check common winget install location
    if not _ffmpeg_path:
        import glob
        _winget_paths = glob.glob(
            os.path.expanduser("~/AppData/Local/Microsoft/WinGet/Packages/*ffmpeg*/ffmpeg-*/bin/ffmpeg.exe")
        )
        if _winget_paths:
            _ffmpeg_path = _winget_paths[0]
    if _ffmpeg_path:
        # Tell pydub exactly where ffmpeg lives
        AudioSegment.converter = _ffmpeg_path
        _ffprobe_path = _ffmpeg_path.replace("ffmpeg.exe", "ffprobe.exe").replace("ffmpeg", "ffprobe")
        if os.path.exists(_ffprobe_path):
            AudioSegment.ffprobe = _ffprobe_path
        PYDUB_AVAILABLE = True
        logger.info(f"ffmpeg found: {_ffmpeg_path}")
except Exception:
    pass

if not PYDUB_AVAILABLE:
    logger.warning("pydub or ffmpeg not available. Large audio splitting disabled.")
    logger.info("Files under 25MB will still work. Install ffmpeg for large file support.")


def get_audio_duration(file_path: str) -> float:
    """Get audio duration in seconds (requires ffmpeg)."""
    if not PYDUB_AVAILABLE:
        return 0.0
    try:
        audio = AudioSegment.from_file(file_path)
        return len(audio) / 1000.0
    except Exception:
        return 0.0


def split_audio(file_path: str, chunk_duration_ms: int = 600000) -> list:
    """Split large audio files into chunks (default 10-minute chunks).
    Requires ffmpeg. Falls back to single file if unavailable.
    """
    if not PYDUB_AVAILABLE:
        return [file_path]

    try:
        audio = AudioSegment.from_file(file_path)
        total_duration = len(audio)

        if total_duration <= chunk_duration_ms:
            return [file_path]

        chunks = []
        num_chunks = math.ceil(total_duration / chunk_duration_ms)
        logger.info(f"Splitting audio into {num_chunks} chunks...")

        for i in range(num_chunks):
            start = i * chunk_duration_ms
            end = min((i + 1) * chunk_duration_ms, total_duration)
            chunk = audio[start:end]

            chunk_path = os.path.join(
                tempfile.gettempdir(),
                f"chunk_{i}_{os.path.basename(file_path)}.mp3"
            )
            chunk.export(chunk_path, format="mp3")
            chunks.append(chunk_path)

        return chunks
    except Exception as e:
        raise Exception(f"Audio splitting failed: {e}. Cannot process files over 25MB without valid splitting.")


# ─── Groq Cloud STT (with retry) ────────────────────────────

# Determine which Groq exceptions to retry on
_retryable_exceptions = [ConnectionError, TimeoutError, OSError]
try:
    from groq import RateLimitError, APIStatusError, APIConnectionError
    _retryable_exceptions.extend([RateLimitError, APIStatusError, APIConnectionError])
except ImportError:
    pass


@retry(
    stop=stop_after_attempt(settings.MAX_RETRIES),
    wait=wait_exponential(
        multiplier=2,
        min=settings.RETRY_BASE_DELAY,
        max=settings.RETRY_MAX_DELAY,
    ),
    retry=retry_if_exception_type(tuple(_retryable_exceptions)),
    before_sleep=before_sleep_log(logger, logging.WARNING),
    reraise=True,
)
def _transcribe_chunk(chunk_path: str) -> str:
    """Transcribe a single chunk using Groq API.

    Retries up to MAX_RETRIES times with exponential backoff on:
      - RateLimitError (429)
      - APIStatusError (500/502/503)
      - ConnectionError / TimeoutError
    """
    client = Groq(api_key=settings.GROQ_API_KEY)
    with open(chunk_path, "rb") as audio_file:
        transcription = client.audio.transcriptions.create(
            file=audio_file,
            model=settings.STT_MODEL,
            response_format="verbose_json",
            language="en",
            timeout=settings.STT_TIMEOUT,
        )
    return transcription.text


def transcribe_audio(file_path: str) -> dict:
    """Transcribe audio using Groq Whisper API (cloud).
    Splits large files into chunks and processes them sequentially.
    """
    file_size_mb = os.path.getsize(file_path) / (1024 * 1024)
    logger.info(f"[Groq STT] File size: {file_size_mb:.1f} MB")

    duration = get_audio_duration(file_path)

    # Split if file exceeds Groq's 25MB limit
    if file_size_mb > 24 and PYDUB_AVAILABLE:
        logger.info("File exceeds 25MB limit. Splitting into chunks...")
        chunk_paths = split_audio(file_path)
    elif file_size_mb > 24 and not PYDUB_AVAILABLE:
        raise Exception(
            f"File is {file_size_mb:.1f}MB which exceeds Groq's 25MB limit. "
            "Install ffmpeg to enable automatic audio splitting: "
            "Download from https://ffmpeg.org/download.html or run 'winget install ffmpeg'"
        )
    else:
        chunk_paths = [file_path]

    # Sequential transcription of all chunks (with rate-limit cooldown)
    total_chunks = len(chunk_paths)
    transcript_parts = []
    for i, path in enumerate(chunk_paths):
        logger.info(f"Transcribing chunk {i+1}/{total_chunks}...")
        transcript_parts.append(_transcribe_chunk(path))
        # Cooldown between chunks to avoid Groq rate limits
        if i < total_chunks - 1:
            import time
            logger.info("Rate-limit cooldown (3s)...")
            time.sleep(3)

    # Cleanup temp chunks
    for cp in chunk_paths:
        if cp != file_path and os.path.exists(cp):
            os.remove(cp)

    combined_transcript = "\n\n".join(transcript_parts)

    return {
        "text": combined_transcript,
        "confidence": 0.95,
        "duration_seconds": duration,
        "word_count": len(combined_transcript.split()),
        "chunks_processed": total_chunks,
    }
