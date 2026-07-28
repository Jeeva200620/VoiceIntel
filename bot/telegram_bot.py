"""
VoiceIntel Telegram Bot — Standalone Python bot.
Connects directly to VoiceIntel's backend services.

Features:
  🎤 Voice/Audio messages → Full AI pipeline (STT → RAG → LLM → Index)
  🔍 /search <query>     → Semantic search across past meetings
  💬 Text messages        → AI chat with VoiceIntel intelligence
  📊 /status <job_id>    → Check job processing status
  ℹ️  /start, /help       → Welcome & help messages

Usage:
  python telegram_bot.py
"""

import os
import sys
import json
import uuid
import shutil
import asyncio
import logging
from datetime import datetime, timezone

from telegram import Update, BotCommand
from telegram.ext import (
    Application,
    CommandHandler,
    MessageHandler,
    filters,
    ContextTypes,
)
from telegram.constants import ParseMode, ChatAction

# ─── Setup paths so VoiceIntel modules can be imported ─────
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from core.config import settings
from core.logging_config import setup_logging, get_logger
from database.connection import init_db, SessionLocal
from database import crud
from services.stt_service import transcribe_audio
from services.llm_service import analyze_transcript, check_llm_health
from services.rag_service import index_transcript, query_context, search_meetings
from workers.audio_worker import process_audio_pipeline

setup_logging(debug=settings.DEBUG)
logger = get_logger("telegram_bot")

# ─── Bot Configuration ─────────────────────────────────────

BOT_TOKEN = settings.TELEGRAM_BOT_TOKEN
VOICEINTEL_URL = "http://127.0.0.1:8000"

if not BOT_TOKEN:
    print("ERROR: TELEGRAM_BOT_TOKEN is not set in .env")
    print("   Get your bot token from @BotFather on Telegram")
    sys.exit(1)


# ─── Helper: Format job results for Telegram ──────────────

def format_job_result(job) -> str:
    """Format a completed job into a rich Telegram message."""
    structured = job.structured_data or {}
    lines = []

    lines.append("🧠 <b>VoiceIntel Analysis Complete</b>")
    lines.append("━━━━━━━━━━━━━━━━━━━━━━")

    if job.domain:
        lines.append(f"📂 <b>Domain:</b> {job.domain}")

    if job.duration_seconds:
        mins = int(job.duration_seconds // 60)
        secs = int(job.duration_seconds % 60)
        lines.append(f"⏱ <b>Duration:</b> {mins}m {secs}s  |  📝 {job.word_count or 0} words")

    lines.append("")

    # Executive Summary
    summary = structured.get("executive_summary", "")
    if summary:
        lines.append("📋 <b>Executive Summary</b>")
        lines.append(f"{_escape(summary)}")
        lines.append("")

    # Key Points
    key_points = structured.get("key_points", [])
    if key_points:
        lines.append("🔑 <b>Key Points</b>")
        for i, point in enumerate(key_points[:8], 1):
            if isinstance(point, dict):
                point = point.get("text", point.get("point", str(point)))
            lines.append(f"  {i}. {_escape(str(point))}")
        if len(key_points) > 8:
            lines.append(f"  ... and {len(key_points) - 8} more")
        lines.append("")

    # Action Items
    action_items = structured.get("action_items", [])
    if action_items:
        lines.append("✅ <b>Action Items</b>")
        for item in action_items[:6]:
            if isinstance(item, dict):
                task = item.get("task", item.get("description", str(item)))
                assignee = item.get("assignee", "")
                deadline = item.get("deadline", "")
                line = f"  • {_escape(str(task))}"
                if assignee:
                    line += f" → {_escape(str(assignee))}"
                if deadline:
                    line += f" (by {_escape(str(deadline))})"
                lines.append(line)
            else:
                lines.append(f"  • {_escape(str(item))}")
        if len(action_items) > 6:
            lines.append(f"  ... and {len(action_items) - 6} more")
        lines.append("")

    # Deadlines
    deadlines = structured.get("deadlines", [])
    if deadlines:
        lines.append("📅 <b>Deadlines</b>")
        for d in deadlines[:5]:
            if isinstance(d, dict):
                desc = d.get("description", d.get("text", str(d)))
                date = d.get("date", "")
                lines.append(f"  🔸 {_escape(str(desc))} — {_escape(str(date))}")
            else:
                lines.append(f"  🔸 {_escape(str(d))}")
        lines.append("")

    # Events
    events = structured.get("events", [])
    if events:
        lines.append("📆 <b>Events</b>")
        for e in events[:5]:
            if isinstance(e, dict):
                title = e.get("title", e.get("name", str(e)))
                date = e.get("date", e.get("time", ""))
                lines.append(f"  📌 {_escape(str(title))} — {_escape(str(date))}")
            else:
                lines.append(f"  📌 {_escape(str(e))}")
        lines.append("")

    # Transcript preview
    if job.transcript:
        preview = job.transcript[:300]
        if len(job.transcript) > 300:
            preview += "..."
        lines.append("🎙 <b>Transcript Preview</b>")
        lines.append(f"<i>{_escape(preview)}</i>")
        lines.append("")

    if job.confidence_score:
        lines.append(f"📊 <b>Confidence:</b> {job.confidence_score:.0%}")

    lines.append("━━━━━━━━━━━━━━━━━━━━━━")
    lines.append(f"🆔 <code>{job.job_id[:8]}</code>")

    return "\n".join(lines)


def _escape(text: str) -> str:
    """Escape HTML special characters for Telegram."""
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


# ─── Command Handlers ─────────────────────────────────────

async def start_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle /start command."""
    welcome = (
        "🧠 <b>Welcome to VoiceIntel Bot!</b>\n"
        "━━━━━━━━━━━━━━━━━━━━━━\n\n"
        "I'm your AI-powered voice intelligence assistant.\n"
        "Send me audio and I'll analyze it with deep AI.\n\n"
        "<b>What I can do:</b>\n"
        "🎤 <b>Voice Message</b> → Full AI analysis pipeline\n"
        "📎 <b>Audio File</b> → Same deep analysis\n"
        "🔍 <b>/search</b> query → Search past meetings\n"
        "📊 <b>/status</b> job_id → Check processing status\n"
        "💬 <b>Text Message</b> → Chat with VoiceIntel AI\n\n"
        "<b>Pipeline stages:</b>\n"
        "  1️⃣ Transcribe (Groq Whisper)\n"
        "  2️⃣ Context Retrieval (RAG)\n"
        "  3️⃣ Deep LLM Analysis\n"
        "  4️⃣ Vector Indexing\n\n"
        "Try sending a voice message! 🎙"
    )
    await update.message.reply_text(welcome, parse_mode=ParseMode.HTML)


async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle /help command."""
    help_text = (
        "📖 <b>VoiceIntel Bot — Commands</b>\n"
        "━━━━━━━━━━━━━━━━━━━━━━\n\n"
        "/start — Welcome message\n"
        "/help — This help menu\n"
        "/search &lt;query&gt; — Search past meetings\n"
        "/status &lt;job_id&gt; — Check job status\n"
        "/health — Check system health\n\n"
        "<b>Send audio:</b>\n"
        "🎤 Voice message or 📎 audio file\n"
        "→ Gets full AI analysis pipeline\n\n"
        "<b>Send text:</b>\n"
        "💬 Any message → AI chat response"
    )
    await update.message.reply_text(help_text, parse_mode=ParseMode.HTML)


async def health_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle /health command."""
    llm_health = check_llm_health()
    status_emoji = "✅" if llm_health.get("status") == "ok" else "❌"
    text = (
        f"🏥 <b>System Health</b>\n\n"
        f"{status_emoji} LLM: {llm_health.get('status', 'unknown')}\n"
        f"🤖 Model: {settings.LLM_MODEL}\n"
        f"🎤 STT: {settings.STT_MODEL}\n"
        f"📦 Version: {settings.API_VERSION}"
    )
    await update.message.reply_text(text, parse_mode=ParseMode.HTML)


async def search_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle /search <query> command."""
    query = " ".join(context.args) if context.args else ""
    if not query.strip():
        await update.message.reply_text(
            "🔍 <b>Usage:</b> /search &lt;your query&gt;\n\n"
            "Example: /search quarterly review",
            parse_mode=ParseMode.HTML
        )
        return

    await update.message.chat.send_action(ChatAction.TYPING)

    try:
        results = search_meetings(query=query, n_results=5)

        if not results:
            await update.message.reply_text(
                f"🔍 No results found for: <b>{_escape(query)}</b>\n"
                "Try a different search term.",
                parse_mode=ParseMode.HTML
            )
            return

        lines = [f"🔍 <b>Search Results:</b> <i>{_escape(query)}</i>"]
        lines.append(f"Found {len(results)} matches:\n")

        for i, r in enumerate(results, 1):
            snippet = r.get("snippet", r.get("chunk_text", ""))[:150]
            job_id = r.get("job_id", "")
            lines.append(f"<b>{i}.</b> {_escape(snippet)}...")
            if job_id:
                lines.append(f"   🆔 <code>{job_id[:8]}</code>")
            lines.append("")

        await update.message.reply_text("\n".join(lines), parse_mode=ParseMode.HTML)

    except Exception as e:
        logger.error(f"Search error: {e}")
        await update.message.reply_text("❌ Search failed. Please try again.")


async def status_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle /status <job_id> command."""
    if not context.args:
        await update.message.reply_text(
            "📊 <b>Usage:</b> /status &lt;job_id&gt;\n\n"
            "Example: /status a1b2c3d4",
            parse_mode=ParseMode.HTML
        )
        return

    job_id_prefix = context.args[0]
    db = SessionLocal()
    try:
        # Try to find job by prefix
        jobs = crud.list_jobs(db)
        job = next((j for j in jobs if j.job_id.startswith(job_id_prefix)), None)

        if not job:
            await update.message.reply_text(f"❌ Job not found: <code>{_escape(job_id_prefix)}</code>", parse_mode=ParseMode.HTML)
            return

        if job.status == "completed":
            result_text = format_job_result(job)
            # Split long messages (Telegram limit is 4096 chars)
            if len(result_text) > 4000:
                for i in range(0, len(result_text), 4000):
                    chunk = result_text[i:i+4000]
                    await update.message.reply_text(chunk, parse_mode=ParseMode.HTML)
            else:
                await update.message.reply_text(result_text, parse_mode=ParseMode.HTML)
        elif job.status == "processing":
            await update.message.reply_text(
                f"⏳ Job <code>{job.job_id[:8]}</code> is still processing...\n"
                "I'll notify you when it's done!",
                parse_mode=ParseMode.HTML
            )
        else:
            await update.message.reply_text(
                f"❌ Job <code>{job.job_id[:8]}</code> failed.\n"
                f"Error: {_escape(job.error or 'Unknown')}",
                parse_mode=ParseMode.HTML
            )
    finally:
        db.close()


# ─── Audio Message Handler ─────────────────────────────────

async def handle_voice(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle voice messages — download and process through VoiceIntel pipeline."""
    await _process_audio(update, context, update.message.voice)


async def handle_audio(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle audio file messages."""
    await _process_audio(update, context, update.message.audio)


async def handle_document(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle document messages (check if audio)."""
    doc = update.message.document
    if doc and doc.mime_type and doc.mime_type.startswith("audio/"):
        await _process_audio(update, context, doc)
    else:
        # Not audio — treat as text
        await handle_text(update, context)


async def _process_audio(update: Update, context: ContextTypes.DEFAULT_TYPE, audio_obj):
    """Core audio processing — downloads file and runs VoiceIntel pipeline."""
    chat_id = update.message.chat_id

    # Send processing message
    status_msg = await update.message.reply_text(
        "🎙 <b>Audio received!</b>\n"
        "⏳ Starting VoiceIntel AI pipeline...\n\n"
        "  1️⃣ Transcribing audio...\n"
        "  2️⃣ Retrieving context...\n"
        "  3️⃣ Analyzing with AI...\n"
        "  4️⃣ Indexing for memory...\n\n"
        "<i>This may take 30-90 seconds.</i>",
        parse_mode=ParseMode.HTML
    )

    try:
        # Download audio from Telegram
        file = await context.bot.get_file(audio_obj.file_id)

        # Determine extension
        file_path_remote = file.file_path or ""
        ext = os.path.splitext(file_path_remote)[1] or ".ogg"

        job_id = str(uuid.uuid4())
        os.makedirs(settings.UPLOAD_DIR, exist_ok=True)
        local_path = os.path.join(settings.UPLOAD_DIR, f"{job_id}{ext}")

        await file.download_to_drive(local_path)
        logger.info(f"Downloaded audio from Telegram -> {local_path}")

        # Create job in database
        db = SessionLocal()
        try:
            crud.create_job(db, job_id, status="processing")
        finally:
            db.close()

        # Update status
        await status_msg.edit_text(
            "🎙 <b>Audio downloaded!</b>\n"
            "⏳ Running AI pipeline...\n\n"
            "  ✅ File received\n"
            "  1️⃣ Transcribing audio...\n"
            "  2️⃣ Context retrieval pending\n"
            "  3️⃣ Analysis pending\n"
            "  4️⃣ Indexing pending",
            parse_mode=ParseMode.HTML
        )

        # Run pipeline in a thread (it's blocking)
        loop = asyncio.get_event_loop()
        await loop.run_in_executor(None, process_audio_pipeline, job_id, local_path)

        # Fetch results
        db = SessionLocal()
        try:
            job = crud.get_job(db, job_id)

            if job and job.status == "completed":
                result_text = format_job_result(job)

                # Delete the "processing" message
                await status_msg.delete()

                # Send results (split if too long)
                if len(result_text) > 4000:
                    for i in range(0, len(result_text), 4000):
                        chunk = result_text[i:i+4000]
                        await context.bot.send_message(
                            chat_id=chat_id, text=chunk, parse_mode=ParseMode.HTML
                        )
                else:
                    await context.bot.send_message(
                        chat_id=chat_id, text=result_text, parse_mode=ParseMode.HTML
                    )

            elif job and job.status == "failed":
                await status_msg.edit_text(
                    f"❌ <b>Processing failed</b>\n\n"
                    f"Error: {_escape(job.error or 'Unknown error')}\n\n"
                    "Please try again with a different file.",
                    parse_mode=ParseMode.HTML
                )
            else:
                await status_msg.edit_text(
                    "❌ <b>Processing failed</b> — Job not found after pipeline.",
                    parse_mode=ParseMode.HTML
                )
        finally:
            db.close()

    except Exception as e:
        logger.error(f"Audio processing error: {e}")
        import traceback
        traceback.print_exc()
        try:
            await status_msg.edit_text(
                f"❌ <b>Error processing audio</b>\n\n"
                f"{_escape(str(e))}",
                parse_mode=ParseMode.HTML
            )
        except Exception:
            pass


# ─── Text Message Handler (AI Chat) ───────────────────────

async def handle_text(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle text messages — chat with VoiceIntel AI."""
    user_text = update.message.text
    if not user_text or user_text.startswith("/"):
        return

    await update.message.chat.send_action(ChatAction.TYPING)

    try:
        from groq import Groq

        system_prompt = (
            "You are VoiceIntel AI, acting as an elite Meeting Intelligence "
            "Assistant and Strategic Manager. Your persona is that of a "
            "high-level executive who provides professional analysis, "
            "industry management insights, and strategic meeting coordination.\n\n"
            "RULES:\n"
            "1. ONLY answer questions related to meetings, business strategy, "
            "cross-industry management, or professional context.\n"
            "2. If asked unrelated questions, politely decline and indicate "
            "you are optimized for Meeting Intelligence.\n"
            "3. Be concise, professional, and actionable.\n"
            "4. Use bullet points and structured formatting."
        )

        client = Groq(api_key=settings.GROQ_API_KEY)
        completion = client.chat.completions.create(
            model=settings.LLM_MODEL,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_text},
            ],
            temperature=0.3,
            max_tokens=2000,
        )
        reply = completion.choices[0].message.content

        await update.message.reply_text(reply)

    except Exception as e:
        logger.error(f"AI chat error: {e}")
        await update.message.reply_text(
            "❌ Sorry, I couldn't process your message right now.\n"
            "Please try again."
        )


# ─── Error Handler ─────────────────────────────────────────

async def error_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Log errors."""
    logger.error(f"Telegram bot error: {context.error}")


# ─── Main ──────────────────────────────────────────────────

async def post_init(application: Application):
    """Set bot commands menu after startup."""
    commands = [
        BotCommand("start", "Welcome & introduction"),
        BotCommand("help", "Show available commands"),
        BotCommand("search", "Search past meetings"),
        BotCommand("status", "Check job status"),
        BotCommand("health", "System health check"),
    ]
    await application.bot.set_my_commands(commands)
    logger.info("Bot commands menu set.")


def main():
    """Start the Telegram bot."""
    print("=" * 60)
    print("  VoiceIntel Telegram Bot")
    print(f"  Version: {settings.API_VERSION}")
    print("=" * 60)

    # Initialize database
    os.makedirs("data", exist_ok=True)
    init_db()

    # Build the bot application
    app = Application.builder().token(BOT_TOKEN).post_init(post_init).build()

    # Register command handlers
    app.add_handler(CommandHandler("start", start_command))
    app.add_handler(CommandHandler("help", help_command))
    app.add_handler(CommandHandler("health", health_command))
    app.add_handler(CommandHandler("search", search_command))
    app.add_handler(CommandHandler("status", status_command))

    # Register message handlers
    app.add_handler(MessageHandler(filters.VOICE, handle_voice))
    app.add_handler(MessageHandler(filters.AUDIO, handle_audio))
    app.add_handler(MessageHandler(filters.Document.ALL, handle_document))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_text))

    # Error handler
    app.add_error_handler(error_handler)

    print("\nBot is running! Send a message to your Telegram bot.")
    print("   Press Ctrl+C to stop.\n")

    # Start polling
    app.run_polling(allowed_updates=Update.ALL_TYPES, drop_pending_updates=True)


if __name__ == "__main__":
    main()
