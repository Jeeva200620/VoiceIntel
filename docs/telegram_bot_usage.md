# VoiceIntel Telegram Bot Documentation

## Overview
The VoiceIntel Telegram Bot provides an automated interface to process audio files, conduct AI-level analysis, query historical meeting context, and interact directly with the VoiceIntel AI through a Telegram chat. You can run the bot in two ways:
1. **Standalone Python Bot (Recommended for local dev):** A lightweight script that connects directly to the core application via polling. No additional software required.
2. **n8n Cloud Webhook Integration:** A modular integration designed for scalable deployments via the visual n8n workflow platform.

---

## 🐍 Option 1: Standalone Python Bot 

This is the recommended approach for development and environments where localhost tunneling isn't practical.

### Setup and Running
1. Get a **Bot Token** from `@BotFather` on Telegram.
2. Open your project's `.env` file and set the `TELEGRAM_BOT_TOKEN` property.
3. Activate your virtual environment and start the bot:
   ```powershell
   .\venv\Scripts\python.exe bot\telegram_bot.py
   ```

### Features (Python approach)
- **Automatic Polling:** Listens for your messages in real time.
- **Audio & Voice Processing:** Drop a `.wav`/`.mp3` snippet or send a voice message, and it triggers the complete VoiceIntel 4-stage background pipeline (STT → Context Retrieval → Deep LLM Analysis → Vector Indexing).
- **Semantical Search:** Type `/search <query>` to search past meetings.
- **Direct AI Chat:** Type any text to chat directly with VoiceIntel's Executive AI persona.
- **Status check:** Type `/status <job_id>` to check processing status or retrieve the final result.

---

## ☁️ Option 2: n8n Cloud Webhook Workflow

If you want visual automation, logging, and external interconnectivity, switch to the n8n Workflow backend.

### Setup and Running
1. Add the `N8N_WEBHOOK_URL` in your `.env` file pointing to your n8n cloud webhook endpoint.
2. Import `bot\voiceintel_telegram_workflow.json` into your [n8n Cloud Editor](https://app.n8n.cloud).
3. Update specific node references for your `Telegram API` and `Groq API` credentials.
4. Because the n8n application is remote, map your local pipeline to the web by running:
   ```powershell
   ngrok http 8000
   ```
   (and update your n8n HTTP Request nodes to route traffic to the resulting ngrok URL).
5. Expose your endpoints heavily dependent on `api\webhook_routes.py` by starting the main API:
   ```powershell
   python app.py
   ```

**⚠️ Important:** Always avoid running the *Standalone Python Bot* whilst your *n8n Telegram webhook trigger* is active—Telegram prevents a single bot from utilizing webhooks and polling simultaneously!

---

## 📂 Implementation Details

### File Structure Map
* **`bot/telegram_bot.py`**: Controls all Telegram routing, user experience, message handling, and direct python integration with `workers` and `crud`.
* **`bot/voiceintel_telegram_workflow.json`**: Visual representation structure for exporting/importing logic steps within the n8n automation ecosystem.
* **`api/webhook_routes.py`**: Holds specific routes exposed for n8n to drop `.wav`/`.mp3` files, triggering `process_audio_pipeline()`.
* **`workers/audio_worker.py`**: Houses the core processing and contains the `_notify_n8n()` hook, firing back to the `N8N_WEBHOOK_URL` with updates/failures on completion.

### Integration Flow (Voice Audio)
1. **Trigger:** User sends audio payload to bot.
2. **Download:** The bot downloads it locally directly via `context.bot.get_file()` or n8n POST request to `/webhook/upload-from-url`. 
3. **Queue:** The UUID is instantiated in DB via SQLAlchemy.
4. **Pipeline:** The worker transcribes using Groq Whisper, uses `query_context()` via Vector memory, maps structured data out with LLaMA architecture, and indexes new chunks directly back to ChromaDB.
5. **Release:** Results get published formatted back asynchronously or stored until the polling workflow catches the ping.
