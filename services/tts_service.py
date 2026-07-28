"""
Text-to-Speech service — generates audio summaries using gTTS.
Supports multiple voice models via regional accent (TLD) selection.
"""

import os
from gtts import gTTS
from typing import Optional
from core.config import settings
from core.logging_config import get_logger

logger = get_logger("tts")


# ─── Available Voice Models ────────────────────────────────────────────────────
#  Each entry maps a voice_id → (tld, label) for gTTS.
#  gTTS uses different Google Translate regional domains to produce distinct accents.
VOICE_MODELS = {
    "us": {"tld": "com",    "label": "Standard US",  "flag": "🇺🇸"},
    "uk": {"tld": "co.uk",  "label": "British",      "flag": "🇬🇧"},
    "au": {"tld": "com.au", "label": "Australian",   "flag": "🇦🇺"},
}

DEFAULT_VOICE = "us"


def get_voice_models() -> dict:
    """Return the available voice models (for use in API responses)."""
    return {
        vid: {"label": v["label"], "flag": v["flag"]}
        for vid, v in VOICE_MODELS.items()
    }


def generate_summary_audio(
    job_id: str,
    structured_data: dict,
    voice: str = DEFAULT_VOICE,
) -> Optional[str]:
    """
    Generates a TTS audio file summarising the transcript analysis.

    Args:
        job_id: Unique job identifier.
        structured_data: Structured analysis dict from the LLM pipeline.
        voice: Voice model ID ('us', 'uk', or 'au'). Defaults to 'us'.

    Returns:
        Absolute path to the generated MP3, or None on failure.
    """
    try:
        if not structured_data:
            return None

        # Resolve voice config — fall back to default if unknown ID supplied
        voice_cfg = VOICE_MODELS.get(voice, VOICE_MODELS[DEFAULT_VOICE])
        tld = voice_cfg["tld"]

        # Build text to speak
        text_parts = []

        exec_summary = (
            structured_data.get("executive_summary") 
            or structured_data.get("summary")
            or structured_data.get("executive_briefing")
        )
        if exec_summary:
            text_parts.append(f"Executive Summary. {exec_summary}")

        key_points = structured_data.get("key_points", [])
        if key_points:
            text_parts.append("Key discussion points.")
            for i, point in enumerate(key_points):
                if isinstance(point, str):
                    text_parts.append(f"Point {i + 1}. {point}")

        action_items = structured_data.get("action_items", [])
        if action_items:
            text_parts.append(f"Action Items. There are {len(action_items)} key tasks.")
            for i, item in enumerate(action_items):
                if isinstance(item, dict):
                    task = item.get("task") or item.get("description") or item.get("title")
                    if task:
                        text_parts.append(f"Task {i + 1}. {task}")
                elif isinstance(item, str):
                    text_parts.append(f"Task {i + 1}. {item}")

        deadlines = structured_data.get("deadlines", [])
        if deadlines:
            text_parts.append(f"Deadlines. {len(deadlines)} target milestones were recorded.")

        if not text_parts:
            text_parts.append(
                "Audio summary completed for processed meeting analysis."
            )

        full_text = " ".join(text_parts)

        # Determine output path — one file per (job, voice) pair so caching works
        audio_dir = os.path.join(settings.UPLOAD_DIR, "audio_summaries")
        os.makedirs(audio_dir, exist_ok=True)
        out_path = os.path.join(audio_dir, f"{job_id}_{voice}.mp3")

        # Generate audio with the selected regional accent
        tts = gTTS(text=full_text, lang="en", tld=tld, slow=False)
        tts.save(out_path)

        logger.info(
            f"Audio summary generated for job {job_id} | voice={voice} ({tld})"
        )
        return out_path

    except Exception as e:
        logger.error(f"Error generating TTS (voice={voice}): {e}")
        return None
