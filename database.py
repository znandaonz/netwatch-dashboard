"""
database.py — Backward-compatible SQLite helper facade.

Delegates to `netpulse.db` so legacy scripts or imports continue to work
while all new code uses the modular `netpulse.db` package directly.
"""

from typing import Any, Dict, List, Optional

from netpulse.config import load_config
from netpulse.db.connection import get_connection as _get_connection
from netpulse.db.repositories import (
    get_device_history as _get_device_history,
    get_latest_poll_for_device as _get_latest_poll_for_device,
    save_poll as _save_poll,
)
from netpulse.db.schema import init_db as _init_db

DB_PATH = load_config().db_path


def get_connection():
    """Open a WAL-enabled SQLite connection."""
    return _get_connection(DB_PATH)


def init_db() -> None:
    """Initialize all NetPulse Monitor tables and migrate legacy schemas."""
    _init_db(DB_PATH, load_config().devices_file)


def save_poll(
    device_name: str,
    device_ip: str,
    timestamp: str,
    reachable: bool,
    cpu_5s: Optional[float] = None,
    cpu_1m: Optional[float] = None,
    cpu_5m: Optional[float] = None,
    interfaces_up: Optional[int] = None,
    interfaces_down: Optional[int] = None,
    uptime: Optional[str] = None,
    error: Optional[str] = None,
    data_source: str = "live",
) -> None:
    """Save one device poll result to SQLite."""
    _save_poll(
        DB_PATH,
        device_name=device_name,
        device_ip=device_ip,
        timestamp=timestamp,
        reachable=reachable,
        cpu_5s=cpu_5s,
        cpu_1m=cpu_1m,
        cpu_5m=cpu_5m,
        interfaces_up=interfaces_up,
        interfaces_down=interfaces_down,
        uptime=uptime,
        error=error,
        data_source=data_source,
    )


def get_latest_poll_for_device(device_name: str) -> Optional[Dict[str, Any]]:
    """Return the most recent poll row for a given device name."""
    return _get_latest_poll_for_device(DB_PATH, device_name)


def get_device_history(device_name: str, limit: int = 60) -> List[Dict[str, Any]]:
    """Return the last `limit` polls for one device in chronological order."""
    return _get_device_history(DB_PATH, device_name, limit=limit)
