"""
poller.py — Backward-compatible polling facade.

Delegates to `netpulse.collectors.cisco_ssh` and `netpulse.services.poller_service`
so existing imports and parsers remain compatible.
"""

import json
from typing import Any, Dict, List

from netpulse.collectors.cisco_ssh import (
    parse_cpu_usage,
    parse_interface_counts,
    parse_uptime,
)
from netpulse.config import load_config
from netpulse.db.repositories import list_devices
from netpulse.db.schema import init_db
from netpulse.services.poller_service import (
    poll_all_devices as _poll_all_devices,
    poll_and_persist_device,
)

DEVICES_FILE = load_config().devices_file

__all__ = [
    "DEVICES_FILE",
    "load_devices",
    "parse_cpu_usage",
    "parse_interface_counts",
    "parse_uptime",
    "poll_all_devices",
    "poll_single_device",
]


def load_devices() -> List[Dict[str, Any]]:
    """Read monitored devices from devices.json."""
    cfg = load_config()
    with open(cfg.devices_file, "r", encoding="utf-8") as file:
        return json.load(file)


def poll_single_device(device: Dict[str, Any]) -> None:
    """Poll one device and persist telemetry."""
    cfg = load_config()
    init_db(cfg.db_path, cfg.devices_file)
    poll_and_persist_device(device, cfg)


def poll_all_devices() -> List[Dict[str, Any]]:
    """Poll all enabled devices concurrently and return the device inventory."""
    cfg = load_config()
    init_db(cfg.db_path, cfg.devices_file)
    _poll_all_devices(cfg)
    return list_devices(cfg.db_path, enabled_only=True)
