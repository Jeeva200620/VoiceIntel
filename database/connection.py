"""
Database connection setup — Local SQLite (data/voiceintel.db).
Stores user accounts, jobs, transcripts, and structured outputs locally.
"""

import os
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, declarative_base
from core.config import settings
from core.logging_config import get_logger

logger = get_logger("database")

os.makedirs("data", exist_ok=True)
db_url = settings.DATABASE_URL_SQLITE
os.makedirs(os.path.dirname(db_url.replace("sqlite:///", "")) or ".", exist_ok=True)

engine = create_engine(
    db_url,
    connect_args={"check_same_thread": False},
    echo=settings.DEBUG,
)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()


def init_db():
    """Create all SQLite database tables."""
    from models.database import JobRecord  # noqa: F401
    from models.user import UserRecord     # noqa: F401
    Base.metadata.create_all(bind=engine)
    logger.info("SQLite database initialized successfully.")


def get_db():
    """Dependency that provides a database session."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
