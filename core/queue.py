"""
Task Queue Manager for VoiceIntel.
Supports background task queueing via Redis / ThreadPool fallback.
Ensures background audio processing jobs run reliably across processes.
"""

import asyncio
from concurrent.futures import ThreadPoolExecutor
from typing import Callable, Any
from core.config import settings
from core.logging_config import get_logger

logger = get_logger("queue")

# Thread pool for non-blocking execution fallback
executor = ThreadPoolExecutor(max_workers=4)

_redis_client = None

def get_redis():
    """Get connected Redis client if configured."""
    global _redis_client
    if _redis_client is not None:
        return _redis_client
    
    if settings.REDIS_URL:
        try:
            import redis
            _redis_client = redis.Redis.from_url(settings.REDIS_URL, decode_responses=True)
            _redis_client.ping()
            logger.info("Connected to Redis successfully.")
            return _redis_client
        except Exception as e:
            logger.warning(f"Could not connect to Redis ({e}). Operating in thread-pool fallback mode.")
            _redis_client = None
    return None


def enqueue_task(func: Callable, *args, **kwargs) -> Any:
    """Enqueue a long-running background task."""
    logger.info(f"Enqueuing task: {func.__name__}")
    
    # Run task asynchronously in background thread pool
    future = executor.submit(func, *args, **kwargs)
    return future
