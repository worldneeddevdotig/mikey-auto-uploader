"""Persistent 24/7 background worker for Render."""

import asyncio
import logging
import signal
from datetime import datetime, timedelta, timezone

from app.db import db_session
from app.models import AutomationSettings, WorkerState
from app.seed import ensure_schema_and_seed
from app.services.pipeline import run_automation_cycle

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("mikey.worker")

_stop_event = asyncio.Event()


def _handle_signal(*_args) -> None:
    logger.info("Shutdown signal received, stopping worker gracefully...")
    _stop_event.set()


async def worker_loop() -> None:
    """Continuously monitor and publish videos according to AutomationSettings."""
    with db_session() as db:
        ensure_schema_and_seed(db)

    logger.info("Mikey Auto Uploader persistent worker started.")

    while not _stop_event.is_set():
        interval_minutes = 5
        try:
            with db_session() as db:
                settings = db.get(AutomationSettings, 1)
                if settings:
                    interval_minutes = max(1, settings.check_interval_minutes)

                state = db.get(WorkerState, 1)
                if not state:
                    state = WorkerState(id=1, status="running")
                    db.add(state)
                state.status = "running"
                state.last_heartbeat_at = datetime.now(timezone.utc)
                db.commit()

                summary = await run_automation_cycle(db)

                now = datetime.now(timezone.utc)
                state.status = "idle"
                state.last_check_at = now
                state.next_check_at = now + timedelta(minutes=interval_minutes)
                state.last_heartbeat_at = now
                state.last_summary = summary
                db.commit()
                logger.info("Cycle complete: %s (next check in %d min)", summary, interval_minutes)
        except Exception as exc:
            logger.exception("Worker cycle error: %s", exc)
            try:
                with db_session() as db:
                    state = db.get(WorkerState, 1)
                    if state:
                        state.status = "error"
                        state.last_heartbeat_at = datetime.now(timezone.utc)
                        state.last_summary = {"error": str(exc)}
                        db.commit()
            except Exception:
                pass

        try:
            await asyncio.wait_for(_stop_event.wait(), timeout=interval_minutes * 60)
        except asyncio.TimeoutError:
            continue


def main() -> None:
    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            signal.signal(sig, _handle_signal)
        except (ValueError, AttributeError):
            pass
    asyncio.run(worker_loop())


if __name__ == "__main__":
    main()
