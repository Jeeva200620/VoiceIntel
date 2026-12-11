"""
Application configuration — loads all secrets from environment variables.
No hardcoded API keys in source code.
"""

from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    # === API Keys (loaded from .env) ===
    GROQ_API_KEY: str = ""
    GEMINI_API_KEY: str = ""  # Optional free-tier fallback LLM provider

    # === Application ===
    API_TITLE: str = "VoiceIntel — Voice Intelligence System"
    API_VERSION: str = "1.0.0"
    DEBUG: bool = False

    # === Paths ===
    VECTOR_DB_PATH: str = "./data/vectordb"
    UPLOAD_DIR: str = "./uploads"
    LOG_FILE: str = "./data/voiceintel.log"

    # === Database (PostgreSQL) ===
    DATABASE_URL: str = "postgresql://voiceintel:voiceintel@localhost:5432/voiceintel"
    # Fallback for local development without PostgreSQL
    DATABASE_URL_SQLITE: str = "sqlite:///./data/voiceintel.db"
    USE_SQLITE: bool = False  # Set True to use SQLite instead of PostgreSQL


    # === Redis / Task Queue ===
    REDIS_URL: str = "redis://localhost:6379/0"

    # === Cloud Object Storage (S3 / Cloudflare R2 / Supabase Storage) ===
    STORAGE_BACKEND: str = "local"  # "local", "s3", "r2"
    S3_BUCKET_NAME: str = ""
    S3_ENDPOINT_URL: str = ""
    S3_ACCESS_KEY: str = ""
    S3_SECRET_KEY: str = ""
    S3_REGION_NAME: str = "auto"

    # === Security & CORS ===
    API_KEY: str = ""  # Optional API key for endpoint protection
    RATE_LIMIT: str = "60/minute"  # Rate limit for API endpoints
    ALLOWED_CORS_ORIGINS: str = "*"  # Comma-separated list, e.g. "https://voiceintel.vercel.app,http://localhost:3000"

    # === JWT Authentication ===
    JWT_SECRET: str = "voiceintel-change-this-in-production-2026"
    JWT_ALGORITHM: str = "HS256"
    JWT_EXPIRY_HOURS: int = 24

    # === Telegram / n8n / Email Integration ===
    TELEGRAM_BOT_TOKEN: str = ""  # Telegram bot token from @BotFather
    N8N_WEBHOOK_URL: str = ""  # n8n webhook URL for push notifications
    RESEND_API_KEY: str = ""  # Resend API key for email summary notifications

    # === Privacy & Confidentiality ===
    PRIVACY_REDACT_PII: bool = True
    PRIVACY_EPHEMERAL_TRANSCRIPT: bool = False
    CONFIDENTIAL_TERMS: str = ""  # Comma-separated confidential terms to mask

    # === Processing ===
    MAX_FILE_SIZE_MB: int = 200
    ALLOWED_EXTENSIONS: str = ".mp3,.wav,.m4a,.ogg,.flac,.webm,.mp4,.wma,.aac"
    LLM_MODEL: str = "openai/gpt-oss-120b"
    LLM_MODEL_FAST: str = "openai/gpt-oss-20b"  # Faster model for classification
    GEMINI_MODEL: str = "gemini-2.5-flash"
    STT_MODEL: str = "whisper-large-v3"

    # === Embeddings ===
    EMBEDDING_MODEL: str = "all-MiniLM-L6-v2"

    # === Retry Configuration ===
    MAX_RETRIES: int = 5
    RETRY_BASE_DELAY: int = 5   # seconds
    RETRY_MAX_DELAY: int = 120  # seconds — Groq free tier needs longer waits
    STT_TIMEOUT: int = 180      # seconds per STT chunk
    LLM_TIMEOUT: int = 120      # seconds per LLM call
    PIPELINE_HARD_TIMEOUT: int = 1800  # 30 min hard kill (for 1hr+ audio)
    PIPELINE_SOFT_TIMEOUT: int = 1500  # 25 min soft warning

    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"
        case_sensitive = False

    @property
    def active_database_url(self) -> str:
        """Return the appropriate database URL based on configuration."""
        if self.USE_SQLITE:
            return self.DATABASE_URL_SQLITE
        # Automatically fix postgres:// scheme if provided by Supabase / Heroku to postgresql://
        url = self.DATABASE_URL
        if url.startswith("postgres://"):
            url = url.replace("postgres://", "postgresql://", 1)
        return url

    @property
    def allowed_extensions_set(self) -> set:
        return {ext.strip() for ext in self.ALLOWED_EXTENSIONS.split(",")}

    @property
    def allowed_cors_origins_list(self) -> list:
        if self.ALLOWED_CORS_ORIGINS == "*":
            return ["*"]
        return [origin.strip() for origin in self.ALLOWED_CORS_ORIGINS.split(",") if origin.strip()]

    @property
    def max_file_size_bytes(self) -> int:
        return self.MAX_FILE_SIZE_MB * 1024 * 1024

    @property
    def confidential_terms_list(self) -> list:
        return [t.strip() for t in self.CONFIDENTIAL_TERMS.split(",") if t.strip()]

    def validate_production_environment(self):
        """Validate security settings when running in production (DEBUG=False)."""
        if not self.DEBUG:
            warnings = []
            if self.JWT_SECRET == "voiceintel-change-this-in-production-2026":
                warnings.append("JWT_SECRET is set to default fallback! Change JWT_SECRET in .env for production.")
            if not self.GROQ_API_KEY:
                warnings.append("GROQ_API_KEY is missing! Transcription and LLM calls will fail.")
            if warnings:
                import warnings as py_warnings
                for w in warnings:
                    py_warnings.warn(f"[SECURITY WARNING] {w}")


settings = Settings()
settings.validate_production_environment()

