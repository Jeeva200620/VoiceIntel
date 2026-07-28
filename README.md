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

**VoiceIntel** is a high-performance, asynchronous AI Voice Intelligence platform. It transcribes audio using Groq Cloud **Whisper Large v3**, extracts structured insights (action items, sentiment, decisions, key discussion points) via **Llama 3.3 70B**, performs historical context retrieval using **RAG Vector Search**, generates 1-click **Google Calendar** reminder events, and dispatches formatted HTML **Email Summaries**.

Designed for zero-lag background processing with **100% FREE cloud hosting** ($0/month operating cost).

---

## 🏗️ System Architecture

```mermaid
flowchart TD
    subgraph Client ["Client Layer"]
        UI["Web Dashboard (Vercel) / Telegram Bot"]
    end

    subgraph API ["API & Queue Layer"]
        FastAPI["FastAPI Web Server"]
        Redis["Upstash Redis Queue & SSE Stream"]
    end

    subgraph Workers ["Async Worker Layer"]
        STT["Whisper Large v3 (Groq Cloud STT)"]
        LLM["Llama 3.3 70B Multi-Stage Pipeline"]
        RAG["Vector RAG Memory (ChromaDB / Embeddings)"]
        TTS["gTTS Audio Briefing Generator"]
    end

    subgraph Integrations ["Integrations & Storage"]
        DB[(Supabase PostgreSQL)]
        Storage[(Cloudflare R2 Storage)]
        Email["Resend Email Summaries"]
        Calendar["Google Calendar Event Links"]
    end

    UI -->|REST / SSE| FastAPI
    FastAPI -->|Enqueue Jobs| Redis
    Redis -->|Process Jobs| STT
    STT --> RAG
    RAG --> LLM
    LLM --> TTS
    LLM --> Email
    LLM --> Calendar
    Workers --> DB
    Workers --> Storage
```

---

## ✨ Key Features

- **⚡ Lightning-Fast STT**: Powered by Groq Cloud Whisper Large v3 with automatic rate-limit backoff.
- **🎙️ Automatic Audio Chunking**: Split & process large audio files (up to 200MB) via FFmpeg.
- **🧠 3-Stage LLM Extraction**: Domain classification → Deep structured extraction → Self-validation pass.
- **🔍 Historical RAG Search**: Vector search across past transcripts using `sentence-transformers` embeddings (`all-MiniLM-L6-v2`).
- **📅 Google Calendar Integration**: Auto-generates 1-click Google Calendar reminder event URLs for extracted tasks.
- **✉️ Automated Email Notifications**: Dispatches responsive HTML summary emails via **Resend API**.
- **🔊 Audio Executive Briefings**: Generates downloadable MP3 audio summaries for listening on the go.
- **📡 Real-Time SSE Progress Bar**: Step-by-step progress tracking streamed directly to the browser.
- **🗄️ PostgreSQL & Alembic Versioning**: Dual PostgreSQL & SQLite support with Alembic database schema migrations.
- **🔒 JWT Authentication**: Secure bcrypt password hashing and token-based API authentication.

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
======================= 8 passed in 46.35s =======================
```

---

## 🌐 100% FREE Production Deployment Architecture

Deploy VoiceIntel to live production **completely FREE ($0/month)**:

| Component | Platform | Free Tier | Setup Guide |
| :--- | :--- | :--- | :--- |
| **Frontend** | **Vercel** | Unlimited Bandwidth | Connect GitHub repo & deploy `templates/` / client |
| **Backend API** | **Render.com** / **Koyeb** | Continuous Python Host | Set Start Command: `uvicorn app:app --port $PORT` |
| **Database** | **Supabase** / **Neon** | 500MB DB + pgvector | Set `DATABASE_URL=postgresql://...` |
| **Queue & SSE** | **Upstash Redis** | 10,000 req/day free | Set `REDIS_URL=rediss://...` |
| **Storage** | **Cloudflare R2** | 10GB Free Storage | Set `STORAGE_BACKEND=r2` |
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
├── app.py                  # FastAPI application entry point & routes mounting
├── core/                   # Security, auth, config & queue dispatching
│   ├── auth.py             # JWT token handling & bcrypt password hashing
│   ├── config.py           # Pydantic settings & environment validation
│   └── queue.py            # Async background task queue manager
├── api/                    # REST routes, auth routes, webhooks & SSE streams
├── services/               # Core intelligence services
│   ├── stt_service.py      # Groq Whisper API transcription & audio chunking
│   ├── llm_service.py      # Llama 3.3 70B structured extraction pipeline
│   ├── rag_service.py      # Vector DB embeddings & RAG context retrieval
│   ├── tts_service.py      # Executive audio briefing generator
│   ├── email_service.py    # Resend HTML email summary dispatch
│   └── calendar_service.py # Google Calendar event creation service
├── database/               # PostgreSQL connection pool & SQLAlchemy CRUD
├── models/                 # Pydantic request/response schemas & DB models
├── alembic/                # Database schema version control migrations
├── tests/                  # Pytest automated test suite (100% Passing)
├── templates/              # Jinja2 web dashboard templates
└── static/                 # CSS & JavaScript static assets
```

---

## 📄 License

Distributed under the **MIT License**. See `LICENSE` for details.

<div align="center">
  <sub>Built with ❤️ using FastAPI, Groq Cloud AI, Supabase, and Upstash.</sub>
</div>
