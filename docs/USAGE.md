# 🚀 Setup & Usage Guide

## Prerequisites

- **Python 3.10+** (Tested on Python 3.11/3.12)
- **Groq API Key** — Essential for STT (Whisper) and LLM (LLaMA) processing. Get one free at [console.groq.com](https://console.groq.com).
- **FFmpeg** — **Required** for processing files larger than 25MB and for duration extraction. 
  - Windows: `winget install ffmpeg`
  - macOS: `brew install ffmpeg`
  - Linux: `sudo apt install ffmpeg`

---

## Installation

### 1. Clone the Repository

```bash
git clone https://github.com/your-username/voice_intelligence_system_online.git
cd voice_intelligence_system_online
```

### 2. Create Virtual Environment

**Windows:**
```bash
python -m venv venv
.\venv\Scripts\activate
```

**macOS / Linux:**
```bash
python3 -m venv venv
source venv/bin/activate
```

### 3. Install Dependencies

```bash
pip install -r requirements.txt
```

### 4. Configure Environment

Create a `.env` file in the root directory:

```env
GROQ_API_KEY=gsk_your_key_here
DEBUG=False
API_KEY=your_optional_internal_key
```

### 5. Run the Application

```bash
python app.py
```

The server starts at **http://127.0.0.1:8000**

---

## How to Use

### Option 1: File Upload (Audio/Video)

1. Open the dashboard at **http://127.0.0.1:8000**
2. Drag and drop any audio or video file (MP3, WAV, MP4, WEBM, etc.) onto the upload card.
3. A live progress stream (SSE) will show the pipeline stages: **Upload → Transcribe → Classify → Extract → Validate**.
4. Once completed, the analysis results will appear automatically.
5. Supported formats: `.mp3, .wav, .m4a, .ogg, .flac, .webm, .mp4, .wma, .aac` (up to 200MB).

---

### Option 2: Active Recording (Screen/Audio)

1. **Screen Record:** Click 📹 to capture your screen, microphone, and internal system audio.
2. **Audio Meeting:** Click 🎤 to record only your microphone.
3. When finished, you can preview the recording and click **"Analyze Meeting"** to send it directly to the AI pipeline.

---

### Option 3: Semantic Meeting Search

1. Use the search bar at the top of the dashboard.
2. Type queries like "budget discussion" or "technical architecture meeting".
3. The system performs a vector search against the ChromaDB index to find relevant snippets from past meetings.
4. Click a result to view the full archived analysis.

---

## What You'll See

After processing, the dashboard provides:

| Section | What's In It |
|---|---|
| **Stats Bar** | Duration, word count, processing speed, and domain type. |
| **Executive Summary** | Quick 1-2 sentence briefing of the recording. |
| **Key Points** | Bulleted list of all important insights and statements. |
| **Action Items** | Specific tasks with assignees and priorities. |
| **Deadlines** | Time-sensitive commitments extracted from the audio. |
| **Events** | Meetings or appointments mentioned. |
| **Full Transcript** | The complete text transcription. |
| **Audio Summary** | A playable TTS summary provided by Google. |

**Exporting Results:**
- **Copy to Clipboard:** One-click copy for summaries and items.
- **Download JSON:** Get the full structured dataset for external use.
- **Audio Download:** Download the MP3 summary briefing.

---

### Option 4: Maintenance & Synchronization

If you have unprocessed or unindexed meetings in your history, you can batch-index them using the Neural Synchronizer:

1.  Activate your virtual environment (`.\venv\Scripts\activate` on Windows).
2.  Run the synchronization script from the project root:
    ```bash
    python workers/sync_history.py
    ```
3.  This will populate meeting titles (if missing) and index transcripts into **ChromaDB** for semantic search.

> [!TIP]
> **Troubleshooting `ModuleNotFoundError`**: If you see an error like `No module named 'sqlalchemy'`, ensure your virtual environment is active before running the script.

---

[← Back to README](../README.md) · [Previous: About](ABOUT.md) · [Next: API & Config →](API.md)
