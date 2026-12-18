"""
Background scheduler management (APScheduler).

Schedules an immediate non-blocking initial poll plus recurring interval polls
and daily telemetry retention pruning.
"""

import atexit
from datetime import datetime, timezone
import logging

from apscheduler.schedulers.background import BackgroundScheduler

from netpulse.config import AppConfig
from netpulse.db.repositories import prune_old_telemetry
from netpulse.services.poller_service import poll_all_devices

logger = logging.getLogger(__name__)


def start_scheduler(config: AppConfig) -> BackgroundScheduler:
    """Start APScheduler with non-blocking initial poll, interval job, and retention pruning."""
    scheduler = BackgroundScheduler(daemon=True)

    # Periodic poll job
    scheduler.add_job(
        func=poll_all_devices,
        args=[config],
        trigger="interval",
        seconds=config.poll_interval_seconds,
        id="netpulse_fleet_poller",
        replace_existing=True,
        max_instances=1,
        coalesce=True,
    )

    # Fire an immediate non-blocking poll right after startup
    scheduler.add_job(
        func=poll_all_devices,
        args=[config],
        trigger="date",
        run_date=datetime.now(timezone.utc),
        id="netpulse_startup_poll",
        replace_existing=True,
    )

    # Daily retention pruning
    scheduler.add_job(
        func=prune_old_telemetry,
        args=[config.db_path, config.poll_retention_days],
        trigger="interval",
        hours=24,
        id="netpulse_retention_pruner",
        replace_existing=True,
    )

    scheduler.start()
    atexit.register(lambda: scheduler.shutdown(wait=False))
    logger.info(
        "Scheduler started (interval=%ds, simulate=%s, retention=%dd)",
        config.poll_interval_seconds,
        config.simulate_polling,
        config.poll_retention_days,
    )
    return scheduler
