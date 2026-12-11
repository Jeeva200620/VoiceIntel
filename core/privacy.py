"""
Privacy & Confidentiality Utilities for VoiceIntel.

Provides pre-LLM and pre-RAG redaction of PII, credentials, and
configurable company-confidential terms so sensitive meeting data
is masked before leaving the backend or being indexed.
"""

import re
from typing import Iterable, Optional

_EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
_PHONE_RE = re.compile(r"(?<!\w)(?:\+?\d{1,3}[-.\s]?)?(?:\(?\d{3}\)?[-.\s]?\d{3}[-.\s]?\d{4})(?!\w)")
_SSN_RE = re.compile(r"\b\d{3}-\d{2}-\d{4}\b")
_CARD_RE = re.compile(r"\b(?:\d[ -]*?){13,19}\b")
_IPV4_RE = re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b")
_SECRET_RE = re.compile(
    r"\b(?:sk-[A-Za-z0-9_-]{12,}|gsk_[A-Za-z0-9_-]{12,}|AIza[0-9A-Za-z_-]{20,}|ghp_[A-Za-z0-9]{20,}|xox[baprs]-[A-Za-z0-9-]{10,})\b"
)
_BEARER_RE = re.compile(r"(?i)\bBearer\s+[A-Za-z0-9._\-]{12,}")


def redact_sensitive_text(
    text: str,
    custom_terms: Optional[Iterable[str]] = None,
) -> str:
    """Mask PII, API keys/tokens, and optional confidential terms in text.

    Args:
        text: Raw transcript or query text.
        custom_terms: Optional iterable of confidential keywords/phrases to mask.

    Returns:
        Redacted text safe for external LLM calls and vector indexing.
    """
    if not text:
        return text

    redacted = text
    redacted = _SECRET_RE.sub("[REDACTED_SECRET]", redacted)
    redacted = _BEARER_RE.sub("Bearer [REDACTED_TOKEN]", redacted)
    redacted = _EMAIL_RE.sub("[REDACTED_EMAIL]", redacted)
    redacted = _SSN_RE.sub("[REDACTED_SSN]", redacted)
    redacted = _CARD_RE.sub("[REDACTED_CARD]", redacted)
    redacted = _PHONE_RE.sub("[REDACTED_PHONE]", redacted)
    redacted = _IPV4_RE.sub("[REDACTED_IP]", redacted)

    if custom_terms:
        for term in custom_terms:
            cleaned = (term or "").strip()
            if cleaned:
                pattern = re.compile(re.escape(cleaned), re.IGNORECASE)
                redacted = pattern.sub("[REDACTED_CONFIDENTIAL]", redacted)

    return redacted
