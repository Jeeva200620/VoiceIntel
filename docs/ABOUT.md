# 📖 About VoiceIntel

## What Is It?

VoiceIntel is an AI-powered voice intelligence system. It takes audio and video input — meetings, lectures, interviews, conversations, screen recordings — and produces deep, structured analysis using a multi-stage AI pipeline.

It doesn't just transcribe. It **understands** the content and extracts actionable intelligence from it using state-of-the-art LLMs and vector memory.

---

## What Does It Do?

When you record a meeting or upload an audio/video file, VoiceIntel runs a **4-stage pipeline** in the background:

| Phase | What Happens | Technology |
|:---:|---|---|
| **1. Transcribe** | Converts speech to text with high accuracy. Automated chunking for large files. | Groq Cloud Whisper Large v3 |
| **2. Context** | Retrieves relevant info from past transcripts to ground the analysis. | ChromaDB / SentenceTransformers |
| **3. Analyze** | Runs 3-stage LLM analysis (Classify → Deep Extraction → Validation Pass) | Groq LLaMA 3.3 70B |
| **4. Index** | Indexes the new transcript for future semantic search retrieval. | ChromaDB |

---

## What You Get Back

Every analysis produces structured output with:

- **Executive Summary** — 1-2 sentence briefing.
- **Key Points** — All important insights, data points, and statements.
- **Action Items** — Tasks with assignees, deadlines, and priorities.
- **Deadlines** — All time-sensitive commitments mentioned.
- **Events** — Meetings, appointments, and scheduled activities.
- **Full Transcript** — The complete transcription.
- **Audio Summary** — A TTS audio briefing generated via Google TTS.
- **Domain Analysis** — Automatically identified category (Meeting, Lecture, Technical, etc.)

---

## Features

| Feature | Details |
|---|---|
| 📹 **Screen Recording** | Capture screen + mic + system audio directly from the browser. |
| 🎤 **Audio Meeting** | Record your mic and instantly upload for AI summarization. |
| 📂 **Large File Support** | Automatic audio splitting for files over 25MB (up to 200MB). |
| 🧠 **RAG Intelligence** | Pulls context from previous meetings to provide smarter insights. |
| 📚 **Semantic Search** | Instantly search past meetings by meaning using vector embeddings. |
| 📈 **SSE Progress Stream** | Real-time progress tracker via Server-Sent Events. |
| 💾 **Persistent Jobs** | SQLite database — results survive server restarts. |
| 📥 **Reports** | Downloadable JSON reports for every analysis. |
| 🔊 **Voice Summaries** | AI-generated audio summary for eyes-free briefing. |

---

## Tech Stack

| Layer | Technology |
|---|---|
| Backend | FastAPI (Python) |
| Database | SQLite + SQLAlchemy |
| Vector DB | ChromaDB + SentenceTransformers (`all-MiniLM-L6-v2`) |
| Speech-to-Text | Groq Cloud Whisper Large v3 |
| LLM | Groq Cloud LLaMA 3.3 70B Versatile |
| Text-to-Speech | Google Text-to-Speech (gTTS) |
| Audio Processing| Pydub + FFmpeg |
| Realtime Updates | Server-Sent Events (SSE) |
| Frontend | HTML5, Vanilla JavaScript, CSS |

---

## Architecture

```
   Browser (Screen Record / Meeting / Upload)
          │  (Upload & SSE Events)
          ▼
   ┌───────────────────────┐
   │    FastAPI Server     │
   │                       │
   │ REST Routes & SSE Stream
   │          │            │
   │  ┌──────▼──────────┐  │
   │  │ Background      │  │
   │  │ Worker Pipeline │  │
   │  │ (STT → RAG → LLM)│  │
   │  └──────┬───┬───┬───┘  │
   └─────────┼───┼───┼──────┘
             │   │   │
        SQLite ChromaDB Groq API
        (Jobs) (Vectors) (Cloud)
```

---

## Project Structure

```
├── app.py                  # Entry point
├── core/                   # Config, logging, security
├── api/                    # REST routes & SSE streams
├── services/               # STT, LLM, RAG, TTS services
├── workers/                # Background pipeline & sync tasks
│   ├── audio_worker.py     # Main processing logic
│   └── sync_history.py     # Batch synchronizer for existing data
├── models/                 # Pydantic schemas & DB models
├── database/               # SQL connection & CRUD logic
├── static/                 # Frontend assets (CSS/JS)
├── templates/              # HTML dashboard
└── docs/                   # Additional documentation
```

---

## Batch Synchronization

The system includes a batch utility located in `workers/sync_history.py` which can be used to synchronize existing database records with the vector storage (ChromaDB). This ensures that sessions processed manually or before the RAG system was fully online are indexed for semantic search and RAG-enhanced retrieval.

---

[← Back to README](../README.md) · [Next: Setup & Usage →](USAGE.md)
