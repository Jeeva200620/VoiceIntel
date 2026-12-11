"""
Database connection setup — supports PostgreSQL (production) and SQLite (fallback).
Jobs persist across server restarts.

v3.0: PostgreSQL with connection pooling. SQLite fallback for local development.
"""

import os
from sqlalchemy import create_engine, text as sqlalchemy_text
from sqlalchemy.orm import sessionmaker, declarative_base
from core.config import settings
from core.logging_config import get_logger

logger = get_logger("database")

# Ensure data directory exists for SQLite fallback and logs
os.makedirs("data", exist_ok=True)

# Build engine based on database type
db_url = settings.active_database_url

if db_url.startswith("sqlite") or "[YOUR-PASSWORD]" in db_url or "YOUR_PASSWORD_HERE" in db_url:
    # SQLite mode — local development & safe fallback
    db_url = settings.DATABASE_URL_SQLITE
    os.makedirs(os.path.dirname(db_url.replace("sqlite:///", "")) or ".", exist_ok=True)
    engine = create_engine(
        db_url,
        connect_args={"check_same_thread": False},  # Required for SQLite
        echo=settings.DEBUG,
    )
    logger.info("Database: SQLite (local development / safe fallback mode)")
else:
    # PostgreSQL mode — production (fall back to SQLite if driver/URL fails at import)
    try:
        engine = create_engine(
            db_url,
            pool_size=10,               # Base pool connections
            max_overflow=20,             # Extra connections under load
            pool_pre_ping=True,          # Auto-reconnect stale connections
            pool_recycle=300,            # Recycle connections every 5 min
            pool_timeout=30,             # Wait max 30s for a connection
            echo=settings.DEBUG,
        )
        logger.info("Database: PostgreSQL (production mode)")
    except Exception as e:
        logger.warning(f"PostgreSQL engine init failed ({e}). Falling back to SQLite.")
        db_url = settings.DATABASE_URL_SQLITE
        os.makedirs(os.path.dirname(db_url.replace("sqlite:///", "")) or ".", exist_ok=True)
        engine = create_engine(
            db_url,
            connect_args={"check_same_thread": False},
            echo=settings.DEBUG,
        )

# Session factory
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

# Base class for models
Base = declarative_base()


def _switch_to_sqlite_fallback():
    """Switch global engine and SessionLocal to SQLite fallback."""
    global engine, SessionLocal
    sqlite_url = settings.DATABASE_URL_SQLITE
    os.makedirs(os.path.dirname(sqlite_url.replace("sqlite:///", "")) or ".", exist_ok=True)
    engine = create_engine(
        sqlite_url,
        connect_args={"check_same_thread": False},
        echo=settings.DEBUG,
    )
    SessionLocal.configure(bind=engine)
    Base.metadata.create_all(bind=engine)
    logger.info("Fallback local SQLite database activated successfully.")


def init_db():
    """Create all database tables with automatic fallback if cloud database is unreachable."""
    from models.database import JobRecord  # noqa: F401
    from models.user import UserRecord     # noqa: F401
    global engine, SessionLocal
    try:
        Base.metadata.create_all(bind=engine)
        logger.info("Database initialized successfully.")
    except Exception as e:
        logger.warning(f"PostgreSQL connection failed ({e}). Falling back to local SQLite database.")
        _switch_to_sqlite_fallback()


def get_db():
    """Dependency that provides a database session with robust fallback."""
    db = None
    try:
        db = SessionLocal()
        # Verify connection works before yielding
        db.execute(sqlalchemy_text("SELECT 1"))
    except Exception as e:
        if db is not None:
            db.close()
        logger.warning(f"Database session error ({e}). Switching session to SQLite fallback.")
        _switch_to_sqlite_fallback()
        db = SessionLocal()

    try:
        yield db
    finally:
        db.close()
