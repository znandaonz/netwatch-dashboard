"""
Centralized environment-based configuration for NetPulse Monitor.

Separating config from application code allows identical code to run locally,
in Docker containers, or under systemd/Gunicorn with environment variables.
"""

from dataclasses import dataclass
import ipaddress
import os
from pathlib import Path
from typing import Tuple
from urllib.parse import urlsplit

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")


def _env_bool(name: str, default: bool = False) -> bool:
    raw = os.environ.get(name)
    if raw is None:
        return default
    return raw.strip().lower() in ("1", "true", "yes", "on")


def _env_int(name: str, default: int) -> int:
    raw = os.environ.get(name)
    if raw is None or not raw.strip():
        return default
    try:
        return int(raw)
    except ValueError:
        return default


def _env_float(name: str, default: float) -> float:
    raw = os.environ.get(name)
    if raw is None or not raw.strip():
        return default
    try:
        return float(raw)
    except ValueError:
        return default


@dataclass(frozen=True)
class AppConfig:
    """Immutable runtime settings loaded from environment variables."""

    # Database
    database_url: str
    db_path: str

    # Server
    host: str
    port: int
    flask_debug: bool
    cors_allowed_origins: Tuple[str, ...]

    # Inventory & polling
    devices_file: str
    device_allowed_cidrs: Tuple[str, ...]
    poll_interval_seconds: int
    poll_max_workers: int
    poll_retention_days: int
    simulate_polling: bool

    # Real collector defaults
    icmp_count: int
    icmp_timeout_seconds: float
    ssh_timeout_seconds: int
    cisco_ssh_username: str
    cisco_ssh_password: str
    cisco_enable_secret: str
    snmp_default_community: str
    snmp_timeout_seconds: float

    # Alert thresholds
    cpu_warning_threshold: float
    cpu_critical_threshold: float
    memory_warning_threshold: float
    memory_critical_threshold: float
    latency_warning_ms: float
    latency_critical_ms: float
    packet_loss_warning_pct: float
    packet_loss_critical_pct: float

    # Logging
    log_level: str
    log_format: str  # "text" or "json"


def load_config() -> AppConfig:
    """Build an AppConfig snapshot from the current process environment."""
    db_path = os.environ.get("NETPULSE_DB_PATH", str(BASE_DIR / "network_monitor.db"))
    database_url = os.environ.get("DATABASE_URL", f"sqlite:///{db_path}")
    host = os.environ.get("FLASK_HOST", "127.0.0.1").strip()
    if host != "127.0.0.1":
        raise ValueError("NetPulse local development must bind Flask to 127.0.0.1.")
    allowlist_raw = os.environ.get(
        "DEVICE_ALLOWED_CIDRS", "10.10.0.0/16,192.168.50.0/24"
    )
    allowed_cidrs = tuple(item.strip() for item in allowlist_raw.split(",") if item.strip())
    try:
        for cidr in allowed_cidrs:
            ipaddress.ip_network(cidr, strict=False)
    except ValueError as exc:
        raise ValueError("DEVICE_ALLOWED_CIDRS contains an invalid CIDR network.") from exc
    cors_raw = os.environ.get(
        "CORS_ALLOWED_ORIGINS", "http://localhost:3000,http://127.0.0.1:3000"
    )
    cors_origins = tuple(item.strip() for item in cors_raw.split(",") if item.strip())
    for origin in cors_origins:
        parsed_origin = urlsplit(origin)
        try:
            parsed_origin.port
        except ValueError as exc:
            raise ValueError("CORS_ALLOWED_ORIGINS contains an invalid local origin.") from exc
        if (
            parsed_origin.scheme not in {"http", "https"}
            or parsed_origin.hostname not in {"localhost", "127.0.0.1", "::1"}
            or parsed_origin.username is not None
            or parsed_origin.password is not None
            or parsed_origin.path not in {"", "/"}
            or parsed_origin.query
            or parsed_origin.fragment
        ):
            raise ValueError("CORS_ALLOWED_ORIGINS may contain only local frontend origins.")

    return AppConfig(
        database_url=database_url,
        db_path=db_path,
        host=host,
        port=_env_int("FLASK_PORT", 5000),
        flask_debug=_env_bool("FLASK_DEBUG", False),
        cors_allowed_origins=cors_origins,
        devices_file=os.environ.get("DEVICES_FILE", str(BASE_DIR / "devices.json")),
        device_allowed_cidrs=allowed_cidrs,
        poll_interval_seconds=max(10, _env_int("POLL_INTERVAL_SECONDS", 60)),
        poll_max_workers=max(1, _env_int("POLL_MAX_WORKERS", 8)),
        poll_retention_days=max(1, _env_int("POLL_RETENTION_DAYS", 30)),
        simulate_polling=_env_bool("SIMULATE_POLLING", False),
        icmp_count=max(1, _env_int("ICMP_COUNT", 3)),
        icmp_timeout_seconds=max(0.5, _env_float("ICMP_TIMEOUT_SECONDS", 1.5)),
        ssh_timeout_seconds=max(2, _env_int("SSH_TIMEOUT_SECONDS", 10)),
        cisco_ssh_username=os.environ.get("CISCO_SSH_USERNAME", ""),
        cisco_ssh_password=os.environ.get("CISCO_SSH_PASSWORD", ""),
        cisco_enable_secret=os.environ.get("CISCO_ENABLE_SECRET", ""),
        snmp_default_community=os.environ.get("SNMP_COMMUNITY", ""),
        snmp_timeout_seconds=max(0.5, _env_float("SNMP_TIMEOUT_SECONDS", 2.0)),
        cpu_warning_threshold=_env_float("CPU_WARNING_THRESHOLD", 70.0),
        cpu_critical_threshold=_env_float("CPU_CRITICAL_THRESHOLD", 85.0),
        memory_warning_threshold=_env_float("MEMORY_WARNING_THRESHOLD", 75.0),
        memory_critical_threshold=_env_float("MEMORY_CRITICAL_THRESHOLD", 90.0),
        latency_warning_ms=_env_float("LATENCY_WARNING_MS", 80.0),
        latency_critical_ms=_env_float("LATENCY_CRITICAL_MS", 180.0),
        packet_loss_warning_pct=_env_float("PACKET_LOSS_WARNING_PCT", 5.0),
        packet_loss_critical_pct=_env_float("PACKET_LOSS_CRITICAL_PCT", 20.0),
        log_level=os.environ.get("LOG_LEVEL", "INFO").upper(),
        log_format=os.environ.get("LOG_FORMAT", "text").lower(),
    )
