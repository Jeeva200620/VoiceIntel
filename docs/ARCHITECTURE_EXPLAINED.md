# VoiceIntel Online — Architecture & Interview Cheat Sheet

## 1. The 30-Second Interview Pitch
> *"VoiceIntel Online is an AI meeting intelligence web app that runs 100% on the free tier. Users upload or record meeting audio on a **Vercel** frontend, which talks to a **FastAPI** backend on **Render**. **Groq Cloud** handles Speech-to-Text (`whisper-large-v3`) and structured analysis (`openai/gpt-oss-120b`), **Supabase PostgreSQL** stores users and jobs, **ChromaDB** powers per-user semantic search/RAG, and **Upstash Redis** handles live SSE progress, rate limiting, and LLM caching. Raw audio is deleted immediately after transcription, and PII/secrets are redacted before any LLM call."*

---

## 2. Every Folder in 1 Sentence

| Folder / File | Purpose |
| :--- | :--- |
| `app.py` | FastAPI entry point: initializes DB, attaches `slowapi` rate limiter, CORS, static files, and routers. |
| `api/` | HTTP endpoints: `routes.py` (upload, status, search, reports, TTS, `/health`), `auth_routes.py` (register/login/me/delete), `webhook_routes.py` (n8n integration). |
| `core/` | App-wide rules: `config.py` (env vars), `auth.py` (JWT, bcrypt, API key), `privacy.py` (PII/secret redaction), `rate_limiter.py` (proxy-aware `slowapi`), `logging_config.py`. |
| `database/` | `connection.py` (PostgreSQL pool + SQLite fallback) and `crud.py` (create/read/update/delete jobs). |
| `models/` | `database.py` (`jobs` table), `user.py` (`users` table), `schemas.py` (Pydantic validation for LLM JSON output). |
| `services/` | External & AI logic: `stt_service.py` (Groq Whisper), `llm_service.py` (Groq LLM + Redis cache), `rag_service.py` (ChromaDB + Postgres auto-hydration), `tts_service.py` (gTTS), `email_service.py` (Resend), `progress_service.py` (SSE state), `metrics_service.py`. |
| `workers/` | `audio_worker.py`: orchestrates the background pipeline (`STT -> PII Redact -> RAG -> LLM -> Index -> DB -> TTS/Email -> Delete Audio`). |
| `templates/` & `static/` | Frontend HTML (`index.html`, `login.html`, `account.html`, `settings.html`, `help.html`) and JS (`app.js`, `auth_guard.js`). |
| `tests/` & `scripts/` | Automated `pytest` suite (`tests/`) and live deployment smoke checker (`scripts/evaluate_live.py`). |

---

## 3. End-to-End Request Flow
1. **Upload:** Frontend sends audio + JWT `Bearer` token to `POST /upload` (size-checked, rate-limited, quota-checked).
2. **Background Pipeline (`FastAPI BackgroundTasks`):**
   - **Phase 1 (STT):** `stt_service.py` transcribes audio with Groq `whisper-large-v3`.
   - **Phase 2 (Privacy):** `core/privacy.py` masks emails, phone numbers, SSNs, cards, and API keys.
   - **Phase 3 (RAG):** `rag_service.py` queries **ChromaDB** filtered strictly by `user_id` for past meeting context.
   - **Phase 4 (LLM):** `llm_service.py` checks **Redis** cache (24h TTL), then calls Groq `openai/gpt-oss-120b` (with automatic JSON fallback) to extract executive summary, key points, action items, and deadlines.
   - **Phase 5 (Store & Cleanup):** Results save to **Supabase PostgreSQL**, chunks index into **ChromaDB**, and the raw audio file is **deleted immediately** in a `finally:` block.
3. **Live UI:** Browser polls `/stream/{job_id}` (SSE) or `/status/{job_id}` and renders results + 1-click Google Calendar links (`app.js`) + authenticated TTS audio & TXT report downloads.

---

## 4. Top Interview Questions & Answers

- **Why use PostgreSQL, ChromaDB, AND Redis?**
  - *PostgreSQL* is for structured relational data (`users`, `jobs`, ownership). *ChromaDB* is for vector similarity search (semantic meeting search & RAG). *Redis* is for fast ephemeral state (rate-limit counters, SSE progress, 24h LLM cache). Each solves a different problem.
- **What happens when Render's free ephemeral disk restarts?**
  - All permanent data is in Supabase PostgreSQL. On the next search/RAG call, `ensure_user_hydrated()` in `rag_service.py` automatically re-indexes that user's completed transcripts from PostgreSQL back into ChromaDB.
- **How do you protect confidential company/personal meeting audio?**
  - **5 layers:** (1) Zero Audio Retention (`os.remove` right after STT), (2) Pre-LLM/pre-RAG PII & secret redaction (`core/privacy.py`), (3) Strict JWT + `user_id` ownership checks on every endpoint & Chroma query, (4) Supabase Row Level Security (RLS), and (5) Right-to-Be-Forgotten (`DELETE /jobs/{id}`, `DELETE /auth/me`).
