"""Tests for SQLite legacy migration, alert engine lifecycle, and retention pruning."""

from datetime import datetime, timezone
import sqlite3

from netpulse.collectors.base import InterfaceMetric, TelemetryResult
from netpulse.config import load_config
from netpulse.db.repositories import (
    acknowledge_alert,
    get_alerts,
    get_events,
    get_latest_poll_for_device,
)
from netpulse.db.schema import init_db
from netpulse.services.alert_engine import evaluate_alerts


def test_legacy_db_migration_preserves_existing_rows(tmp_path):
    db_file = tmp_path / "legacy.db"
    conn = sqlite3.connect(db_file)
    conn.execute(
        """
        CREATE TABLE polls (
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
    conn.execute(
        """
        INSERT INTO polls (device_name, device_ip, timestamp, reachable, cpu_5s, cpu_1m, cpu_5m, interfaces_up, interfaces_down, uptime)
        VALUES ('Core-Router-01', '10.10.1.1', '2026-11-29T05:00:00+00:00', 1, 24.0, 22.0, 20.0, 18, 2, '42d')
        """
    )
    conn.commit()
    conn.close()

    devices_json = tmp_path / "devices.json"
    devices_json.write_text('[{"name": "Core-Router-01", "ip": "10.10.1.1"}]', encoding="utf-8")

    init_db(str(db_file), str(devices_json))

    latest = get_latest_poll_for_device(str(db_file), "Core-Router-01")
    assert latest is not None
    assert latest["cpu_5s"] == 24.0
    assert latest["data_source"] == "simulated"
    assert latest["reachable"] is True
    assert latest["execution_status"] == "completed"
    assert latest["failure_category"] is None


def test_alert_lifecycle_trigger_ack_and_auto_resolve(tmp_path, monkeypatch):
    db_file = tmp_path / "alerts.db"
    monkeypatch.setenv("NETPULSE_DB_PATH", str(db_file))
    cfg = load_config()
    init_db(str(db_file))

    ts1 = datetime.now(timezone.utc).isoformat()
    down_res = TelemetryResult(
        device_name="Branch-Router-02",
        device_ip="192.168.50.1",
        timestamp=ts1,
        reachable=False,
        data_source="live",
        error="ICMP unreachable",
    )
    evaluate_alerts(str(db_file), cfg, down_res)

    active = get_alerts(str(db_file), status="active")
    assert len(active) == 1
    assert active[0]["rule_key"] == "device_down"
    assert active[0]["severity"] == "critical"

    # Acknowledge alert; next down poll must keep acknowledged status
    acked = acknowledge_alert(str(db_file), active[0]["id"], actor="alice")
    assert acked["status"] == "acknowledged"

    evaluate_alerts(str(db_file), cfg, down_res)
    still_acked = get_alerts(str(db_file), status="acknowledged")
    assert len(still_acked) == 1

    # Recover device with high CPU -> device_down resolves, cpu_high triggers
    up_high_cpu = TelemetryResult(
        device_name="Branch-Router-02",
        device_ip="192.168.50.1",
        timestamp=datetime.now(timezone.utc).isoformat(),
        reachable=True,
        data_source="live",
        cpu_5s=88.0,
        latency_ms=12.0,
        packet_loss_pct=0.0,
        interfaces=[InterfaceMetric(name="Gi0/0", admin_status="up", oper_status="up")],
    )
    evaluate_alerts(str(db_file), cfg, up_high_cpu)

    resolved = get_alerts(str(db_file), status="resolved")
    assert any(a["rule_key"] == "device_down" for a in resolved)

    cpu_alerts = get_alerts(str(db_file), status="active")
    assert any(a["rule_key"] == "cpu_high" and a["severity"] == "critical" for a in cpu_alerts)

    events = get_events(str(db_file), limit=10)
    assert len(events) >= 3
