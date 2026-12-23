"""Whether CareWise is really working, for an uptime monitor, without keeping the database awake.

/health only says the server is running. During two outages the database was suspended and nobody
could sign in, while /health went on answering 200, so a monitor on it recorded uptime. /status
answers 503 when the database can't be used. Checking it every few minutes would stop a
scale-to-zero database pausing (and use up its allowance, the cause of those outages), so it is
checked only when a request has just failed, while it's down, or after CHECK_EVERY.

Kept apart from /health because hosts restart a server whose health check fails, which wouldn't
bring a database back.
"""
from __future__ import annotations

import asyncio
import logging
import time

from sqlalchemy import text

from app.core.database import SessionLocal

logger = logging.getLogger(__name__)
CHECK_EVERY = 3 * 3600
TIMEOUT = 15

_ok_at: float | None = None  # last time the database answered; None: unknown, or it's down
_lock = asyncio.Lock()


def request_failed() -> None:
    """A request ended in a server error: check the database on the next /status."""
    global _ok_at
    _ok_at = None


async def _ping() -> None:
    async with SessionLocal() as session:
        await session.execute(text("SELECT 1"))


async def database_ok() -> bool:
    global _ok_at
    async with _lock:
        if _ok_at is not None and time.monotonic() - _ok_at < CHECK_EVERY:
            return True
        try:
            await asyncio.wait_for(_ping(), TIMEOUT)
        except Exception as e:  # noqa: BLE001 - any failure means the app can't be used
            logger.error("Database check failed: %s", type(e).__name__)
            _ok_at = None
            return False
        _ok_at = time.monotonic()
        return True
