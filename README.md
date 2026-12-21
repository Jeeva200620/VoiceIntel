<div align="center">

# 🎙️ VoiceIntel — Enterprise AI Voice Intelligence System

**Transform Raw Audio & Meetings into Actionable Intelligence using Speech AI, RAG Memory, & Multi-Stage LLM Pipelines.**

[![Live Web Application](https://img.shields.io/badge/Live_Web_App-voiceintel--ai.vercel.app-4F46E5?style=for-the-badge&logo=vercel&logoColor=white)](https://voiceintel-ai.vercel.app)
[![Python](https://img.shields.io/badge/Python-3.11+-3776AB?style=for-the-badge&logo=python&logoColor=white)](https://python.org)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.100+-009688?style=for-the-badge&logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com)
[![Groq](https://img.shields.io/badge/Groq-Cloud_AI-F50057?style=for-the-badge)](https://groq.com)
[![PostgreSQL](https://img.shields.io/badge/PostgreSQL-Supabase-4169E1?style=for-the-badge&logo=postgresql&logoColor=white)](https://supabase.com)
[![Redis](https://img.shields.io/badge/Redis-Upstash-DC382D?style=for-the-badge&logo=redis&logoColor=white)](https://upstash.com)
[![Tests](https://img.shields.io/badge/Pytest-100%25_Passing-brightgreen?style=for-the-badge&logo=pytest&logoColor=white)](#-testing)

</div>

---

## 📌 Overview

**VoiceIntel** is a high-performance, asynchronous AI Voice Intelligence platform. It transcribes audio using Groq Cloud **Whisper Large v3**, redacts sensitive PII/secrets (`core/privacy.py`), extracts structured insights (executive summary, action items, key points, deadlines) via **Groq LLM (`openai/gpt-oss-120b`)**, performs tenant-isolated historical context retrieval using **ChromaDB** (auto-hydrated from **Supabase PostgreSQL**), generates 1-click **Google Calendar** reminder events, and dispatches formatted HTML **Email Summaries**.

Designed for zero-lag background processing with **100% FREE cloud hosting** (\$0/month operating cost).

---

## 🏗️ System Architecture

```mermaid
flowchart TD
    subgraph Client ["Client Layer"]
        UI["Web Dashboard (Vercel)"]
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

    subgraph Data ["Free-Tier Data & Integrations"]
        DB[(Supabase PostgreSQL + RLS)]
        Redis[(Upstash Redis Cache & Rate Limits)]
        Email["Resend Email Summaries"]
        Calendar["Google Calendar Event Links"]
    end

    UI -->|REST / SSE| FastAPI
    FastAPI --> BgTasks
    FastAPI --> Redis
    BgTasks --> STT --> Privacy --> RAG --> LLM
    LLM --> TTS
    LLM --> Email
    LLM --> Calendar
    RAG <--> DB
    Workers --> DB
```

---

## ✨ Key Features

- **⚡ Lightning-Fast STT**: Powered by Groq Cloud Whisper Large v3 with automatic rate-limit backoff.
- **🎙️ Automatic Audio Chunking**: Split & process large audio files (up to 200MB) via FFmpeg.
- **🧠 3-Stage LLM Extraction**: Domain classification (`openai/gpt-oss-20b`) → Deep structured extraction (`openai/gpt-oss-120b`) → Self-validation pass.
- **🔍 Tenant-Isolated ChromaDB RAG**: Vector search across each user's past transcripts using ChromaDB's lightweight ONNX embeddings, auto-hydrated from PostgreSQL on restart.
- **🛡️ Privacy & Zero Audio Retention**: Uploaded audio is deleted immediately after transcription; emails, phones, SSNs, cards, and API keys are masked before LLM/RAG calls.
- **📅 Google Calendar Integration**: Auto-generates 1-click Google Calendar reminder event URLs for extracted tasks.
- **✉️ Automated Email Notifications**: Dispatches responsive HTML summary emails via **Resend API**.
- **🔊 Audio Executive Briefings**: Generates downloadable MP3 audio summaries (`us`, `uk`, `au`) fetched with JWT auth.
- **📡 Real-Time SSE Progress & Redis Caching**: Live progress tracking, `slowapi` rate limiting, and 24h LLM caching backed by Upstash Redis (with in-memory fallback).
- **🔒 JWT Auth & Supabase RLS**: `bcrypt` password hashing, strict `user_id` ownership checks, Right-to-Be-Forgotten (`DELETE /jobs/{id}`, `DELETE /auth/me`), and Supabase Row Level Security.

---

## ⚡ Quick Start (Local Development)

### 1. Clone & Setup Environment

```bash
# Clone the repository
git clone https://github.com/your-username/voice-intelligence-system.git
cd voice-intelligence-system

# Create virtual environment
python -m venv venv

# Activate virtual environment
# On Windows:
.\venv\Scripts\activate
# On macOS/Linux:
source venv/bin/activate

# Install dependencies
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
python app.py
```

Open your browser at **`http://127.0.0.1:8000`** to view the live dashboard!

---

## 🧪 Testing

Run the full `pytest` suite covering Auth, API Routes, Queue Progress, Email, and Calendar logic:

```bash
python -m pytest -v
```

Output:
```text
======================= 15 passed in 18.17s =======================
```

To verify a live deployment (health, auth, tenant isolation, and rate limiting):
```bash
python scripts/evaluate_live.py --url https://voiceintel-n6x6.onrender.com
```

---

## 🌐 100% FREE Production Deployment Architecture

Deploy VoiceIntel to live production **completely FREE ($0/month)**:

| Component | Platform | Free Tier | Setup Guide |
| :--- | :--- | :--- | :--- |
| **Frontend** | **Vercel** | Unlimited Bandwidth | Connect GitHub repo & deploy `templates/` / client |
| **Backend API** | **Render.com** | Free Web Service (Python 3.11.11) | Set Start Command: `uvicorn app:app --host 0.0.0.0 --port $PORT` |
| **Database** | **Supabase** | 500MB PostgreSQL + RLS | Set `DATABASE_URL=postgresql://...` |
| **Vector DB** | **ChromaDB** | Embedded ONNX + Postgres Auto-Hydration | Persists across restarts via Supabase |
| **Cache & Rate Limits** | **Upstash Redis** | Free Serverless Redis | Set `REDIS_URL=rediss://...` |
| **Emails** | **Resend** | 3,000 emails/month | Set `RESEND_API_KEY=re_...` |

---

## ⚙️ Environment Variables Reference

| Variable | Required | Default | Description |
|---|:---:|---|---|
| `GROQ_API_KEY` | **Yes** | — | Groq Cloud API key (`gsk_...`) |
| `JWT_SECRET` | **Yes** | `voiceintel-change...` | JWT token signature secret |
| `DATABASE_URL` | No | `sqlite:///./data/voiceintel.db` | PostgreSQL connection string |
| `REDIS_URL` | No | `redis://localhost:6379/0` | Upstash / Redis broker connection URL |
| `RESEND_API_KEY` | No | — | Resend API key for email summaries |
| `ALLOWED_CORS_ORIGINS` | No | `*` | Allowed CORS origins (e.g. `https://your-app.vercel.app`) |

---

## 📂 Directory Map

```
├── app.py                  # FastAPI application entry point & middleware
├── core/                   # Security, auth, privacy, rate limiting & config
│   ├── auth.py             # JWT token handling & bcrypt password hashing
│   ├── config.py           # Pydantic settings & environment validation
│   ├── privacy.py          # Pre-LLM & pre-RAG PII/secret redaction
│   └── rate_limiter.py     # Proxy-aware slowapi rate limiter (Redis/memory)
├── api/                    # REST routes, auth routes, webhooks & SSE streams
├── services/               # Core intelligence services
│   ├── stt_service.py      # Groq Whisper API transcription & audio chunking
│   ├── llm_service.py      # Groq LLM structured extraction + Redis cache
│   ├── rag_service.py      # ChromaDB vector DB & PostgreSQL auto-hydration
│   ├── tts_service.py      # Executive audio briefing generator
│   ├── email_service.py    # Resend HTML email summary dispatch
│   └── calendar_service.py # Google Calendar event creation service
├── workers/                # Background audio processing pipeline
├── database/               # PostgreSQL connection pool & SQLAlchemy CRUD
├── models/                 # Pydantic request/response schemas & DB models
├── scripts/                # Live deployment evaluation (evaluate_live.py)
├── tests/                  # Pytest automated test suite (15/15 passing)
├── templates/              # Web dashboard templates (index, account, login, settings)
└── static/                 # CSS & JavaScript static assets
```

---

## 📄 License

Distributed under the **MIT License**. See `LICENSE` for details.

<div align="center">
  <sub>Built with ❤️ using FastAPI, Groq Cloud AI, Supabase, and Upstash.</sub>
</div>
