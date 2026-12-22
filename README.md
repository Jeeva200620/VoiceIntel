<div align="center">

# 🎙️ VoiceIntel — AI Voice Intelligence System

**Transform Raw Audio & Meetings into Actionable Intelligence using Speech AI, ChromaDB RAG, & Multi-Stage LLM Pipelines.**

[![Python](https://img.shields.io/badge/Python-3.11+-3776AB?style=for-the-badge&logo=python&logoColor=white)](https://python.org)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.100+-009688?style=for-the-badge&logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com)
[![Groq](https://img.shields.io/badge/Groq-Cloud_AI-F50057?style=for-the-badge)](https://groq.com)
[![SQLite](https://img.shields.io/badge/SQLite-Local_DB-003B57?style=for-the-badge&logo=sqlite&logoColor=white)](https://sqlite.org)
[![ChromaDB](https://img.shields.io/badge/ChromaDB-Vector_RAG-FF6F00?style=for-the-badge)](https://trychroma.com)
[![Tests](https://img.shields.io/badge/Pytest-100%25_Passing-brightgreen?style=for-the-badge&logo=pytest&logoColor=white)](#-testing)

</div>

---

## 📌 Overview

**VoiceIntel** is a self-contained, local AI Voice Intelligence web application. It transcribes audio using Groq Cloud **Whisper Large v3**, redacts sensitive PII/secrets (`core/privacy.py`), extracts structured insights (executive summary, action items, key points, deadlines) via **Groq LLM (`openai/gpt-oss-120b`)**, performs per-user semantic search & RAG retrieval using **ChromaDB**, generates 1-click **Google Calendar** reminder links, and dispatches formatted HTML **Email Summaries** via Resend.

---

## 🏗️ System Architecture

```mermaid
flowchart TD
    subgraph Client ["Client Layer"]
        UI["Web Dashboard (http://127.0.0.1:8000)"]
    end

    subgraph API ["API & Security Layer"]
        FastAPI["FastAPI + JWT Auth + slowapi Rate Limiter"]
        BgTasks["FastAPI BackgroundTasks + SSE Stream"]
    end

    subgraph Workers ["Async Pipeline"]
        STT["Whisper Large v3 (Groq Cloud STT)"]
        Privacy["PII & Secret Redaction (Zero Audio Retention)"]
        LLM["Groq LLM (openai/gpt-oss-120b)"]
        RAG["ChromaDB Vector RAG (per-user isolation)"]
        TTS["gTTS Audio Briefing Generator"]
    end

    subgraph LocalStorage ["Local Storage & Integrations"]
        DB[(SQLite — data/voiceintel.db)]
        VDB[(ChromaDB — data/vectordb)]
        Email["Resend Email Summaries"]
        Calendar["Google Calendar Event Links"]
    end

    UI -->|REST / SSE| FastAPI
    FastAPI --> BgTasks
    BgTasks --> STT --> Privacy --> RAG --> LLM
    LLM --> TTS
    LLM --> Email
    UI --> Calendar
    RAG <--> VDB
    Workers --> DB
```

---

## ✨ Key Features

- **⚡ Fast Speech-to-Text**: Powered by Groq Cloud Whisper Large v3 with automatic rate-limit backoff.
- **🎙️ Automatic Audio Chunking**: Split & process large audio files (up to 200MB) via FFmpeg.
- **🧠 3-Stage LLM Extraction**: Domain classification (`openai/gpt-oss-20b`) → Deep structured extraction (`openai/gpt-oss-120b`) → Self-validation pass.
- **🔍 Per-User ChromaDB RAG**: Vector search across each user's past meeting transcripts persisted locally in `data/vectordb/`.
- **🛡️ Privacy & Zero Audio Retention**: Uploaded audio is deleted immediately after transcription; emails, phone numbers, SSNs, cards, and API keys are masked before LLM/RAG calls.
- **📅 1-Click Google Calendar Links**: Automatically builds Google Calendar reminder URLs for extracted action items right in the UI.
- **✉️ Automated Email Summaries**: Dispatches responsive HTML summary emails via **Resend API** (with safe log fallback if unset).
- **🔊 Audio Executive Briefings**: Generates downloadable MP3 audio summaries (`us`, `uk`, `au`) fetched with JWT auth.
- **📡 Real-Time SSE Progress & In-Memory Cache**: Live step-by-step progress tracking, `slowapi` rate limiting, and 24h LLM caching in memory.
- **🔒 Local SQLite + JWT Auth**: `bcrypt` password hashing, strict `user_id` ownership checks, and Right-to-Be-Forgotten (`DELETE /jobs/{id}`, `DELETE /auth/me`).

---

## ⚡ Quick Start (Local Development)

### 1. Clone & Setup Environment

```bash
git clone https://github.com/Jeeva200620/VoiceIntel.git
cd VoiceIntel

python -m venv venv

# Windows:
.\venv\Scripts\activate
# macOS/Linux:
source venv/bin/activate

pip install -r requirements.txt
```

### 2. Configure Environment

Copy `.env.example` to `.env` and insert your **Groq API key**:

```bash
cp .env.example .env
```

Edit `.env`:
```env
GROQ_API_KEY=gsk_your_groq_api_key_here
JWT_SECRET=your-random-32-character-secret-key
```

### 3. Run Application

```bash
.\venv\Scripts\python.exe app.py
```

Open your browser at **`http://127.0.0.1:8000`**!

---

## 🧪 Testing

Run the full `pytest` suite covering Auth, API Routes, Security/Isolation, PII Redaction, Progress, and Email logic:

```bash
.\venv\Scripts\python.exe -m pytest -v
```

Output:
```text
======================= 12 passed in 9.16s =======================
```

---

## ⚙️ Environment Variables Reference

| Variable | Required | Default | Description |
|---|:---:|---|---|
| `GROQ_API_KEY` | **Yes** | — | Groq Cloud API key (`gsk_...`) |
| `JWT_SECRET` | **Yes** | `voiceintel-change...` | JWT token signature secret |
| `RESEND_API_KEY` | No | — | Resend API key for email summaries |
| `PRIVACY_REDACT_PII` | No | `True` | Mask PII & secrets before LLM/RAG calls |
| `CONFIDENTIAL_TERMS` | No | — | Comma-separated custom confidential terms to mask |

---

## 📂 Directory Map

```
├── app.py                  # FastAPI application entry point & middleware
├── core/                   # Security, auth, privacy, rate limiting & config
│   ├── auth.py             # JWT token handling, bcrypt hashing & API key check
│   ├── config.py           # Pydantic settings & environment validation
│   ├── privacy.py          # Pre-LLM & pre-RAG PII/secret redaction
│   └── rate_limiter.py     # In-memory slowapi rate limiter
├── api/                    # REST routes, auth routes & SSE streams
├── services/               # Core intelligence services
│   ├── stt_service.py      # Groq Whisper API transcription & audio chunking
│   ├── llm_service.py      # Groq LLM structured extraction + in-memory cache
│   ├── rag_service.py      # Local ChromaDB vector DB (per-user isolation)
│   ├── tts_service.py      # Executive audio briefing generator
│   ├── email_service.py    # Resend HTML email summary dispatch
│   ├── progress_service.py # In-memory SSE job progress tracking
│   └── metrics_service.py  # Operational metrics summary
├── workers/                # Background audio processing pipeline
├── database/               # Local SQLite connection & SQLAlchemy CRUD
├── models/                 # Pydantic request/response schemas & DB models
├── tests/                  # Pytest automated test suite (12/12 passing)
├── templates/              # Web dashboard templates (index, account, login, settings, help)
└── static/                 # CSS & JavaScript static assets
```

---

## 📄 License

Distributed under the **MIT License**. See `LICENSE` for details.
