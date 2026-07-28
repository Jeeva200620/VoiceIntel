"""
FastAPI dependency injection utilities.
"""

from sqlalchemy.orm import Session
from database.connection import get_db
from core.security import verify_api_key
