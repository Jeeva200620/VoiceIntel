"""
LLM Analysis Service — Transcript analysis pipeline using Groq Cloud API.

v3.0 Changes:
  - In-memory caching
  - tenacity retry with exponential backoff on _call_llm
  - Faster model (8B) for domain classification (Stage 1)
  - Token reduction via context truncation
"""

import json
import hashlib
import logging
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
from models.schemas import StructuredOutput

logger = get_logger("llm")


# ─── Analysis Cache (Redis + In-Memory Fallback) ─────────────

_analysis_cache = {}
CACHE_TTL = 86400  # 24 hours


def _get_cache_redis():
    """Return a connected Redis client if REDIS_URL is available, else None."""
    from services.progress_service import _get_redis_client
    return _get_redis_client()


def _get_cached_analysis(transcript_hash: str) -> dict | None:
    """Check Redis (if connected) then memory cache for a previously analyzed transcript."""
    r = _get_cache_redis()
    if r:
        try:
            raw = r.get(f"voiceintel:llm:{transcript_hash}")
            if raw:
                return json.loads(raw)
        except Exception as e:
            logger.warning(f"Redis cache get failed ({e}), checking memory cache.")
    return _analysis_cache.get(transcript_hash)


def _set_cached_analysis(transcript_hash: str, result: dict):
    """Store analysis result in Redis (24h TTL) and memory cache."""
    serializable = dict(result)
    if "structured_data" in serializable:
        sd = serializable["structured_data"]
        if hasattr(sd, "model_dump"):
            serializable["structured_data"] = sd.model_dump()
        elif hasattr(sd, "dict"):
            serializable["structured_data"] = sd.dict()

    payload_json = json.dumps(serializable, default=str)
    _analysis_cache[transcript_hash] = json.loads(payload_json)

    r = _get_cache_redis()
    if r:
        try:
            r.setex(f"voiceintel:llm:{transcript_hash}", CACHE_TTL, payload_json)
        except Exception as e:
            logger.warning(f"Redis cache set failed ({e}).")


def _hash_transcript(transcript: str) -> str:
    """Generate a stable hash for a transcript string."""
    return hashlib.sha256(transcript.encode("utf-8")).hexdigest()


# ─── Health Check ────────────────────────────────────────────

def check_llm_health() -> dict:
    """Check LLM availability for the /health endpoint."""
    result = {"llm_mode": "cloud", "status": "unknown"}
    try:
        client = Groq(api_key=settings.GROQ_API_KEY)
        client.chat.completions.create(
            model=settings.LLM_MODEL,
            messages=[{"role": "user", "content": "ping"}],
            max_tokens=1,
        )
        result["status"] = "healthy"
        result["model"] = settings.LLM_MODEL
    except Exception as e:
        result["status"] = f"error: {e}"
    return result


# ─── Retryable Exceptions ───────────────────────────────────

_retryable_exceptions = [ConnectionError, TimeoutError, OSError]
try:
    from groq import RateLimitError, APIStatusError, APIConnectionError
    _retryable_exceptions.extend([RateLimitError, APIStatusError, APIConnectionError])
except ImportError:
    pass


# ─── LLM Call Function (with retry) ─────────────────────────

FALLBACK_MODELS = ["openai/gpt-oss-120b", "openai/gpt-oss-20b", "qwen/qwen3.8-27b"]


def _call_gemini_fallback(system_prompt: str, user_prompt: str, json_mode: bool = True) -> str:
    """Optional free-tier Gemini API fallback when Groq is unavailable or rate-limited."""
    import requests
    url = (
        f"https://generativelanguage.googleapis.com/v1beta/models/"
        f"{settings.GEMINI_MODEL}:generateContent?key={settings.GEMINI_API_KEY}"
    )
    payload = {
        "systemInstruction": {"parts": [{"text": system_prompt}]},
        "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
        "generationConfig": {"temperature": 0.1},
    }
    if json_mode:
        payload["generationConfig"]["responseMimeType"] = "application/json"

    resp = requests.post(url, json=payload, timeout=settings.LLM_TIMEOUT)
    resp.raise_for_status()
    data = resp.json()
    return data["candidates"][0]["content"]["parts"][0]["text"]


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
def _extract_json_text(text: str) -> str:
    """Extract clean JSON object text from a model response that may include markdown fences."""
    if not text:
        return "{}"
    cleaned = text.strip()
    if cleaned.startswith("```"):
        lines = cleaned.splitlines()
        if lines and lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        cleaned = "\n".join(lines).strip()
    start = cleaned.find("{")
    end = cleaned.rfind("}")
    if start != -1 and end != -1 and end >= start:
        return cleaned[start:end + 1]
    return cleaned


def _call_llm(
    system_prompt: str,
    user_prompt: str,
    json_mode: bool = True,
    model: str = None,
    max_tokens: int = 8000,
) -> str:
    """Call Groq Cloud LLM with automatic JSON-mode retry and model fallback."""
    client = Groq(api_key=settings.GROQ_API_KEY)
    primary = model or settings.LLM_MODEL
    target_models = [primary] + [m for m in FALLBACK_MODELS if m != primary]

    last_error = None
    for m in target_models:
        base_kwargs = {
            "model": m,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt}
            ],
            "temperature": 0.1,
            "max_tokens": max_tokens,
            "timeout": settings.LLM_TIMEOUT,
        }

        kwargs = dict(base_kwargs)
        if json_mode:
            kwargs["response_format"] = {"type": "json_object"}

        try:
            completion = client.chat.completions.create(**kwargs)
            content = completion.choices[0].message.content or ""
            logger.info(f"LLM completed successfully using model '{m}'")
            return _extract_json_text(content) if json_mode else content
        except Exception as e:
            err_msg = str(e).lower()
            if json_mode and ("json_validate_failed" in err_msg or "failed to validate json" in err_msg):
                logger.warning(f"Groq json_object validation failed on '{m}'; retrying without response_format...")
                try:
                    completion = client.chat.completions.create(**base_kwargs)
                    content = completion.choices[0].message.content or ""
                    extracted = _extract_json_text(content)
                    json.loads(extracted)
                    logger.info(f"LLM completed without response_format using model '{m}'")
                    return extracted
                except Exception as retry_err:
                    last_error = retry_err
                    continue
            if (
                "429" in err_msg
                or "rate limit" in err_msg
                or "tokens per day" in err_msg
                or "404" in err_msg
                or "model_not_found" in err_msg
            ):
                logger.warning(f"Groq model '{m}' unavailable/rate-limited. Falling back to next model...")
                last_error = e
                continue
            else:
                raise e

    if settings.GEMINI_API_KEY:
        logger.warning("All Groq models failed; falling back to Gemini API.")
        return _call_gemini_fallback(system_prompt, user_prompt, json_mode=json_mode)

    if last_error:
        raise last_error


# ─── Transcript Chunking ─────────────────────────────────────

def _chunk_transcript(transcript: str, max_chars: int = 12000) -> list:
    """Break transcript into LLM-friendly chunks if too long."""
    if len(transcript) <= max_chars:
        return [transcript]

    words = transcript.split()
    chunks = []
    current = []
    current_len = 0

    for word in words:
        if current_len + len(word) + 1 > max_chars:
            chunks.append(" ".join(current))
            current = [word]
            current_len = len(word)
        else:
            current.append(word)
            current_len += len(word) + 1

    if current:
        chunks.append(" ".join(current))

    return chunks


# ─── 3-Stage Analysis Pipeline ───────────────────────────────

def stage1_classify_domain(transcript: str) -> str:
    """Stage 1: Classify the transcript domain/type.

    Uses the faster 8B model since classification is a simple task.
    """
    sample = transcript[:3000]

    system_prompt = "You are a transcript domain classifier. Respond ONLY with a JSON object."
    user_prompt = f"""Classify this transcript into exactly one domain.

Transcript sample:
{sample}

Respond with JSON:
{{"domain": "Meeting|Lecture|Medical|Legal|Support|Technical|Casual|Interview|Conference|Workshop"}}"""

    result = _call_llm(
        system_prompt,
        user_prompt,
        model=settings.LLM_MODEL_FAST,  # Use fast 8B model for classification
        max_tokens=50,                    # Classification needs very few tokens
    )
    parsed = json.loads(result)
    return parsed.get("domain", "Casual")


def stage2_deep_extraction(transcript: str, domain: str, context: list = None) -> dict:
    """Stage 2: Perform deep multi-dimensional extraction.
    For long transcripts, processes in chunks and merges results.
    """
    # Truncate context to reduce token usage
    context_text = "\n".join(context[:3])[:2000] if context else "No prior context available."
    chunks = _chunk_transcript(transcript)

    if len(chunks) == 1:
        return _extract_single(chunks[0], domain, context_text)
    else:
        all_results = []
        for i, chunk in enumerate(chunks):
            logger.info(f"Analyzing chunk {i+1}/{len(chunks)}...")
            result = _extract_single(chunk, domain, context_text)
            all_results.append(result)
        return _merge_extractions(all_results)


def _extract_single(transcript_chunk: str, domain: str, context_text: str) -> dict:
    """Extract structured data from a single transcript chunk."""

    system_prompt = f"""You are an expert {domain} transcript analyst. Your job is to deeply analyze transcripts and extract every possible piece of actionable intelligence.

You MUST be thorough and extract ALL relevant information. Do NOT skip or summarize loosely. Be specific about names, dates, numbers, and commitments."""

    user_prompt = f"""Analyze this {domain} transcript in extreme detail.

Previous context: {context_text}

TRANSCRIPT:
{transcript_chunk}

Extract ALL of the following into a JSON object. Be exhaustive — capture every detail:

{{
  "executive_summary": "1-2 sentence executive briefing for someone who has 10 seconds to read",
  "key_points": ["Every important point, insight, data point, or statement made - be thorough, list at least 5-10"],
  "deadlines": [
    {{
      "description": "What needs to be done",
      "due_date": "When it's due (extract exact date/time if mentioned)",
      "responsible_person": "Who is responsible",
      "priority": "high|medium|low"
    }}
  ],
  "action_items": [
    {{
      "task": "Specific task to be done",
      "assignee": "Person responsible",
      "deadline": "When it needs to be done",
      "priority": "high|medium|low",
      "status": "pending"
    }}
  ],
  "events": [
    {{
      "title": "Event or meeting name",
      "date": "Date mentioned",
      "time": "Time mentioned",
      "location": "Location if mentioned",
      "attendees": ["People who should attend"]
    }}
  ],
  "meeting_type": "Classify as one of: discussion, decision, brainstorming, presentation, review, standup",
  "total_actions": 0,
  "decisions_detected": false
}}

IMPORTANT:
- Extract EVERYTHING. For a 30-60 minute transcript, you should have many items in each category. Do NOT leave arrays empty if there is relevant content.
- meeting_type: Classify the overall nature of this conversation.
- total_actions: Count the total number of action items extracted.
- decisions_detected: Set to true if any clear decision was made during the conversation."""

    result = _call_llm(system_prompt, user_prompt)
    return json.loads(result)


def _merge_extractions(results: list) -> dict:
    """Merge multiple chunk extractions into a single comprehensive result."""
    merged = {
        "executive_summary": "",
        "key_points": [],
        "deadlines": [],
        "action_items": [],
        "events": [],
        "meeting_type": "discussion",
        "total_actions": 0,
        "decisions_detected": False,
    }

    exec_summaries = []

    for r in results:
        exec_summaries.append(r.get("executive_summary", ""))
        for key in ["key_points", "deadlines", "action_items", "events"]:
            items = r.get(key, [])
            if isinstance(items, list):
                merged[key].extend(items)
        # Use the most specific meeting_type found
        if r.get("meeting_type") and r["meeting_type"] != "discussion":
            merged["meeting_type"] = r["meeting_type"]
        merged["total_actions"] += r.get("total_actions", 0)
        if r.get("decisions_detected"):
            merged["decisions_detected"] = True

    merged["executive_summary"] = " ".join(exec_summaries)

    return merged


def stage3_validate_and_fix(raw_data: dict) -> dict:
    """Stage 3: Validate extracted JSON and fix any issues."""
    system_prompt = "You are a JSON data validator. Fix any malformed data and ensure consistency."

    user_prompt = f"""Review and fix this extracted data. Ensure:
1. All dates are in readable format
2. All priorities are exactly: high, medium, or low
3. Remove any duplicate entries

Input data:
{json.dumps(raw_data, indent=2)}

Return the corrected JSON with the exact same schema."""

    result = _call_llm(system_prompt, user_prompt)
    return json.loads(result)


def analyze_transcript(transcript: str, context: list = None) -> dict:
    """Full 3-stage analysis pipeline with in-memory caching.
    Stage 1: Domain Classification (fast 8B model)
    Stage 2: Deep Structured Extraction (70B model)
    Stage 3: Validation & Correction (70B model)
    """
    # Check cache
    transcript_hash = _hash_transcript(transcript)
    cached = _get_cached_analysis(transcript_hash)
    if cached:
        logger.info("Cache HIT — returning cached analysis result")
        # Reconstruct StructuredOutput from cached dict
        if isinstance(cached.get("structured_data"), dict):
            cached["structured_data"] = StructuredOutput(**cached["structured_data"])
        return cached

    logger.info("Cache MISS — running full LLM analysis pipeline")

    logger.info("Stage 1: Classifying domain...")
    domain = stage1_classify_domain(transcript)
    logger.info(f"Domain classified as: {domain}")

    logger.info("Stage 2: Deep extraction...")
    raw_extraction = stage2_deep_extraction(transcript, domain, context)

    logger.info("Stage 3: Validation pass...")
    try:
        validated = stage3_validate_and_fix(raw_extraction)
    except Exception as e:
        logger.warning(f"Validation pass failed, using raw extraction: {e}")
        validated = raw_extraction

    # Build structured output (including meeting intelligence fields)
    structured = StructuredOutput(
        executive_summary=validated.get("executive_summary", ""),
        key_points=validated.get("key_points", []),
        deadlines=validated.get("deadlines", []),
        action_items=validated.get("action_items", []),
        events=validated.get("events", []),
        meeting_type=validated.get("meeting_type", "discussion"),
        total_actions=validated.get("total_actions", 0),
        decisions_detected=validated.get("decisions_detected", False),
    )

    result = {
        "domain": domain,
        "structured_data": structured
    }

    # Store in Redis cache
    _set_cached_analysis(transcript_hash, result)
    logger.info("Analysis result cached in Redis")

    return result


# ─── Live Meeting Summarization ──────────────────────────────

def live_meeting_summarization(
    running_summary: str,
    transcript_chunk: str,
    meeting_title: str,
    date: str,
    participants: list
) -> dict:
    """Live Meeting Summarization: Analyze live transcript segments and update incrementally."""
    system_prompt = (
        "You are a real-time meeting intelligence assistant. Continuously analyze new transcript segments "
        "and update the meeting summary. Focus only on new information and avoid repeating previous content.\n\n"
        "RULES:\n"
        "- Only analyze the new transcript chunk.\n"
        "- Do not repeat previously summarized information.\n"
        "- Extract decisions and action items when mentioned.\n"
        "- Keep responses concise and structured.\n"
        "- Return strictly valid JSON."
    )

    participants_str = ", ".join(participants) if participants else "Unknown"

    user_prompt = f"""
Input Data:

Previous Summary:
{running_summary}

Meeting Metadata:
- Title: {meeting_title}
- Date: {date}
- Participants: {participants_str}

New Transcript Chunk:
{transcript_chunk}

Respond EXCLUSIVELY with valid JSON matching this exact output schema:
{{
  "summary_update": "string",
  "key_points": [
    "string"
  ],
  "decisions_detected": [
    "string"
  ],
  "action_items": [
    {{
      "task": "string",
      "assigned_to": "string or unknown",
      "deadline": "YYYY-MM-DD or unknown"
    }}
  ]
}}
"""
    result = _call_llm(system_prompt, user_prompt, json_mode=True)
    return json.loads(result)


def speaker_analysis(
    meeting_title: str,
    date: str,
    transcript: str
) -> dict:
    """Speaker Analysis: Interpret transcripts with speaker labels and extract structured insights."""
    system_prompt = (
        "You are an AI meeting analyst that interprets transcripts with speaker labels "
        "and extracts structured insights.\n\n"
        "RULES:\n"
        "- Identify contributions from each speaker.\n"
        "- Detect action items and who is responsible.\n"
        "- Extract deadlines and time references.\n"
        "- Detect decisions made during the meeting.\n"
        "- Return strictly valid JSON."
    )

    user_prompt = f"""
Input Data:

Meeting Metadata:
- Title: {meeting_title}
- Date: {date}

Transcript:
{transcript}

Respond EXCLUSIVELY with valid JSON matching this exact output schema:
{{
  "speakers": [
    {{
      "speaker_id": "string",
      "key_contributions": [
        "string"
      ]
    }}
  ],
  "action_items": [
    {{
      "task": "string",
      "assigned_to": "speaker_id or unknown",
      "deadline": "YYYY-MM-DD or unknown",
      "priority": "high | medium | low"
    }}
  ],
  "decisions": [
    "string"
  ],
  "discussion_topics": [
    "string"
  ]
}}
"""
    result = _call_llm(system_prompt, user_prompt, json_mode=True)
    return json.loads(result)
