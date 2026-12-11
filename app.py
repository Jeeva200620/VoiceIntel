"""
VoiceIntel — Voice Intelligence System
Main application entry point.
"""

from fastapi import FastAPI, Request
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from contextlib import asynccontextmanager
import os
import time

from core.config import settings
from core.logging_config import get_logger, setup_logging
from database.connection import init_db
from api.routes import router
from api.webhook_routes import webhook_router
from api.auth_routes import auth_router

# Rate limiting
from core.rate_limiter import limiter
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded

# Setup structured logging
setup_logging(debug=settings.DEBUG)
logger = get_logger("app")

START_TIME = time.time()


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application startup and shutdown events."""
    # ── Startup ──
    logger.info("=" * 60)
    logger.info("  VoiceIntel — Voice Intelligence System")
    logger.info("=" * 60)

    # Initialize database
    os.makedirs("data", exist_ok=True)
    init_db()

    # Ensure directories exist
    os.makedirs(settings.UPLOAD_DIR, exist_ok=True)
    os.makedirs("static/css", exist_ok=True)
    os.makedirs("static/js", exist_ok=True)

    if settings.API_KEY:
        logger.info("API key authentication: ENABLED")
    else:
        logger.info("API key authentication: DISABLED (open access)")

    db_mode = "SQLite" if settings.USE_SQLITE else "PostgreSQL"
    logger.info(f"Database: {db_mode}")
    logger.info(f"LLM Model: {settings.LLM_MODEL}")
    logger.info(f"LLM Model (fast): {settings.LLM_MODEL_FAST}")
    logger.info(f"STT Model: {settings.STT_MODEL}")
    logger.info(f"Task Queue: FastAPI BackgroundTasks")
    logger.info("Server ready!")

    yield

    # ── Shutdown ──
    logger.info("Server shutting down...")


# Create FastAPI app
app = FastAPI(
    title=settings.API_TITLE,
    version=settings.API_VERSION,
    lifespan=lifespan
)

# Rate limiter
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

# CORS middleware (never combine wildcard "*" origins with allow_credentials=True)
_cors_origins = settings.allowed_cors_origins_list
app.add_middleware(
    CORSMiddleware,
    allow_origins=_cors_origins,
    allow_credentials=(_cors_origins != ["*"]),
    allow_methods=["*"],
    allow_headers=["*"],
)

# Static files
app.mount("/static", StaticFiles(directory="static"), name="static")

# Include routes
app.include_router(router)
app.include_router(webhook_router)
app.include_router(auth_router)


if __name__ == "__main__":
    import uvicorn
    port = int(os.getenv("PORT", 8000))
    uvicorn.run("app:app", host="0.0.0.0", port=port)
