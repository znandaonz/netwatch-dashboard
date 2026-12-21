"""
Database repository functions for NetPulse Monitor.

All queries use parameterized SQL placeholders to prevent SQL injection and
return normalized Python dicts ready for JSON serialization.
"""

from datetime import datetime, timedelta, timezone
import json
import sqlite3
from typing import Any, Dict, List, Optional

from netpulse.db.connection import db_session

POLL_SELECT_COLUMNS = """
    id, device_name, device_ip, timestamp, reachable,
    cpu_5s, cpu_1m, cpu_5m, interfaces_up, interfaces_down,
    uptime, error, data_source, collector_used,
    icmp_reachable, ssh_reachable, snmp_reachable,
    latency_ms, latency_min_ms, latency_max_ms, jitter_ms, packet_loss_pct,
    memory_used_mb, memory_total_mb, memory_pct,
    rx_bps, tx_bps, poll_duration_ms, execution_status, failure_category
"""


def _format_poll_row(row: Any) -> Dict[str, Any]:
    item = dict(row)
    item["execution_status"] = item.get("execution_status") or "completed"
    item["reachable"] = (
        None if item["execution_status"] == "failed" else bool(item["reachable"])
    )
    for flag_col in ("icmp_reachable", "ssh_reachable", "snmp_reachable"):
        if item.get(flag_col) is not None:
            item[flag_col] = bool(item[flag_col])
    return item


def _format_device_row(row: Any) -> Dict[str, Any]:
    item = dict(row)
    item["snmp_enabled"] = bool(item["snmp_enabled"])
    item["ssh_enabled"] = bool(item.get("ssh_enabled", True))
    item["enabled"] = bool(item["enabled"])
    item["archived"] = bool(item.get("archived_at"))
    # Never expose raw secret values in generic device DTOs; indicate configuration status only
    item["has_custom_ssh_credentials"] = bool(item.get("ssh_username") and item.get("ssh_password_env"))
    item["has_custom_snmp_community"] = bool(item.get("snmp_community_env"))
    return item


# ---------------------------------------------------------------------------
# Device Inventory CRUD
# ---------------------------------------------------------------------------


def list_devices(
    db_path: str, enabled_only: bool = False, include_archived: bool = False
) -> List[Dict[str, Any]]:
    query = "SELECT * FROM devices"
    conditions = []
    if enabled_only:
        conditions.append("enabled = 1")
    if not include_archived:
        conditions.append("archived_at IS NULL")
    if conditions:
        query += " WHERE " + " AND ".join(conditions)
    query += " ORDER BY name ASC"
    with db_session(db_path) as conn:
        rows = conn.execute(query).fetchall()
    return [_format_device_row(r) for r in rows]


def get_device(db_path: str, name: str) -> Optional[Dict[str, Any]]:
    with db_session(db_path) as conn:
        row = conn.execute("SELECT * FROM devices WHERE name = ?", (name,)).fetchone()
    return _format_device_row(row) if row else None


def create_device(db_path: str, payload: Dict[str, Any]) -> Dict[str, Any]:
    now = datetime.now(timezone.utc).isoformat()
    name = str(payload["name"]).strip()
    ip = str(payload["ip"]).strip()
    with db_session(db_path) as conn:
        conn.execute("BEGIN IMMEDIATE")
        if conn.execute("SELECT 1 FROM devices WHERE lower(name) = lower(?)", (name,)).fetchone():
            raise sqlite3.IntegrityError(f"Device name '{name}' already exists.")
        if conn.execute(
            "SELECT 1 FROM devices WHERE archived_at IS NULL AND lower(ip) = lower(?)", (ip,)
        ).fetchone():
            raise sqlite3.IntegrityError(f"A device with target '{ip}' already exists.")
        conn.execute(
            """
            INSERT INTO devices (
                name, ip, hostname, device_type, role, vendor, model, os_version,
                location, poll_mode, ssh_port, ssh_username, ssh_password_env, ssh_enabled,
                snmp_enabled, snmp_version, snmp_port, snmp_community_env,
                enabled, description, created_at, updated_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                name,
                ip,
                payload.get("hostname") or name,
                payload.get("device_type", "cisco_ios"),
                payload.get("role", "router"),
                payload.get("vendor", "Cisco"),
                payload.get("model"),
                payload.get("os_version"),
                payload.get("location"),
                payload.get("poll_mode", "auto"),
                int(payload.get("ssh_port", 22)),
                payload.get("ssh_username"),
                payload.get("ssh_password_env"),
                1 if payload.get("ssh_enabled", True) else 0,
                1 if payload.get("snmp_enabled", False) else 0,
                payload.get("snmp_version", "2c"),
                int(payload.get("snmp_port", 161)),
                payload.get("snmp_community_env"),
                1 if payload.get("enabled", True) else 0,
                payload.get("description"),
                now,
                now,
            ),
        )
        conn.execute(
            """
            INSERT INTO events (timestamp, device_name, severity, event_type, message, data_source)
            VALUES (?, ?, 'info', 'device_added', ?, 'system')
            """,
            (now, name, f"Added device {name} ({ip}) [role={payload.get('role', 'router')}, mode={payload.get('poll_mode', 'auto')}]"),
        )
    created = get_device(db_path, name)
    assert created is not None
    return created


def update_device(db_path: str, name: str, updates: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    allowed_fields = {
        "ip",
        "hostname",
        "device_type",
        "role",
        "vendor",
        "model",
        "os_version",
        "location",
        "poll_mode",
        "ssh_port",
        "ssh_username",
        "ssh_password_env",
        "ssh_enabled",
        "snmp_enabled",
        "snmp_version",
        "snmp_port",
        "snmp_community_env",
        "enabled",
        "description",
    }
    set_clauses: List[str] = []
    params: List[Any] = []

    for key, value in updates.items():
        if key not in allowed_fields:
            continue
        if key in ("snmp_enabled", "ssh_enabled", "enabled"):
            value = 1 if value else 0
        elif key in ("ssh_port", "snmp_port"):
            value = int(value)
        set_clauses.append(f"{key} = ?")
        params.append(value)

    if not set_clauses:
        return get_device(db_path, name)

    set_clauses.append("updated_at = ?")
    params.append(datetime.now(timezone.utc).isoformat())
    params.append(name)

    with db_session(db_path) as conn:
        if "ip" in updates:
            conn.execute("BEGIN IMMEDIATE")
            duplicate = conn.execute(
                "SELECT 1 FROM devices WHERE archived_at IS NULL AND lower(ip) = lower(?) AND name != ?",
                (str(updates["ip"]).strip(), name),
            ).fetchone()
            if duplicate:
                raise sqlite3.IntegrityError(
                    f"A device with target '{updates['ip']}' already exists."
                )
        cursor = conn.execute(
            f"UPDATE devices SET {', '.join(set_clauses)} WHERE name = ?",
            tuple(params),
        )
        if cursor.rowcount == 0:
            return None
    return get_device(db_path, name)


def delete_device(db_path: str, name: str) -> bool:
    with db_session(db_path) as conn:
        cursor = conn.execute("DELETE FROM devices WHERE name = ?", (name,))
        return cursor.rowcount > 0


def set_device_archived(
    db_path: str, name: str, archived: bool
) -> Optional[Dict[str, Any]]:
    """Archive or restore inventory atomically while retaining related history."""
    now = datetime.now(timezone.utc).isoformat()
    with db_session(db_path) as conn:
        conn.execute("BEGIN IMMEDIATE")
        row = conn.execute("SELECT archived_at FROM devices WHERE name = ?", (name,)).fetchone()
        if row is None:
            return None
        currently_archived = row["archived_at"] is not None
        if currently_archived != archived:
            if not archived:
                device = conn.execute("SELECT ip FROM devices WHERE name = ?", (name,)).fetchone()
                duplicate = conn.execute(
                    "SELECT name FROM devices WHERE archived_at IS NULL AND lower(ip) = lower(?) AND name != ? LIMIT 1",
                    (device["ip"], name),
                ).fetchone()
                if duplicate:
                    raise sqlite3.IntegrityError(
                        f"Cannot restore '{name}': target '{device['ip']}' is already assigned to '{duplicate['name']}'."
                    )
            conn.execute(
                "UPDATE devices SET archived_at = ?, updated_at = ? WHERE name = ?",
                (now if archived else None, now, name),
            )
            action = "device_archived" if archived else "device_restored"
            verb = "Archived" if archived else "Restored"
            conn.execute(
                """
                INSERT INTO events (timestamp, device_name, severity, event_type, message, data_source)
                VALUES (?, ?, 'info', ?, ?, 'system')
                """,
                (now, name, action, f"{verb} device {name} in inventory"),
            )
    return get_device(db_path, name)


def update_device_discovered_metadata(
    db_path: str,
    name: str,
    hostname: Optional[str] = None,
    vendor: Optional[str] = None,
    model: Optional[str] = None,
    os_version: Optional[str] = None,
) -> None:
    fields: Dict[str, Any] = {}
    if hostname:
        fields["hostname"] = hostname
    if vendor:
        fields["vendor"] = vendor
    if model:
        fields["model"] = model
    if os_version:
        fields["os_version"] = os_version
    if fields:
        update_device(db_path, name, fields)


# ---------------------------------------------------------------------------
# Poll History & Latest Snapshot
# ---------------------------------------------------------------------------


def save_poll(
    db_path: str,
    *,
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
    collector_used: str = "icmp+ssh",
    icmp_reachable: Optional[bool] = None,
    ssh_reachable: Optional[bool] = None,
    snmp_reachable: Optional[bool] = None,
    latency_ms: Optional[float] = None,
    latency_min_ms: Optional[float] = None,
    latency_max_ms: Optional[float] = None,
    jitter_ms: Optional[float] = None,
    packet_loss_pct: Optional[float] = None,
    memory_used_mb: Optional[float] = None,
    memory_total_mb: Optional[float] = None,
    memory_pct: Optional[float] = None,
    rx_bps: Optional[float] = None,
    tx_bps: Optional[float] = None,
    poll_duration_ms: Optional[int] = None,
    execution_status: str = "completed",
    failure_category: Optional[str] = None,
) -> int:
    def _opt_bool(v: Optional[bool]) -> Optional[int]:
        return None if v is None else (1 if v else 0)

    with db_session(db_path) as conn:
        cursor = conn.execute(
            """
            INSERT INTO polls (
                device_name, device_ip, timestamp, reachable,
                cpu_5s, cpu_1m, cpu_5m, interfaces_up, interfaces_down,
                uptime, error, data_source, collector_used,
                icmp_reachable, ssh_reachable, snmp_reachable,
                latency_ms, latency_min_ms, latency_max_ms, jitter_ms, packet_loss_pct,
                memory_used_mb, memory_total_mb, memory_pct,
                rx_bps, tx_bps, poll_duration_ms, execution_status, failure_category
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                device_name,
                device_ip,
                timestamp,
                1 if reachable else 0,
                cpu_5s,
                cpu_1m,
                cpu_5m,
                interfaces_up,
                interfaces_down,
                uptime,
                error,
                data_source,
                collector_used,
                _opt_bool(icmp_reachable),
                _opt_bool(ssh_reachable),
                _opt_bool(snmp_reachable),
                latency_ms,
                latency_min_ms,
                latency_max_ms,
                jitter_ms,
                packet_loss_pct,
                memory_used_mb,
                memory_total_mb,
                memory_pct,
                rx_bps,
                tx_bps,
                poll_duration_ms,
                execution_status,
                failure_category,
            ),
        )
        return int(cursor.lastrowid)


def get_latest_poll_for_device(db_path: str, device_name: str) -> Optional[Dict[str, Any]]:
    with db_session(db_path) as conn:
        row = conn.execute(
            f"""
            SELECT {POLL_SELECT_COLUMNS}
            FROM polls
            WHERE device_name = ?
            ORDER BY id DESC
            LIMIT 1
            """,
            (device_name,),
        ).fetchone()
    return _format_poll_row(row) if row else None


def get_latest_successful_poll_for_device(db_path: str, device_name: str) -> Optional[Dict[str, Any]]:
    """Return the newest usable telemetry sample, excluding failed executions."""
    with db_session(db_path) as conn:
        row = conn.execute(
            f"""
            SELECT {POLL_SELECT_COLUMNS}
            FROM polls
            WHERE device_name = ? AND COALESCE(execution_status, 'completed') IN ('completed', 'partial')
            ORDER BY id DESC LIMIT 1
            """,
            (device_name,),
        ).fetchone()
    return _format_poll_row(row) if row else None


def get_device_history(
    db_path: str,
    device_name: str,
    limit: int = 60,
    since_minutes: Optional[int] = None,
) -> List[Dict[str, Any]]:
    with db_session(db_path) as conn:
        if since_minutes is not None and since_minutes > 0:
            cutoff = (datetime.now(timezone.utc) - timedelta(minutes=since_minutes)).isoformat()
            rows = conn.execute(
                f"""
                SELECT {POLL_SELECT_COLUMNS}
                FROM polls
                WHERE device_name = ? AND timestamp >= ?
                ORDER BY id DESC
                LIMIT ?
                """,
                (device_name, cutoff, limit),
            ).fetchall()
        else:
            rows = conn.execute(
                f"""
                SELECT {POLL_SELECT_COLUMNS}
                FROM polls
                WHERE device_name = ?
                ORDER BY id DESC
                LIMIT ?
                """,
                (device_name, limit),
            ).fetchall()

    return [_format_poll_row(r) for r in reversed(rows)]


def get_fleet_history(
    db_path: str,
    since_minutes: int = 60,
    limit: int = 120,
) -> List[Dict[str, Any]]:
    """
    Aggregate fleet-wide historical metrics bucketed by minute so overview
    charts plot real historical CPU, memory, latency, packet loss, and RX/TX bps.
    """
    cutoff = (datetime.now(timezone.utc) - timedelta(minutes=max(1, since_minutes))).isoformat()
    with db_session(db_path) as conn:
        rows = conn.execute(
            """
            SELECT
                substr(timestamp, 1, 16) || ':00+00:00' AS bucket_ts,
                COUNT(*) AS sample_count,
                SUM(CASE WHEN reachable = 1 THEN 1 ELSE 0 END) AS online_samples,
                AVG(CASE WHEN reachable = 1 THEN cpu_5s END) AS avg_cpu_5s,
                AVG(CASE WHEN reachable = 1 THEN memory_pct END) AS avg_memory_pct,
                AVG(CASE WHEN reachable = 1 THEN latency_ms END) AS avg_latency_ms,
                AVG(packet_loss_pct) AS avg_packet_loss_pct,
                SUM(CASE WHEN reachable = 1 THEN COALESCE(rx_bps, 0) ELSE 0 END) AS total_rx_bps,
                SUM(CASE WHEN reachable = 1 THEN COALESCE(tx_bps, 0) ELSE 0 END) AS total_tx_bps,
                SUM(CASE WHEN data_source = 'live' THEN 1 ELSE 0 END) AS live_samples,
                SUM(CASE WHEN data_source = 'simulated' THEN 1 ELSE 0 END) AS simulated_samples
            FROM polls
            WHERE timestamp >= ?
            GROUP BY substr(timestamp, 1, 16)
            ORDER BY bucket_ts DESC
            LIMIT ?
            """,
            (cutoff, limit),
        ).fetchall()

    points: List[Dict[str, Any]] = []
    for r in reversed(rows):
        points.append(
            {
                "timestamp": r["bucket_ts"],
                "sample_count": r["sample_count"],
                "online_samples": r["online_samples"],
                "avg_cpu_5s": round(r["avg_cpu_5s"], 1) if r["avg_cpu_5s"] is not None else None,
                "avg_memory_pct": round(r["avg_memory_pct"], 1) if r["avg_memory_pct"] is not None else None,
                "avg_latency_ms": round(r["avg_latency_ms"], 2) if r["avg_latency_ms"] is not None else None,
                "avg_packet_loss_pct": round(r["avg_packet_loss_pct"], 1) if r["avg_packet_loss_pct"] is not None else None,
                "total_rx_bps": round(r["total_rx_bps"], 2) if r["total_rx_bps"] is not None else 0.0,
                "total_tx_bps": round(r["total_tx_bps"], 2) if r["total_tx_bps"] is not None else 0.0,
                "live_samples": r["live_samples"],
                "simulated_samples": r["simulated_samples"],
            }
        )
    return points


# ---------------------------------------------------------------------------
# Interfaces & Interface History
# ---------------------------------------------------------------------------


def get_device_interfaces(db_path: str, device_name: str) -> List[Dict[str, Any]]:
    with db_session(db_path) as conn:
        rows = conn.execute(
            """
            SELECT *
            FROM device_interfaces
            WHERE device_name = ?
            ORDER BY name ASC
            """,
            (device_name,),
        ).fetchall()
    return [dict(r) for r in rows]


def upsert_device_interfaces(
    db_path: str,
    device_name: str,
    interfaces: List[Dict[str, Any]],
    timestamp: str,
    data_source: str,
) -> None:
    with db_session(db_path) as conn:
        seen_names = {str(i["name"]) for i in interfaces}
        existing = conn.execute(
            "SELECT name FROM device_interfaces WHERE device_name = ?", (device_name,)
        ).fetchall()
        missing_names = [r["name"] for r in existing if r["name"] not in seen_names]
        for name in missing_names:
            conn.execute(
                "UPDATE device_interfaces SET oper_status = 'unknown' WHERE device_name = ? AND name = ?",
                (device_name, name),
            )
            conn.execute(
                "INSERT INTO interface_samples (device_name, interface_name, timestamp, oper_status, data_source) VALUES (?, ?, ?, 'unknown', ?)",
                (device_name, name, timestamp, data_source),
            )
        for intf in interfaces:
            name = intf["name"]
            conn.execute(
                """
                INSERT INTO device_interfaces (
                    device_name, name, description, ip_address, mac_address,
                    admin_status, oper_status, speed_mbps, rx_bps, tx_bps,
                    in_octets, out_octets, in_errors, out_errors,
                    in_discards, out_discards, data_source, updated_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(device_name, name) DO UPDATE SET
                    description = COALESCE(excluded.description, device_interfaces.description),
                    ip_address = COALESCE(excluded.ip_address, device_interfaces.ip_address),
                    mac_address = COALESCE(excluded.mac_address, device_interfaces.mac_address),
                    admin_status = excluded.admin_status,
                    oper_status = excluded.oper_status,
                    speed_mbps = COALESCE(excluded.speed_mbps, device_interfaces.speed_mbps),
                    rx_bps = excluded.rx_bps,
                    tx_bps = excluded.tx_bps,
                    in_octets = COALESCE(excluded.in_octets, device_interfaces.in_octets),
                    out_octets = COALESCE(excluded.out_octets, device_interfaces.out_octets),
                    in_errors = excluded.in_errors,
                    out_errors = excluded.out_errors,
                    in_discards = excluded.in_discards,
                    out_discards = excluded.out_discards,
                    data_source = excluded.data_source,
                    updated_at = excluded.updated_at
                """,
                (
                    device_name,
                    name,
                    intf.get("description"),
                    intf.get("ip_address"),
                    intf.get("mac_address"),
                    intf.get("admin_status"),
                    intf.get("oper_status"),
                    intf.get("speed_mbps"),
                    intf.get("rx_bps"),
                    intf.get("tx_bps"),
                    intf.get("in_octets"),
                    intf.get("out_octets"),
                    int(intf.get("in_errors") or 0),
                    int(intf.get("out_errors") or 0),
                    int(intf.get("in_discards") or 0),
                    int(intf.get("out_discards") or 0),
                    data_source,
                    timestamp,
                ),
            )

            conn.execute(
                """
                INSERT INTO interface_samples (
                    device_name, interface_name, timestamp, oper_status,
                    rx_bps, tx_bps, in_errors, out_errors, in_discards, out_discards, data_source
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    device_name,
                    name,
                    timestamp,
                    intf.get("oper_status"),
                    intf.get("rx_bps"),
                    intf.get("tx_bps"),
                    int(intf.get("in_errors") or 0),
                    int(intf.get("out_errors") or 0),
                    int(intf.get("in_discards") or 0),
                    int(intf.get("out_discards") or 0),
                    data_source,
                ),
            )


def get_interface_history(
    db_path: str,
    device_name: str,
    interface_name: str,
    limit: int = 120,
    since_minutes: Optional[int] = None,
) -> List[Dict[str, Any]]:
    with db_session(db_path) as conn:
        if since_minutes is not None and since_minutes > 0:
            cutoff = (datetime.now(timezone.utc) - timedelta(minutes=since_minutes)).isoformat()
            rows = conn.execute(
                """
                SELECT *
                FROM interface_samples
                WHERE device_name = ? AND interface_name = ? AND timestamp >= ?
                ORDER BY id DESC
                LIMIT ?
                """,
                (device_name, interface_name, cutoff, limit),
            ).fetchall()
        else:
            rows = conn.execute(
                """
                SELECT *
                FROM interface_samples
                WHERE device_name = ? AND interface_name = ?
                ORDER BY id DESC
                LIMIT ?
                """,
                (device_name, interface_name, limit),
            ).fetchall()
    return [dict(r) for r in reversed(rows)]


# ---------------------------------------------------------------------------
# Topology (CDP / LLDP / Manual / Discovered)
# ---------------------------------------------------------------------------


def upsert_topology_links(
    db_path: str,
    source_device: str,
    links: List[Dict[str, Any]],
    timestamp: str,
    data_source: str,
) -> None:
    with db_session(db_path) as conn:
        seen = {
            (str(link["source_interface"]), str(link["target_device"]), str(link["target_interface"]), str(link.get("protocol", "cdp")))
            for link in links
        }
        existing = conn.execute(
            "SELECT id, source_interface, target_device, target_interface, protocol FROM topology_links WHERE source_device = ? AND protocol != 'manual'",
            (source_device,),
        ).fetchall()
        for row in existing:
            key = (row["source_interface"], row["target_device"], row["target_interface"], row["protocol"])
            if key not in seen:
                conn.execute("UPDATE topology_links SET status = 'unknown' WHERE id = ?", (row["id"],))
        for link in links:
            conn.execute(
                """
                INSERT INTO topology_links (
                    source_device, source_interface, target_device, target_interface,
                    target_ip, target_platform, protocol, status, data_source, last_seen
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(source_device, source_interface, target_device, target_interface, protocol)
                DO UPDATE SET
                    target_ip = COALESCE(excluded.target_ip, topology_links.target_ip),
                    target_platform = COALESCE(excluded.target_platform, topology_links.target_platform),
                    status = excluded.status,
                    data_source = excluded.data_source,
                    last_seen = excluded.last_seen
                """,
                (
                    source_device,
                    link["source_interface"],
                    link["target_device"],
                    link["target_interface"],
                    link.get("target_ip"),
                    link.get("target_platform"),
                    link.get("protocol", "cdp"),
                    link.get("status", "up"),
                    data_source,
                    timestamp,
                ),
            )


def create_manual_topology_link(db_path: str, payload: Dict[str, Any]) -> Dict[str, Any]:
    """Create or update an operator-configured manual topology link."""
    now = datetime.now(timezone.utc).isoformat()
    source_device = str(payload["source_device"]).strip()
    source_interface = str(payload["source_interface"]).strip()
    target_device = str(payload["target_device"]).strip()
    target_interface = str(payload["target_interface"]).strip()
    status = str(payload.get("status", "up")).lower()

    with db_session(db_path) as conn:
        conn.execute(
            """
            INSERT INTO topology_links (
                source_device, source_interface, target_device, target_interface,
                target_ip, target_platform, protocol, status, data_source, last_seen
            )
            VALUES (?, ?, ?, ?, ?, ?, 'manual', ?, 'system', ?)
            ON CONFLICT(source_device, source_interface, target_device, target_interface, protocol)
            DO UPDATE SET
                status = excluded.status,
                last_seen = excluded.last_seen
            """,
            (
                source_device,
                source_interface,
                target_device,
                target_interface,
                payload.get("target_ip"),
                payload.get("target_platform") or "Manual Link",
                status,
                now,
            ),
        )
        row = conn.execute(
            """
            SELECT * FROM topology_links
            WHERE source_device = ? AND source_interface = ?
              AND target_device = ? AND target_interface = ? AND protocol = 'manual'
            """,
            (source_device, source_interface, target_device, target_interface),
        ).fetchone()
    assert row is not None
    return dict(row)


def delete_topology_link(db_path: str, link_id: int) -> Optional[Dict[str, Any]]:
    """Delete a topology link by ID and return the deleted record if found."""
    with db_session(db_path) as conn:
        row = conn.execute("SELECT * FROM topology_links WHERE id = ?", (link_id,)).fetchone()
        if row is None:
            return None
        conn.execute("DELETE FROM topology_links WHERE id = ?", (link_id,))
    return dict(row)


def get_topology_links(db_path: str) -> List[Dict[str, Any]]:
    with db_session(db_path) as conn:
        rows = conn.execute(
            "SELECT * FROM topology_links ORDER BY source_device ASC, source_interface ASC"
        ).fetchall()
    return [dict(r) for r in rows]


# ---------------------------------------------------------------------------
# Alerts & Events
# ---------------------------------------------------------------------------


def get_alerts(
    db_path: str,
    status: Optional[str] = None,
    severity: Optional[str] = None,
    device_name: Optional[str] = None,
    limit: int = 100,
) -> List[Dict[str, Any]]:
    clauses: List[str] = []
    params: List[Any] = []
    if status and status != "all":
        clauses.append("status = ?")
        params.append(status)
    if severity and severity != "all":
        clauses.append("severity = ?")
        params.append(severity)
    if device_name:
        clauses.append("device_name = ?")
        params.append(device_name)

    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    params.append(limit)
    with db_session(db_path) as conn:
        rows = conn.execute(
            f"""
            SELECT * FROM alerts
            {where_sql}
            ORDER BY
                CASE status WHEN 'active' THEN 0 WHEN 'acknowledged' THEN 1 ELSE 2 END,
                CASE severity WHEN 'critical' THEN 0 WHEN 'warning' THEN 1 ELSE 2 END,
                id DESC
            LIMIT ?
            """,
            tuple(params),
        ).fetchall()
    return [dict(r) for r in rows]


def acknowledge_alert(db_path: str, alert_id: int, actor: str = "noc-operator") -> Optional[Dict[str, Any]]:
    now = datetime.now(timezone.utc).isoformat()
    with db_session(db_path) as conn:
        cursor = conn.execute(
            """
            UPDATE alerts
            SET status = 'acknowledged', acknowledged_at = ?, acknowledged_by = ?
            WHERE id = ? AND status = 'active'
            """,
            (now, actor, alert_id),
        )
        row = conn.execute("SELECT * FROM alerts WHERE id = ?", (alert_id,)).fetchone()
        if cursor.rowcount > 0 and row is not None:
            conn.execute(
                """
                INSERT INTO events (timestamp, device_name, severity, event_type, message, details_json, data_source)
                VALUES (?, ?, 'info', 'alert_acknowledged', ?, ?, ?)
                """,
                (
                    now,
                    row["device_name"],
                    f"Alert '{row['title']}' acknowledged by {actor}",
                    json.dumps({"alert_id": alert_id, "actor": actor}),
                    row["data_source"],
                ),
            )
    return dict(row) if row else None


def resolve_alert(db_path: str, alert_id: int, actor: str = "noc-operator") -> Optional[Dict[str, Any]]:
    now = datetime.now(timezone.utc).isoformat()
    with db_session(db_path) as conn:
        cursor = conn.execute(
            """
            UPDATE alerts
            SET status = 'resolved', resolved_at = ?
            WHERE id = ? AND status != 'resolved'
            """,
            (now, alert_id),
        )
        row = conn.execute("SELECT * FROM alerts WHERE id = ?", (alert_id,)).fetchone()
        if cursor.rowcount > 0 and row is not None:
            conn.execute(
                """
                INSERT INTO events (timestamp, device_name, severity, event_type, message, details_json, data_source)
                VALUES (?, ?, 'info', 'alert_resolved', ?, ?, ?)
                """,
                (
                    now,
                    row["device_name"],
                    f"Alert '{row['title']}' manually resolved by {actor}",
                    json.dumps({"alert_id": alert_id, "actor": actor}),
                    row["data_source"],
                ),
            )
    return dict(row) if row else None


def record_event(
    db_path: str,
    *,
    device_name: Optional[str],
    severity: str,
    event_type: str,
    message: str,
    details: Optional[Dict[str, Any]] = None,
    data_source: str = "system",
    timestamp: Optional[str] = None,
) -> None:
    ts = timestamp or datetime.now(timezone.utc).isoformat()
    with db_session(db_path) as conn:
        conn.execute(
            """
            INSERT INTO events (timestamp, device_name, severity, event_type, message, details_json, data_source)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                ts,
                device_name,
                severity,
                event_type,
                message,
                json.dumps(details) if details else None,
                data_source,
            ),
        )


def get_events(
    db_path: str,
    limit: int = 50,
    device_name: Optional[str] = None,
    severity: Optional[str] = None,
) -> List[Dict[str, Any]]:
    clauses: List[str] = []
    params: List[Any] = []
    if device_name:
        clauses.append("device_name = ?")
        params.append(device_name)
    if severity and severity != "all":
        clauses.append("severity = ?")
        params.append(severity)
    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    params.append(limit)
    with db_session(db_path) as conn:
        rows = conn.execute(
            f"SELECT * FROM events {where_sql} ORDER BY id DESC LIMIT ?",
            tuple(params),
        ).fetchall()
    results = []
    for row in rows:
        item = dict(row)
        if item.get("details_json"):
            try:
                item["details"] = json.loads(item["details_json"])
            except json.JSONDecodeError:
                item["details"] = None
        else:
            item["details"] = None
        results.append(item)
    return results


def prune_old_telemetry(db_path: str, retention_days: int = 30) -> Dict[str, int]:
    """Delete polls, interface samples, and resolved alerts older than retention_days."""
    cutoff = (datetime.now(timezone.utc) - timedelta(days=retention_days)).isoformat()
    with db_session(db_path) as conn:
        polls_deleted = conn.execute(
            "DELETE FROM polls WHERE timestamp < ?", (cutoff,)
        ).rowcount
        samples_deleted = conn.execute(
            "DELETE FROM interface_samples WHERE timestamp < ?", (cutoff,)
        ).rowcount
        events_deleted = conn.execute(
            "DELETE FROM events WHERE timestamp < ?", (cutoff,)
        ).rowcount
    return {
        "polls_deleted": polls_deleted,
        "samples_deleted": samples_deleted,
        "events_deleted": events_deleted,
    }
