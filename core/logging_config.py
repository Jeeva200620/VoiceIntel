"""
Structured logging configuration for the application.

v3.0 Changes:
  - JSON file handler for machine-parseable logs
  - Trace ID filter for request/job correlation
  - Configurable log file path
"""

import logging
import sys
import os
from datetime import datetime


class ColorFormatter(logging.Formatter):
    """Custom formatter with colors for console output."""

    COLORS = {
        "DEBUG": "\033[36m",     # Cyan
        "INFO": "\033[32m",      # Green
        "WARNING": "\033[33m",   # Yellow
        "ERROR": "\033[31m",     # Red
        "CRITICAL": "\033[1;31m",  # Bold Red
    }
    RESET = "\033[0m"

    def format(self, record):
        color = self.COLORS.get(record.levelname, self.RESET)
        record.levelname = f"{color}{record.levelname:<8}{self.RESET}"
        return super().format(record)


class TraceFilter(logging.Filter):
    """Add trace_id to log records if not already present."""

    def filter(self, record):
        if not hasattr(record, "trace_id"):
            record.trace_id = "no-trace"
        return True


class JSONFormatter(logging.Formatter):
    """JSON formatter for structured log output to files."""

    def format(self, record):
        import json
        trace_id = getattr(record, "trace_id", "no-trace")
        log_entry = {
            "time": self.formatTime(record, self.datefmt),
            "level": record.levelname.strip(),  # Strip color codes
            "module": record.name,
            "trace_id": trace_id,
            "message": record.getMessage(),
        }
        if record.exc_info and record.exc_info[0]:
            log_entry["exception"] = self.formatException(record.exc_info)
        return json.dumps(log_entry)


def setup_logging(debug: bool = False):
    """Configure structured logging for the application."""
    from core.config import settings

    level = logging.DEBUG if debug else logging.INFO

    # Console handler with color
    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setLevel(level)
    console_handler.addFilter(TraceFilter())
    console_handler.setFormatter(ColorFormatter(
        fmt="%(asctime)s | %(levelname)s | %(name)-20s | %(message)s",
        datefmt="%H:%M:%S"
    ))

    # JSON file handler for structured logging
    log_dir = os.path.dirname(settings.LOG_FILE)
    if log_dir:
        os.makedirs(log_dir, exist_ok=True)

    file_handler = logging.FileHandler(settings.LOG_FILE, encoding="utf-8")
    file_handler.setLevel(logging.INFO)
    file_handler.addFilter(TraceFilter())
    file_handler.setFormatter(JSONFormatter(datefmt="%Y-%m-%dT%H:%M:%S"))

    # Root logger
    root_logger = logging.getLogger()
    root_logger.setLevel(level)
    root_logger.handlers.clear()
    root_logger.addHandler(console_handler)
    root_logger.addHandler(file_handler)

    # Quiet noisy libraries
    logging.getLogger("uvicorn.access").setLevel(logging.WARNING)
    logging.getLogger("chromadb").setLevel(logging.WARNING)
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("celery").setLevel(logging.INFO)

    return root_logger


def get_logger(name: str) -> logging.Logger:
    """Get a named logger for a module."""
    return logging.getLogger(name)
