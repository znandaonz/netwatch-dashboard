"""
Stateful NOC Alert Evaluation Engine.

Evaluates telemetry results against configured thresholds, opens or updates
active alerts, preserves operator acknowledgments, auto-resolves cleared
conditions, and writes immutable audit entries to the `events` table.
"""

import json
import logging
from typing import Any, Dict, List, Optional

from netpulse.collectors.base import TelemetryResult
from netpulse.config import AppConfig
from netpulse.db.connection import db_session

logger = logging.getLogger(__name__)


def _upsert_alert_state(
    conn: Any,
    *,
    device_name: str,
    rule_key: str,
    triggered: bool,
    severity: str,
    category: str,
    title: str,
    message: str,
    metric_value: Optional[float],
    threshold_value: Optional[float],
    data_source: str,
    timestamp: str,
) -> None:
    existing = conn.execute(
        """
        SELECT * FROM alerts
        WHERE device_name = ? AND rule_key = ? AND status IN ('active', 'acknowledged')
        ORDER BY id DESC
        LIMIT 1
        """,
        (device_name, rule_key),
    ).fetchone()

    if triggered:
        if existing is None:
            conn.execute(
                """
                INSERT INTO alerts (
                    device_name, rule_key, severity, category, title, message,
                    metric_value, threshold_value, status, data_source,
                    triggered_at, last_seen_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'active', ?, ?, ?)
                """,
                (
                    device_name,
                    rule_key,
                    severity,
                    category,
                    title,
                    message,
                    metric_value,
                    threshold_value,
                    data_source,
                    timestamp,
                    timestamp,
                ),
            )
            conn.execute(
                """
                INSERT INTO events (timestamp, device_name, severity, event_type, message, details_json, data_source)
                VALUES (?, ?, ?, 'alert_triggered', ?, ?, ?)
                """,
                (
                    timestamp,
                    device_name,
                    severity,
                    f"{title}: {message}",
                    json.dumps(
                        {
                            "rule_key": rule_key,
                            "category": category,
                            "metric_value": metric_value,
                            "threshold_value": threshold_value,
                        }
                    ),
                    data_source,
                ),
            )
        else:
            # Update severity/message/last_seen without overwriting 'acknowledged' state
            conn.execute(
                """
                UPDATE alerts
                SET severity = ?, title = ?, message = ?, metric_value = ?,
                    threshold_value = ?, data_source = ?, last_seen_at = ?
                WHERE id = ?
                """,
                (
                    severity,
                    title,
                    message,
                    metric_value,
                    threshold_value,
                    data_source,
                    timestamp,
                    existing["id"],
                ),
            )
    elif existing is not None:
        conn.execute(
            """
            UPDATE alerts
            SET status = 'resolved', resolved_at = ?, last_seen_at = ?
            WHERE id = ?
            """,
            (timestamp, timestamp, existing["id"]),
        )
        conn.execute(
            """
            INSERT INTO events (timestamp, device_name, severity, event_type, message, details_json, data_source)
            VALUES (?, ?, 'info', 'alert_resolved', ?, ?, ?)
            """,
            (
                timestamp,
                device_name,
                f"Recovered: {existing['title']} resolved automatically",
                json.dumps({"rule_key": rule_key, "alert_id": existing["id"]}),
                data_source,
            ),
        )


def evaluate_alerts(db_path: str, config: AppConfig, result: TelemetryResult) -> None:
    """Evaluate all alert rules for one device poll result."""
    # A failed execution has no authoritative reachability or metric sample.
    # Do not turn an unknown result into a false device-down alert or resolve
    # existing alerts based on missing telemetry.
    if result.execution_status == "failed" or result.reachable is None:
        return

    ts = result.timestamp
    src = result.data_source

    with db_session(db_path) as conn:
        # 1. Device Availability
        _upsert_alert_state(
            conn,
            device_name=result.device_name,
            rule_key="device_down",
            triggered=not result.reachable,
            severity="critical",
            category="availability",
            title=f"{result.device_name} Unreachable",
            message=result.error or f"Device {result.device_ip} failed reachability checks",
            metric_value=0.0 if not result.reachable else 1.0,
            threshold_value=1.0,
            data_source=src,
            timestamp=ts,
        )

        # If unreachable, skip threshold evaluations that have no fresh samples
        if not result.reachable:
            return

        # 2. CPU Utilization (max across 5s / 1m / 5m)
        cpu_candidates = [v for v in (result.cpu_5s, result.cpu_1m, result.cpu_5m) if v is not None]
        if cpu_candidates:
            peak_cpu = max(cpu_candidates)
            if peak_cpu > config.cpu_critical_threshold:
                _upsert_alert_state(
                    conn,
                    device_name=result.device_name,
                    rule_key="cpu_high",
                    triggered=True,
                    severity="critical",
                    category="cpu",
                    title=f"Critical CPU Utilization on {result.device_name}",
                    message=f"CPU reached {peak_cpu:.1f}% (threshold > {config.cpu_critical_threshold:.0f}%)",
                    metric_value=peak_cpu,
                    threshold_value=config.cpu_critical_threshold,
                    data_source=src,
                    timestamp=ts,
                )
            elif peak_cpu >= config.cpu_warning_threshold:
                _upsert_alert_state(
                    conn,
                    device_name=result.device_name,
                    rule_key="cpu_high",
                    triggered=True,
                    severity="warning",
                    category="cpu",
                    title=f"High CPU Utilization on {result.device_name}",
                    message=f"CPU at {peak_cpu:.1f}% (threshold >= {config.cpu_warning_threshold:.0f}%)",
                    metric_value=peak_cpu,
                    threshold_value=config.cpu_warning_threshold,
                    data_source=src,
                    timestamp=ts,
                )
            else:
                _upsert_alert_state(
                    conn,
                    device_name=result.device_name,
                    rule_key="cpu_high",
                    triggered=False,
                    severity="info",
                    category="cpu",
                    title="CPU Normal",
                    message="",
                    metric_value=peak_cpu,
                    threshold_value=config.cpu_warning_threshold,
                    data_source=src,
                    timestamp=ts,
                )

        # 3. Memory Utilization
        if result.memory_pct is not None:
            if result.memory_pct >= config.memory_critical_threshold:
                _upsert_alert_state(
                    conn,
                    device_name=result.device_name,
                    rule_key="memory_high",
                    triggered=True,
                    severity="critical",
                    category="memory",
                    title=f"Critical Memory Pressure on {result.device_name}",
                    message=f"Memory usage at {result.memory_pct:.1f}% (threshold >= {config.memory_critical_threshold:.0f}%)",
                    metric_value=result.memory_pct,
                    threshold_value=config.memory_critical_threshold,
                    data_source=src,
                    timestamp=ts,
                )
            elif result.memory_pct >= config.memory_warning_threshold:
                _upsert_alert_state(
                    conn,
                    device_name=result.device_name,
                    rule_key="memory_high",
                    triggered=True,
                    severity="warning",
                    category="memory",
                    title=f"High Memory Usage on {result.device_name}",
                    message=f"Memory usage at {result.memory_pct:.1f}% (threshold >= {config.memory_warning_threshold:.0f}%)",
                    metric_value=result.memory_pct,
                    threshold_value=config.memory_warning_threshold,
                    data_source=src,
                    timestamp=ts,
                )
            else:
                _upsert_alert_state(
                    conn,
                    device_name=result.device_name,
                    rule_key="memory_high",
                    triggered=False,
                    severity="info",
                    category="memory",
                    title="Memory Normal",
                    message="",
                    metric_value=result.memory_pct,
                    threshold_value=config.memory_warning_threshold,
                    data_source=src,
                    timestamp=ts,
                )

        # 4. ICMP Latency
        if result.latency_ms is not None:
            if result.latency_ms >= config.latency_critical_ms:
                _upsert_alert_state(
                    conn,
                    device_name=result.device_name,
                    rule_key="latency_high",
                    triggered=True,
                    severity="critical",
                    category="latency",
                    title=f"Critical Latency on {result.device_name}",
                    message=f"ICMP RTT {result.latency_ms:.1f} ms (threshold >= {config.latency_critical_ms:.0f} ms)",
                    metric_value=result.latency_ms,
                    threshold_value=config.latency_critical_ms,
                    data_source=src,
                    timestamp=ts,
                )
            elif result.latency_ms >= config.latency_warning_ms:
                _upsert_alert_state(
                    conn,
                    device_name=result.device_name,
                    rule_key="latency_high",
                    triggered=True,
                    severity="warning",
                    category="latency",
                    title=f"Elevated Latency on {result.device_name}",
                    message=f"ICMP RTT {result.latency_ms:.1f} ms (threshold >= {config.latency_warning_ms:.0f} ms)",
                    metric_value=result.latency_ms,
                    threshold_value=config.latency_warning_ms,
                    data_source=src,
                    timestamp=ts,
                )
            else:
                _upsert_alert_state(
                    conn,
                    device_name=result.device_name,
                    rule_key="latency_high",
                    triggered=False,
                    severity="info",
                    category="latency",
                    title="Latency Normal",
                    message="",
                    metric_value=result.latency_ms,
                    threshold_value=config.latency_warning_ms,
                    data_source=src,
                    timestamp=ts,
                )

        # 5. Packet Loss (on reachable/degraded paths)
        if result.packet_loss_pct is not None:
            if result.packet_loss_pct >= config.packet_loss_critical_pct:
                _upsert_alert_state(
                    conn,
                    device_name=result.device_name,
                    rule_key="packet_loss",
                    triggered=True,
                    severity="critical",
                    category="packet_loss",
                    title=f"Severe Packet Loss on {result.device_name}",
                    message=f"Packet loss at {result.packet_loss_pct:.1f}%",
                    metric_value=result.packet_loss_pct,
                    threshold_value=config.packet_loss_critical_pct,
                    data_source=src,
                    timestamp=ts,
                )
            elif result.packet_loss_pct >= config.packet_loss_warning_pct:
                _upsert_alert_state(
                    conn,
                    device_name=result.device_name,
                    rule_key="packet_loss",
                    triggered=True,
                    severity="warning",
                    category="packet_loss",
                    title=f"Packet Loss Detected on {result.device_name}",
                    message=f"Packet loss at {result.packet_loss_pct:.1f}%",
                    metric_value=result.packet_loss_pct,
                    threshold_value=config.packet_loss_warning_pct,
                    data_source=src,
                    timestamp=ts,
                )
            else:
                _upsert_alert_state(
                    conn,
                    device_name=result.device_name,
                    rule_key="packet_loss",
                    triggered=False,
                    severity="info",
                    category="packet_loss",
                    title="Packet Loss Cleared",
                    message="",
                    metric_value=result.packet_loss_pct,
                    threshold_value=config.packet_loss_warning_pct,
                    data_source=src,
                    timestamp=ts,
                )

        # 6. Admin-up interfaces operationally down
        if result.interfaces:
            down_admin_up: List[str] = [
                i.name
                for i in result.interfaces
                if i.admin_status == "up" and i.oper_status == "down"
            ]
            _upsert_alert_state(
                conn,
                device_name=result.device_name,
                rule_key="interface_down",
                triggered=len(down_admin_up) > 0,
                severity="warning",
                category="interface",
                title=f"Interface Down on {result.device_name}",
                message=f"Admin-up interface(s) operationally down: {', '.join(down_admin_up[:5])}",
                metric_value=float(len(down_admin_up)),
                threshold_value=0.0,
                data_source=src,
                timestamp=ts,
            )
