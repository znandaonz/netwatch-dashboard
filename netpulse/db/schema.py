"""
Idempotent database schema initialization and safe in-place migration.

All tables use ANSI/PostgreSQL-friendly data types (INTEGER, REAL, TEXT)
so future migration to PostgreSQL requires minimal DDL changes.
"""

from datetime import datetime, timezone
import json
import logging
from pathlib import Path
from typing import Any, Dict, List, Tuple

from netpulse.db.connection import db_session

logger = logging.getLogger(__name__)

# Columns added to the legacy `polls` table in Phase 1
POLLS_MIGRATION_COLUMNS: List[Tuple[str, str]] = [
    ("data_source", "TEXT NOT NULL DEFAULT 'simulated'"),
    ("collector_used", "TEXT DEFAULT 'legacy'"),
    ("icmp_reachable", "INTEGER"),
    ("ssh_reachable", "INTEGER"),
    ("snmp_reachable", "INTEGER"),
    ("latency_ms", "REAL"),
    ("latency_min_ms", "REAL"),
    ("latency_max_ms", "REAL"),
    ("jitter_ms", "REAL"),
    ("packet_loss_pct", "REAL"),
    ("memory_used_mb", "REAL"),
    ("memory_total_mb", "REAL"),
    ("memory_pct", "REAL"),
    ("rx_bps", "REAL"),
    ("tx_bps", "REAL"),
    ("poll_duration_ms", "INTEGER"),
    ("execution_status", "TEXT NOT NULL DEFAULT 'completed'"),
    ("failure_category", "TEXT"),
]


def _infer_device_defaults(name: str) -> Dict[str, str]:
    """Infer sensible role and device_type defaults from device names in devices.json."""
    lower = name.lower()
    if "switch" in lower:
        return {"role": "switch", "device_type": "cisco_ios", "vendor": "Cisco"}
    if "gateway" in lower or "fw" in lower or "firewall" in lower:
        return {"role": "gateway", "device_type": "cisco_ios", "vendor": "Cisco"}
    if "server" in lower or "linux" in lower or "host" in lower:
        return {"role": "server", "device_type": "linux", "vendor": "Linux"}
    return {"role": "router", "device_type": "cisco_ios", "vendor": "Cisco"}


def init_db(db_path: str, devices_json_path: str | None = None) -> None:
    """Create all NOC tables/indexes and migrate any legacy `polls` table safely."""
    with db_session(db_path) as conn:
        # Existing installations already have an authoritative DB inventory.
        # New installations may seed from devices.json once, then use SQLite.
        devices_table_existed = conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'devices'"
        ).fetchone() is not None

        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS app_metadata (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL
            )
            """
        )

        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS devices (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL UNIQUE,
                ip TEXT NOT NULL,
                hostname TEXT,
                device_type TEXT NOT NULL DEFAULT 'cisco_ios',
                role TEXT NOT NULL DEFAULT 'router',
                vendor TEXT DEFAULT 'Cisco',
                model TEXT,
                os_version TEXT,
                location TEXT,
                poll_mode TEXT NOT NULL DEFAULT 'auto',
                ssh_port INTEGER NOT NULL DEFAULT 22,
                ssh_username TEXT,
                ssh_password_env TEXT,
                ssh_enabled INTEGER NOT NULL DEFAULT 1,
                snmp_enabled INTEGER NOT NULL DEFAULT 0,
                snmp_version TEXT NOT NULL DEFAULT '2c',
                snmp_port INTEGER NOT NULL DEFAULT 161,
                snmp_community_env TEXT,
                enabled INTEGER NOT NULL DEFAULT 1,
                description TEXT,
                archived_at TEXT,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
            """
        )

        # Add inventory management fields without rebuilding existing tables.
        existing_device_cols = {
            row["name"]
            for row in conn.execute("PRAGMA table_info(devices)").fetchall()
        }
        for col_name, col_def in (
            ("ssh_enabled", "INTEGER NOT NULL DEFAULT 1"),
            ("description", "TEXT"),
            ("archived_at", "TEXT"),
        ):
            if col_name not in existing_device_cols:
                conn.execute(f"ALTER TABLE devices ADD COLUMN {col_name} {col_def}")
                logger.info("Migrated devices table: added column %s", col_name)

        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS polls (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                device_name TEXT NOT NULL,
                device_ip TEXT NOT NULL,
                timestamp TEXT NOT NULL,
                reachable INTEGER NOT NULL,
                cpu_5s REAL,
                cpu_1m REAL,
                cpu_5m REAL,
                interfaces_up INTEGER,
                interfaces_down INTEGER,
                uptime TEXT,
                error TEXT
            )
            """
        )

        # Safely migrate existing `polls` table if upgrading from v1
        existing_cols = {
            row["name"]
            for row in conn.execute("PRAGMA table_info(polls)").fetchall()
        }
        for col_name, col_def in POLLS_MIGRATION_COLUMNS:
            if col_name not in existing_cols:
                conn.execute(f"ALTER TABLE polls ADD COLUMN {col_name} {col_def}")
                logger.info("Migrated polls table: added column %s", col_name)

        conn.execute(
            """
            CREATE INDEX IF NOT EXISTS idx_polls_device_time
            ON polls (device_name, id DESC)
            """
        )
        conn.execute(
            """
            CREATE INDEX IF NOT EXISTS idx_polls_timestamp
            ON polls (timestamp DESC)
            """
        )

        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS device_interfaces (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                device_name TEXT NOT NULL,
                name TEXT NOT NULL,
                description TEXT,
                ip_address TEXT,
                mac_address TEXT,
                admin_status TEXT,
                oper_status TEXT,
                speed_mbps REAL,
                rx_bps REAL,
                tx_bps REAL,
                in_octets INTEGER,
                out_octets INTEGER,
                in_errors INTEGER DEFAULT 0,
                out_errors INTEGER DEFAULT 0,
                in_discards INTEGER DEFAULT 0,
                out_discards INTEGER DEFAULT 0,
                data_source TEXT NOT NULL DEFAULT 'live',
                updated_at TEXT NOT NULL,
                UNIQUE (device_name, name)
            )
            """
        )

        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS interface_samples (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                device_name TEXT NOT NULL,
                interface_name TEXT NOT NULL,
                timestamp TEXT NOT NULL,
                oper_status TEXT,
                rx_bps REAL,
                tx_bps REAL,
                in_errors INTEGER DEFAULT 0,
                out_errors INTEGER DEFAULT 0,
                in_discards INTEGER DEFAULT 0,
                out_discards INTEGER DEFAULT 0,
                data_source TEXT NOT NULL DEFAULT 'live'
            )
            """
        )
        conn.execute(
            """
            CREATE INDEX IF NOT EXISTS idx_intf_samples_lookup
            ON interface_samples (device_name, interface_name, id DESC)
            """
        )

        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS topology_links (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                source_device TEXT NOT NULL,
                source_interface TEXT NOT NULL,
                target_device TEXT NOT NULL,
                target_interface TEXT NOT NULL,
                target_ip TEXT,
                target_platform TEXT,
                protocol TEXT NOT NULL DEFAULT 'cdp',
                status TEXT NOT NULL DEFAULT 'up',
                data_source TEXT NOT NULL DEFAULT 'live',
                last_seen TEXT NOT NULL,
                UNIQUE (source_device, source_interface, target_device, target_interface, protocol)
            )
            """
        )

        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS alerts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                device_name TEXT NOT NULL,
                rule_key TEXT NOT NULL,
                severity TEXT NOT NULL,
                category TEXT NOT NULL,
                title TEXT NOT NULL,
                message TEXT NOT NULL,
                metric_value REAL,
                threshold_value REAL,
                status TEXT NOT NULL DEFAULT 'active',
                data_source TEXT NOT NULL DEFAULT 'live',
                triggered_at TEXT NOT NULL,
                last_seen_at TEXT NOT NULL,
                acknowledged_at TEXT,
                acknowledged_by TEXT,
                resolved_at TEXT
            )
            """
        )
        conn.execute(
            """
            CREATE INDEX IF NOT EXISTS idx_alerts_status_device
            ON alerts (status, device_name)
            """
        )

        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                timestamp TEXT NOT NULL,
                device_name TEXT,
                severity TEXT NOT NULL DEFAULT 'info',
                event_type TEXT NOT NULL,
                message TEXT NOT NULL,
                details_json TEXT,
                data_source TEXT NOT NULL DEFAULT 'system'
            )
            """
        )
        conn.execute(
            """
            CREATE INDEX IF NOT EXISTS idx_events_timestamp
            ON events (id DESC)
            """
        )

        bootstrap_row = conn.execute(
            "SELECT value FROM app_metadata WHERE key = 'devices_json_bootstrap'"
        ).fetchone()
        if bootstrap_row is None:
            # A pre-existing devices table indicates an upgraded installation.
            # Mark it complete without syncing JSON, so removed inventory rows
            # are not silently brought back during the migration.
            state = "complete" if devices_table_existed else "pending"
            conn.execute(
                "INSERT INTO app_metadata (key, value) VALUES ('devices_json_bootstrap', ?)",
                (state,),
            )
        else:
            state = bootstrap_row["value"]

        if state == "pending" and devices_json_path:
            _, loaded = _sync_devices_from_json(conn, devices_json_path)
            if loaded:
                conn.execute(
                    "UPDATE app_metadata SET value = 'complete' WHERE key = 'devices_json_bootstrap'"
                )


def _sync_devices_from_json(conn: Any, devices_json_path: str) -> Tuple[int, bool]:
    """Import a valid JSON inventory in the caller's transaction."""
    path = Path(devices_json_path)
    if not path.exists():
        return 0, False

    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        logger.warning("Failed to read %s: %s", devices_json_path, exc)
        return 0, False

    if not isinstance(raw, list):
        logger.warning("Ignoring %s because the device inventory must be a JSON list", devices_json_path)
        return 0, False

    now = datetime.now(timezone.utc).isoformat()
    inserted = 0
    for item in raw:
        if not isinstance(item, dict):
            continue
        name = str(item.get("name", "")).strip()
        ip = str(item.get("ip", "")).strip()
        if not name or not ip:
            continue

        defaults = _infer_device_defaults(name)
        cursor = conn.execute(
            """
            INSERT OR IGNORE INTO devices (
                name, ip, hostname, device_type, role, vendor,
                location, poll_mode, ssh_port, snmp_enabled,
                snmp_version, snmp_port, enabled, created_at, updated_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                name,
                ip,
                item.get("hostname") or name,
                item.get("device_type") or defaults["device_type"],
                item.get("role") or defaults["role"],
                item.get("vendor") or defaults["vendor"],
                item.get("location"),
                item.get("poll_mode", "auto"),
                int(item.get("ssh_port", 22)),
                1 if item.get("snmp_enabled", False) else 0,
                item.get("snmp_version", "2c"),
                int(item.get("snmp_port", 161)),
                1 if item.get("enabled", True) else 0,
                now,
                now,
            ),
        )
        inserted += cursor.rowcount

    if inserted:
        logger.info("Imported %d device(s) from %s", inserted, devices_json_path)
    return inserted, True


def sync_devices_from_json(db_path: str, devices_json_path: str) -> int:
    """
    Backward-compatible bootstrap helper; imports only while bootstrap is pending.
    """
    with db_session(db_path) as conn:
        state = conn.execute(
            "SELECT value FROM app_metadata WHERE key = 'devices_json_bootstrap'"
        ).fetchone()
        if state is None or state["value"] != "pending":
            return 0

        inserted, loaded = _sync_devices_from_json(conn, devices_json_path)
        if loaded:
            conn.execute(
                "UPDATE app_metadata SET value = 'complete' WHERE key = 'devices_json_bootstrap'"
            )
        return inserted
