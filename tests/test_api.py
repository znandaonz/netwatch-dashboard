"""Integration tests for the unified Flask REST API."""

import json
import sqlite3
import threading
import time

import pytest

from app import create_app
from netpulse.api import routes as api_routes
from netpulse.collectors.base import IcmpResult, TelemetryResult
from netpulse.config import load_config
from netpulse.db.repositories import save_poll, upsert_device_interfaces, upsert_topology_links
from netpulse.services import poller_service


def _make_test_client(
    tmp_path,
    monkeypatch,
    simulate: bool = True,
    allowed_cidrs: str = "10.0.0.0/8,192.168.0.0/16,127.0.0.0/8,::1/128",
):
    db_file = tmp_path / "test_api.db"
    devices_file = tmp_path / "devices.json"
    devices_file.write_text(
        json.dumps(
            [
                {"name": "Core-Router-01", "ip": "10.10.1.1"},
                {"name": "Branch-Router-02", "ip": "192.168.50.1"},
            ]
        ),
        encoding="utf-8",
    )

    monkeypatch.setenv("NETPULSE_DB_PATH", str(db_file))
    monkeypatch.setenv("DEVICES_FILE", str(devices_file))
    monkeypatch.setenv("SIMULATE_POLLING", "true" if simulate else "false")
    monkeypatch.setenv(
        "DEVICE_ALLOWED_CIDRS",
        allowed_cidrs,
    )
    monkeypatch.setenv("CISCO_SSH_USERNAME", "")
    monkeypatch.setenv("CISCO_SSH_PASSWORD", "")

    cfg = load_config()
    flask_app = create_app(cfg, start_jobs=False)
    flask_app.config["TESTING"] = True
    return flask_app.test_client()


def test_fresh_install_bootstraps_json_once_and_keeps_database_inventory_authoritative(
    tmp_path, monkeypatch
):
    db_file = tmp_path / "fresh_inventory.db"
    devices_file = tmp_path / "devices.json"
    original_inventory = [{"name": "Seed-Router", "ip": "10.1.0.1"}]
    devices_file.write_text(json.dumps(original_inventory), encoding="utf-8")
    monkeypatch.setenv("NETPULSE_DB_PATH", str(db_file))
    monkeypatch.setenv("DEVICES_FILE", str(devices_file))
    monkeypatch.setenv("SIMULATE_POLLING", "true")
    monkeypatch.setenv("DEVICE_ALLOWED_CIDRS", "10.0.0.0/8,192.168.0.0/16")

    first_app = create_app(load_config(), start_jobs=False)
    with first_app.test_client() as client:
        inventory = client.get("/api/devices").get_json()
        assert [device["device_name"] for device in inventory] == ["Seed-Router"]

        changed = client.patch("/api/devices/Seed-Router", json={"location": "Rack-A"})
        assert changed.status_code == 200

    # A restart must preserve DB edits even if the bootstrap file changes.
    devices_file.write_text(
        json.dumps(
            [
                {"name": "Seed-Router", "ip": "10.1.0.99"},
                {"name": "Late-Json-Device", "ip": "10.1.0.2"},
            ]
        ),
        encoding="utf-8",
    )
    second_app = create_app(load_config(), start_jobs=False)
    with second_app.test_client() as client:
        existing = client.get("/api/devices/Seed-Router").get_json()["device"]
        assert existing["ip"] == "10.1.0.1"
        assert existing["location"] == "Rack-A"

        deleted = client.delete("/api/devices/Seed-Router")
        assert deleted.status_code == 200

    # Neither the deleted seed nor newly added JSON entries may be re-imported.
    third_app = create_app(load_config(), start_jobs=False)
    with third_app.test_client() as client:
        assert client.get("/api/devices").get_json() == []


def test_existing_database_migration_preserves_inventory_and_skips_json_seed(
    tmp_path, monkeypatch
):
    db_file = tmp_path / "existing_inventory.db"
    devices_file = tmp_path / "devices.json"
    devices_file.write_text(
        json.dumps(
            [
                {"name": "Configured-Router", "ip": "10.2.0.99"},
                {"name": "Previously-Deleted", "ip": "10.2.0.2"},
            ]
        ),
        encoding="utf-8",
    )

    # Model a pre-marker installation whose database has operator-edited
    # inventory. The JSON file is stale and must not override or add devices.
    conn = sqlite3.connect(db_file)
    conn.execute(
        """
        CREATE TABLE devices (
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
            snmp_enabled INTEGER NOT NULL DEFAULT 0,
            snmp_version TEXT NOT NULL DEFAULT '2c',
            snmp_port INTEGER NOT NULL DEFAULT 161,
            snmp_community_env TEXT,
            enabled INTEGER NOT NULL DEFAULT 1,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        )
        """
    )
    conn.execute(
        """
        INSERT INTO devices (
            name, ip, hostname, device_type, role, vendor, location, poll_mode,
            ssh_port, ssh_username, ssh_password_env, snmp_enabled, snmp_version,
            snmp_port, snmp_community_env, enabled, created_at, updated_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            "Configured-Router", "10.2.0.1", "router-actual", "cisco_ios", "switch",
            "Example Networks", "Rack-B", "live", 2222, "monitor", "ROUTER_PASSWORD",
            1, "2c", 1161, "ROUTER_SNMP", 1,
            "2026-01-01T00:00:00+00:00", "2026-01-02T00:00:00+00:00",
        ),
    )
    conn.commit()
    conn.close()

    monkeypatch.setenv("NETPULSE_DB_PATH", str(db_file))
    monkeypatch.setenv("DEVICES_FILE", str(devices_file))
    monkeypatch.setenv("SIMULATE_POLLING", "true")
    monkeypatch.setenv("DEVICE_ALLOWED_CIDRS", "10.0.0.0/8,192.168.0.0/16")

    migrated_app = create_app(load_config(), start_jobs=False)
    with migrated_app.test_client() as client:
        detail = client.get("/api/devices/Configured-Router").get_json()["device"]
        assert detail["ip"] == "10.2.0.1"
        assert detail["hostname"] == "router-actual"
        assert detail["role"] == "switch"
        assert detail["vendor"] == "Example Networks"
        assert detail["location"] == "Rack-B"
        assert detail["poll_mode"] == "live"
        assert detail["ssh_port"] == 2222
        assert detail["ssh_enabled"] is True
        assert detail["ssh_username"] == "monitor"
        assert detail["ssh_password_env"] == "ROUTER_PASSWORD"
        assert detail["snmp_enabled"] is True
        assert detail["snmp_version"] == "2c"
        assert detail["snmp_port"] == 1161
        assert detail["snmp_community_env"] == "ROUTER_SNMP"
        assert detail["description"] is None

        assert [d["device_name"] for d in client.get("/api/devices").get_json()] == [
            "Configured-Router"
        ]

    # Reinitializing after migration must not import stale JSON entries either.
    restarted_app = create_app(load_config(), start_jobs=False)
    with restarted_app.test_client() as client:
        names = [d["device_name"] for d in client.get("/api/devices").get_json()]
        assert names == ["Configured-Router"]


def test_health_overview_poll_topology_and_alerts_simulated(tmp_path, monkeypatch):
    client = _make_test_client(tmp_path, monkeypatch, simulate=True)

    health = client.get("/api/health")
    assert health.status_code == 200
    assert health.get_json()["status"] == "ok"

    poll_resp = client.post("/api/poll")
    assert poll_resp.status_code == 200
    poll_json = poll_resp.get_json()
    assert poll_json["status"] == "completed"
    assert poll_json["polled"] == 2

    latest = client.get("/api/devices/latest").get_json()
    assert len(latest) == 2
    assert all(row["data_source"] == "simulated" for row in latest)

    overview = client.get("/api/overview").get_json()
    assert overview["total_devices"] == 2
    assert overview["simulated_devices"] == 2
    assert overview["live_devices"] == 0
    assert 0.0 <= overview["health_score"] <= 100.0

    fleet_hist = client.get("/api/history/fleet?minutes=60")
    assert fleet_hist.status_code == 200
    assert len(fleet_hist.get_json()) >= 1

    detail = client.get("/api/devices/Core-Router-01").get_json()
    assert len(detail["interfaces"]) >= 1
    assert len(detail["neighbors"]) >= 1

    topo = client.get("/api/topology").get_json()
    assert topo["summary"]["link_count"] >= 1
    assert topo["summary"]["simulated_links"] >= 1

    alerts = client.get("/api/alerts?status=active").get_json()
    assert any(a["device_name"] == "Branch-Router-02" for a in alerts)
    alert_id = alerts[0]["id"]

    ack = client.post(f"/api/alerts/{alert_id}/acknowledge", json={"actor": "tester"})
    assert ack.status_code == 200
    assert ack.get_json()["status"] == "acknowledged"

    res = client.post(f"/api/alerts/{alert_id}/resolve", json={"actor": "tester"})
    assert res.status_code == 200
    assert res.get_json()["status"] == "resolved"


def test_device_crud_and_live_probe_labeling(tmp_path, monkeypatch):
    client = _make_test_client(tmp_path, monkeypatch, simulate=False)

    # Validation checks
    bad = client.post("/api/devices", json={"name": "BadHost", "ip": "10.0.0.1; rm -rf"})
    assert bad.status_code == 400

    created = client.post(
        "/api/devices",
        json={"name": "Lab-Linux-01", "ip": "127.0.0.1", "role": "server", "device_type": "linux"},
    )
    assert created.status_code == 201

    dup = client.post("/api/devices", json={"name": "Lab-Linux-01", "ip": "127.0.0.1"})
    assert dup.status_code == 409

    # Mock real ICMP probe to test live telemetry path deterministically
    monkeypatch.setattr(
        "netpulse.services.poller_service.probe_icmp",
        lambda ip, count=3, timeout_seconds=1.5: IcmpResult(
            reachable=True,
            latency_ms=1.4,
            latency_min_ms=1.1,
            latency_max_ms=1.8,
            jitter_ms=0.35,
            packet_loss_pct=0.0,
        ),
    )

    live_poll = client.post("/api/devices/Lab-Linux-01/poll")
    assert live_poll.status_code == 200
    payload = live_poll.get_json()
    assert payload["data_source"] == "live"
    assert payload["reachable"] is True
    assert payload["latency_ms"] == 1.4
    assert payload["execution_status"] == "completed"
    assert payload["failure_category"] is None
    assert payload["poll_duration_ms"] >= 0

    history = client.get("/api/history/Lab-Linux-01?limit=10&minutes=60")
    assert history.status_code == 200
    assert len(history.get_json()) == 1

    patched = client.patch("/api/devices/Lab-Linux-01", json={"location": "Rack-B"})
    assert patched.status_code == 200
    assert patched.get_json()["location"] == "Rack-B"
    edited = client.patch(
        "/api/devices/Lab-Linux-01",
        json={
            "hostname": "lab-linux-renamed",
            "description": "Build server in rack B",
            "ssh_enabled": False,
            "snmp_enabled": True,
            "snmp_community_env": "LAB_SNMP_COMMUNITY",
        },
    )
    assert edited.status_code == 200
    assert edited.get_json()["hostname"] == "lab-linux-renamed"
    assert edited.get_json()["description"] == "Build server in rack B"
    assert edited.get_json()["ssh_enabled"] is False
    assert edited.get_json()["snmp_enabled"] is True
    assert "CISCO_SSH_PASSWORD" not in str(edited.get_json())

    deleted = client.delete("/api/devices/Lab-Linux-01")
    assert deleted.status_code == 200
    assert deleted.get_json()["archived"] is True
    assert client.get("/api/history/Lab-Linux-01").status_code == 200
    assert all(
        device["device_name"] != "Lab-Linux-01"
        for device in client.get("/api/devices/latest").get_json()
    )
    archived = client.get("/api/devices?include_archived=true").get_json()
    assert next(device for device in archived if device["device_name"] == "Lab-Linux-01")["archived"] is True

    restored = client.patch("/api/devices/Lab-Linux-01", json={"archived": False})
    assert restored.status_code == 200
    assert restored.get_json()["archived"] is False
    assert len(client.get("/api/history/Lab-Linux-01").get_json()) == 1


@pytest.mark.parametrize(
    "payload,expected",
    [
        ({"ssh_port": 2222, "snmp_port": "1161", "device_type": "linux", "snmp_version": "2c"}, 201),
        ({"ssh_port": "not-a-port"}, 400),
        ({"ssh_port": -1}, 400),
        ({"snmp_port": 65536}, 400),
        ({"device_type": "unsupported"}, 400),
        ({"snmp_version": "3"}, 400),
        ({"ssh_port": None}, 400),
    ],
)
def test_create_device_validates_collector_fields(tmp_path, monkeypatch, payload, expected):
    client = _make_test_client(tmp_path, monkeypatch)
    response = client.post("/api/devices", json={"name": "Validated-Device", "ip": "10.0.0.10", **payload})
    assert response.status_code == expected
    if expected == 201:
        device = response.get_json()
        assert device["ssh_port"] == 2222
        assert device["snmp_port"] == 1161
        assert device["device_type"] == "linux"
        assert device["snmp_version"] == "2c"
    else:
        assert "error" in response.get_json()


def test_device_allowlist_resolves_hostnames_and_rejects_duplicate_targets(tmp_path, monkeypatch):
    client = _make_test_client(
        tmp_path,
        monkeypatch,
        allowed_cidrs="10.10.0.0/16,192.168.50.0/24",
    )
    outside = client.post(
        "/api/devices", json={"name": "Outside-Device", "ip": "172.16.1.10"}
    )
    assert outside.status_code == 400
    assert "allowlist" in outside.get_json()["error"].lower()

    duplicate_ip = client.post(
        "/api/devices", json={"name": "Duplicate-IP", "ip": "10.10.1.1"}
    )
    assert duplicate_ip.status_code == 409

    monkeypatch.setattr(
        "netpulse.collectors.base.socket.getaddrinfo",
        lambda host, port, type=None: [
            (2, 1, 6, "", ("10.10.5.10", 0)),
            (2, 1, 6, "", ("172.16.5.10", 0)),
        ],
    )
    unsafe_hostname = client.post(
        "/api/devices", json={"name": "Unsafe-Name", "ip": "router.lab"}
    )
    assert unsafe_hostname.status_code == 400
    assert "allowlist" in unsafe_hostname.get_json()["error"].lower()

    monkeypatch.setattr(
        "netpulse.collectors.base.socket.getaddrinfo",
        lambda host, port, type=None: [(2, 1, 6, "", ("10.10.4.2", 0))],
    )
    allowed_hostname = client.post(
        "/api/devices", json={"name": "Allowed-Hostname", "ip": "switch.lab"}
    )
    assert allowed_hostname.status_code == 201
    duplicate_hostname = client.post(
        "/api/devices", json={"name": "Hostname-Alias", "ip": "another.lab"}
    )
    assert duplicate_hostname.status_code == 409


def test_poll_rechecks_hostname_resolution_before_network_io(tmp_path, monkeypatch):
    client = _make_test_client(
        tmp_path,
        monkeypatch,
        simulate=False,
        allowed_cidrs="10.10.0.0/16",
    )
    monkeypatch.setattr(
        "netpulse.collectors.base.socket.getaddrinfo",
        lambda host, port, type=None: [(2, 1, 6, "", ("10.10.4.3", 0))],
    )
    created = client.post(
        "/api/devices", json={"name": "DNS-Device", "ip": "dns-device.lab"}
    )
    assert created.status_code == 201

    monkeypatch.setattr(
        "netpulse.collectors.base.socket.getaddrinfo",
        lambda host, port, type=None: [(2, 1, 6, "", ("172.16.4.3", 0))],
    )
    probe_calls = []
    monkeypatch.setattr(
        poller_service,
        "probe_icmp",
        lambda *args, **kwargs: probe_calls.append(args),
    )
    result = client.post("/api/devices/DNS-Device/poll").get_json()
    assert result["execution_status"] == "failed"
    assert result["reachable"] is None
    assert probe_calls == []


def test_cors_is_limited_to_local_frontend_origin(tmp_path, monkeypatch):
    client = _make_test_client(tmp_path, monkeypatch)
    allowed = client.get("/api/health", headers={"Origin": "http://localhost:3000"})
    assert allowed.headers["Access-Control-Allow-Origin"] == "http://localhost:3000"

    denied = client.get("/api/health", headers={"Origin": "https://example.invalid"})
    assert "Access-Control-Allow-Origin" not in denied.headers

    monkeypatch.setenv("CORS_ALLOWED_ORIGINS", "https://example.invalid")
    with pytest.raises(ValueError, match="local frontend origins"):
        load_config()


def test_invalid_device_cidr_configuration_fails_closed(monkeypatch):
    monkeypatch.setenv("DEVICE_ALLOWED_CIDRS", "10.10.0.0/16,not-a-network")
    with pytest.raises(ValueError, match="invalid CIDR"):
        load_config()


def test_device_create_reports_database_errors_without_returning_secrets(tmp_path, monkeypatch):
    client = _make_test_client(tmp_path, monkeypatch)

    def fail_create(*args, **kwargs):
        raise sqlite3.OperationalError("private database detail")

    monkeypatch.setattr(api_routes, "create_device", fail_create)
    response = client.post(
        "/api/devices",
        json={"name": "DB-Failure", "ip": "10.10.9.9", "password": "never-return-this"},
    )
    assert response.status_code == 500
    assert response.get_json() == {"error": "Database operation failed. Please retry."}
    assert "private database detail" not in response.get_data(as_text=True)
    assert "never-return-this" not in response.get_data(as_text=True)


def test_archive_and_restore_preserve_telemetry_alerts_and_topology(tmp_path, monkeypatch):
    client = _make_test_client(tmp_path, monkeypatch, simulate=True)
    cfg = load_config()
    db_path = cfg.db_path
    now = "2026-12-20T00:00:00+00:00"
    save_poll(
        db_path,
        device_name="Core-Router-01",
        device_ip="10.10.1.1",
        timestamp=now,
        reachable=True,
        cpu_5s=42.0,
        data_source="live",
    )
    upsert_device_interfaces(
        db_path,
        "Core-Router-01",
        [{"name": "Gi0/0", "oper_status": "up", "rx_bps": 100.0}],
        now,
        "live",
    )
    upsert_topology_links(
        db_path,
        "Core-Router-01",
        [{
            "source_interface": "Gi0/0",
            "target_device": "Branch-Router-02",
            "target_interface": "Gi0/1",
            "protocol": "cdp",
            "status": "up",
        }],
        now,
        "live",
    )
    from netpulse.services.alert_engine import evaluate_alerts

    evaluate_alerts(
        db_path,
        cfg,
        TelemetryResult(
            device_name="Core-Router-01",
            device_ip="10.10.1.1",
            timestamp=now,
            reachable=False,
            error="test unreachable sample",
        ),
    )

    archived = client.delete("/api/devices/Core-Router-01")
    assert archived.status_code == 200
    assert client.get("/api/history/Core-Router-01").get_json()[0]["cpu_5s"] == 42.0
    assert client.get("/api/devices/Core-Router-01/interfaces").status_code == 200
    assert any(
        alert["device_name"] == "Core-Router-01"
        for alert in client.get("/api/alerts?device_name=Core-Router-01").get_json()
    )
    assert any(
        link["source_device"] == "Core-Router-01"
        for link in client.get("/api/topology").get_json()["links"]
    )
    assert client.post("/api/devices/Core-Router-01/poll").status_code == 404

    restored = client.patch("/api/devices/Core-Router-01", json={"archived": False})
    assert restored.status_code == 200
    assert any(
        device["device_name"] == "Core-Router-01"
        for device in client.get("/api/devices/latest").get_json()
    )


@pytest.mark.parametrize(
    "updates",
    [
        {"ssh_port": 2200, "snmp_port": 1162, "device_type": "cisco_ios", "snmp_version": "2c"},
        {"ssh_port": "invalid"},
        {"ssh_port": -22},
        {"snmp_port": 65536},
        {"device_type": "windows"},
        {"snmp_version": "3"},
        {"snmp_version": None},
    ],
)
def test_patch_device_validates_collector_fields(tmp_path, monkeypatch, updates):
    client = _make_test_client(tmp_path, monkeypatch)
    created = client.post("/api/devices", json={"name": "Patch-Device", "ip": "10.0.0.11"})
    assert created.status_code == 201

    response = client.patch("/api/devices/Patch-Device", json=updates)
    valid = all(value not in ("invalid", "windows", "3", None) for value in updates.values())
    valid = valid and updates.get("ssh_port") != -22 and updates.get("snmp_port") != 65536
    assert response.status_code == (200 if valid else 400)
    if valid:
        for key, value in updates.items():
            assert response.get_json()[key] == value
    else:
        assert "error" in response.get_json()


def test_unreachable_device_is_completed_measurement_not_failed_execution(tmp_path, monkeypatch):
    client = _make_test_client(tmp_path, monkeypatch, simulate=False)
    monkeypatch.setattr(
        "netpulse.services.poller_service.probe_icmp",
        lambda ip, count=3, timeout_seconds=1.5: IcmpResult(
            reachable=False,
            packet_loss_pct=100.0,
            error="ICMP unreachable (100% packet loss)",
        ),
    )

    response = client.post("/api/devices/Branch-Router-02/poll")
    assert response.status_code == 200
    result = response.get_json()
    assert result["reachable"] is False
    assert result["execution_status"] == "completed"
    assert result["failure_category"] is None
    assert result["poll_duration_ms"] >= 0


def test_partial_collection_failure_is_recorded_with_safe_category(tmp_path, monkeypatch):
    db_file = tmp_path / "partial_poll.db"
    devices_file = tmp_path / "devices.json"
    devices_file.write_text(
        json.dumps([{"name": "Core-Router-01", "ip": "10.10.1.1"}]),
        encoding="utf-8",
    )
    monkeypatch.setenv("NETPULSE_DB_PATH", str(db_file))
    monkeypatch.setenv("DEVICES_FILE", str(devices_file))
    monkeypatch.setenv("SIMULATE_POLLING", "false")
    monkeypatch.setenv("DEVICE_ALLOWED_CIDRS", "10.10.0.0/16")
    monkeypatch.setenv("CISCO_SSH_USERNAME", "test-monitor")
    monkeypatch.setenv("CISCO_SSH_PASSWORD", "test-password")
    flask_app = create_app(load_config(), start_jobs=False)

    monkeypatch.setattr(
        "netpulse.services.poller_service.probe_icmp",
        lambda ip, count=3, timeout_seconds=1.5: IcmpResult(
            reachable=True, latency_ms=2.1, packet_loss_pct=0.0
        ),
    )

    def timeout_ssh(**kwargs):
        raise TimeoutError("sensitive connection detail should not be persisted")

    monkeypatch.setattr("netpulse.services.poller_service.collect_cisco_ssh", timeout_ssh)

    with flask_app.test_client() as client:
        response = client.post("/api/devices/Core-Router-01/poll")
        assert response.status_code == 200
        result = response.get_json()
        assert result["reachable"] is True
        assert result["execution_status"] == "partial"
        assert result["failure_category"] == "timeout"
        assert result["poll_duration_ms"] >= 0
        assert "sensitive connection detail" not in str(result)


def test_unexpected_collector_exception_is_persisted_as_failed_with_unknown_reachability(
    tmp_path, monkeypatch
):
    client = _make_test_client(tmp_path, monkeypatch, simulate=False)

    def fail_probe(*args, **kwargs):
        raise RuntimeError("private internal exception text")

    monkeypatch.setattr("netpulse.services.poller_service.probe_icmp", fail_probe)

    response = client.post("/api/devices/Core-Router-01/poll")
    assert response.status_code == 200
    result = response.get_json()
    assert result["reachable"] is None
    assert result["execution_status"] == "failed"
    assert result["failure_category"] == "collector_exception"
    assert result["error"] == "Polling collection failed."
    assert result["poll_duration_ms"] >= 0
    assert "private internal exception text" not in str(result)

    history = client.get("/api/history/Core-Router-01?limit=5").get_json()
    assert len(history) == 1
    assert history[0]["execution_status"] == "failed"
    assert history[0]["reachable"] is None
    assert client.get("/api/alerts?device_name=Core-Router-01").get_json() == []
    overview = client.get("/api/overview").get_json()
    assert overview["unknown_devices"] == 2
    assert overview["offline_devices"] == 0


def test_stale_device_telemetry_is_unknown_and_not_offline(tmp_path, monkeypatch):
    client = _make_test_client(tmp_path, monkeypatch, simulate=True)
    db_path = str(tmp_path / "test_api.db")
    save_poll(
        db_path, device_name="Core-Router-01", device_ip="10.10.1.1",
        timestamp="2020-01-01T00:00:00+00:00", reachable=False,
        execution_status="completed", packet_loss_pct=100.0,
    )
    result = next(row for row in client.get("/api/devices/latest").get_json() if row["device_name"] == "Core-Router-01")
    assert result["freshness_status"] == "stale"
    assert result["reachable"] is None
    overview = client.get("/api/overview").get_json()
    assert overview["stale_devices"] == 1
    assert overview["offline_devices"] == 0
    assert overview["health_score"] is None


def test_failed_latest_attempt_keeps_fresh_successful_sample_separate(tmp_path, monkeypatch):
    client = _make_test_client(tmp_path, monkeypatch, simulate=True)
    db_path = str(tmp_path / "test_api.db")
    from datetime import datetime, timezone
    now = datetime.now(timezone.utc).isoformat()
    save_poll(db_path, device_name="Core-Router-01", device_ip="10.10.1.1", timestamp=now,
              reachable=True, cpu_5s=21.0, execution_status="completed")
    save_poll(db_path, device_name="Core-Router-01", device_ip="10.10.1.1", timestamp=now,
              reachable=False, execution_status="failed", failure_category="timeout")
    result = next(row for row in client.get("/api/devices/latest").get_json() if row["device_name"] == "Core-Router-01")
    assert result["reachable"] is True
    assert result["cpu_5s"] == 21.0
    assert result["latest_attempt_execution_status"] == "failed"
    assert result["freshness_status"] == "fresh"


def test_successful_empty_interface_and_topology_snapshots_mark_unknown_and_preserve_rows(tmp_path, monkeypatch):
    client = _make_test_client(tmp_path, monkeypatch, simulate=True)
    db_path = str(tmp_path / "test_api.db")
    from datetime import datetime, timezone
    now = datetime.now(timezone.utc).isoformat()
    upsert_device_interfaces(db_path, "Core-Router-01", [{"name": "Gi0/0", "oper_status": "down"}], now, "live")
    upsert_topology_links(db_path, "Core-Router-01", [{"source_interface": "Gi0/0", "target_device": "Neighbor", "target_interface": "Gi0/1", "protocol": "cdp", "status": "up"}], now, "live")
    upsert_device_interfaces(db_path, "Core-Router-01", [], now, "live")
    upsert_topology_links(db_path, "Core-Router-01", [], now, "live")
    detail = client.get("/api/devices/Core-Router-01").get_json()
    intf = next(i for i in detail["interfaces"] if i["name"] == "Gi0/0")
    assert intf["oper_status"] == "unknown"
    assert intf["freshness_status"] == "fresh"
    link = next(l for l in detail["neighbors"] if l["target_device"] == "Neighbor")
    assert link["status"] == "unknown"
    assert link["freshness_status"] == "fresh"


def test_failed_collections_do_not_reconcile_interface_or_topology_observations(tmp_path, monkeypatch):
    client = _make_test_client(tmp_path, monkeypatch, simulate=False)
    db_path = str(tmp_path / "test_api.db")
    from datetime import datetime, timezone
    now = datetime.now(timezone.utc).isoformat()
    upsert_device_interfaces(db_path, "Core-Router-01", [{"name": "Gi0/0", "oper_status": "down"}], now, "live")
    upsert_topology_links(db_path, "Core-Router-01", [{"source_interface": "Gi0/0", "target_device": "Neighbor", "target_interface": "Gi0/1", "protocol": "cdp", "status": "up"}], now, "live")
    monkeypatch.setattr(
        poller_service,
        "collect_live_device_telemetry",
        lambda device, config: TelemetryResult(
            device_name=device["name"], device_ip=device["ip"], timestamp=now,
            reachable=None, execution_status="failed", failure_category="timeout",
            interfaces_collected=False, topology_collected=False,
        ),
    )
    assert client.post("/api/devices/Core-Router-01/poll").status_code == 200
    detail = client.get("/api/devices/Core-Router-01").get_json()
    intf = next(i for i in detail["interfaces"] if i["name"] == "Gi0/0")
    link = next(l for l in detail["neighbors"] if l["target_device"] == "Neighbor")
    assert intf["oper_status"] == "down"
    assert link["status"] == "up"


def test_stale_interface_and_topology_observations_are_unknown_not_down(tmp_path, monkeypatch):
    client = _make_test_client(tmp_path, monkeypatch, simulate=True)
    db_path = str(tmp_path / "test_api.db")
    old = "2020-01-01T00:00:00+00:00"
    upsert_device_interfaces(db_path, "Core-Router-01", [{"name": "Gi0/0", "oper_status": "down"}], old, "live")
    upsert_topology_links(db_path, "Core-Router-01", [{"source_interface": "Gi0/0", "target_device": "Neighbor", "target_interface": "Gi0/1", "protocol": "cdp", "status": "up"}], old, "live")
    interfaces = client.get("/api/devices/Core-Router-01/interfaces").get_json()
    intf = next(i for i in interfaces if i["name"] == "Gi0/0")
    link = next(l for l in client.get("/api/topology").get_json()["links"] if l["target_device"] == "Neighbor")
    assert intf["freshness_status"] == "stale"
    assert intf["oper_status"] == "unknown"
    assert link["freshness_status"] == "stale"
    assert link["status"] == "unknown"


def test_fleet_poll_summary_counts_attempt_statuses_and_known_reachability(tmp_path, monkeypatch):
    client = _make_test_client(tmp_path, monkeypatch, simulate=True)
    created = client.post(
        "/api/devices",
        json={"name": "Lab-Device-03", "ip": "10.10.3.1"},
    )
    assert created.status_code == 201

    results = {
        "Core-Router-01": ("completed", True),
        "Branch-Router-02": ("partial", False),
        "Lab-Device-03": ("failed", None),
    }

    def fake_poll(device, config):
        status, reachable = results[device["name"]]
        return TelemetryResult(
            device_name=device["name"],
            device_ip=device["ip"],
            timestamp="2026-12-06T00:00:00+00:00",
            reachable=reachable,
            execution_status=status,
        )

    monkeypatch.setattr(poller_service, "poll_and_persist_device", fake_poll)

    summary = client.post("/api/poll").get_json()
    assert summary["attempted"] == 3
    assert summary["polled"] == 3
    assert summary["completed"] == 1
    assert summary["partial"] == 1
    assert summary["failed"] == 1
    assert summary["online"] == 1
    assert summary["offline"] == 1


def test_manual_and_fleet_polling_do_not_overlap(tmp_path, monkeypatch):
    db_file = tmp_path / "test_concurrency.db"
    devices_file = tmp_path / "devices.json"
    devices_file.write_text(
        json.dumps(
            [
                {"name": "Core-Router-01", "ip": "10.10.1.1"},
                {"name": "Branch-Router-02", "ip": "192.168.50.1"},
            ]
        ),
        encoding="utf-8",
    )
    monkeypatch.setenv("NETPULSE_DB_PATH", str(db_file))
    monkeypatch.setenv("DEVICES_FILE", str(devices_file))
    monkeypatch.setenv("SIMULATE_POLLING", "true")
    monkeypatch.setenv("DEVICE_ALLOWED_CIDRS", "10.10.0.0/16,192.168.50.0/24")

    cfg = load_config()
    flask_app = create_app(cfg, start_jobs=False)
    flask_app.config["TESTING"] = True

    entered = threading.Event()
    release = threading.Event()
    orig_poll_device = poller_service.poll_and_persist_device

    def slow_poll_device(device, config):
        entered.set()
        assert release.wait(timeout=5)
        return orig_poll_device(device, config)

    monkeypatch.setattr(poller_service, "poll_and_persist_device", slow_poll_device)

    # 1. Start fleet poll in background and block it mid-flight
    fleet_responses = []

    def run_fleet():
        with flask_app.test_client() as c:
            fleet_responses.append(c.post("/api/poll"))

    t_fleet = threading.Thread(target=run_fleet)
    t_fleet.start()
    assert entered.wait(timeout=5)

    with flask_app.test_client() as client:
        assert client.get("/api/health").get_json()["is_polling"] is True

        # Manual poll of an existing device must not overlap -> 409 Conflict
        manual_conflict = client.post("/api/devices/Core-Router-01/poll")
        assert manual_conflict.status_code == 409
        assert manual_conflict.get_json()["status"] == "already_running"

        # Unknown device still returns 404 even while a poll is active
        unknown = client.post("/api/devices/Does-Not-Exist/poll")
        assert unknown.status_code == 404

        # Sync fleet poll also reports already_running
        sync_conflict = client.post("/api/poll")
        assert sync_conflict.status_code == 200
        assert sync_conflict.get_json()["status"] == "already_running"

    release.set()
    t_fleet.join(timeout=5)
    assert fleet_responses[0].status_code == 200
    assert fleet_responses[0].get_json()["status"] == "completed"
    assert not poller_service.is_polling_active()

    # 2. Now start manual single-device poll and block it mid-flight
    entered.clear()
    release.clear()
    manual_responses = []

    def run_manual():
        with flask_app.test_client() as c:
            manual_responses.append(c.post("/api/devices/Core-Router-01/poll"))

    t_manual = threading.Thread(target=run_manual)
    t_manual.start()
    assert entered.wait(timeout=5)

    with flask_app.test_client() as client:
        assert client.get("/api/health").get_json()["is_polling"] is True

        # Fleet poll (sync and async) and another manual poll must not overlap
        assert client.post("/api/poll").get_json()["status"] == "already_running"
        async_resp = client.post("/api/poll?async=true")
        assert async_resp.status_code == 202
        assert async_resp.get_json()["status"] == "already_running"

        other_manual = client.post("/api/devices/Branch-Router-02/poll")
        assert other_manual.status_code == 409
        assert other_manual.get_json()["status"] == "already_running"

    release.set()
    t_manual.join(timeout=5)
    assert manual_responses[0].status_code == 200
    assert manual_responses[0].get_json()["device_name"] == "Core-Router-01"
    assert not poller_service.is_polling_active()


def test_async_poll_race_condition_and_lock_recovery(tmp_path, monkeypatch):
    db_file = tmp_path / "test_async_race.db"
    devices_file = tmp_path / "devices.json"
    devices_file.write_text(
        json.dumps([{"name": "Core-Router-01", "ip": "10.10.1.1"}]),
        encoding="utf-8",
    )
    monkeypatch.setenv("NETPULSE_DB_PATH", str(db_file))
    monkeypatch.setenv("DEVICES_FILE", str(devices_file))
    monkeypatch.setenv("SIMULATE_POLLING", "true")
    monkeypatch.setenv("DEVICE_ALLOWED_CIDRS", "10.10.0.0/16,192.168.50.0/24")

    cfg = load_config()
    flask_app = create_app(cfg, start_jobs=False)
    flask_app.config["TESTING"] = True

    entered = threading.Event()
    release = threading.Event()
    orig_poll_device = poller_service.poll_and_persist_device
    call_count = 0
    count_lock = threading.Lock()

    def counted_slow_poll(device, config):
        nonlocal call_count
        with count_lock:
            call_count += 1
        entered.set()
        assert release.wait(timeout=5)
        return orig_poll_device(device, config)

    monkeypatch.setattr(poller_service, "poll_and_persist_device", counted_slow_poll)

    workers = 6
    barrier = threading.Barrier(workers)
    results = []
    results_lock = threading.Lock()

    def fire_async():
        with flask_app.test_client() as c:
            barrier.wait(timeout=5)
            resp = c.post("/api/poll?async=true")
            with results_lock:
                results.append((resp.status_code, resp.get_json()["status"]))

    threads = [threading.Thread(target=fire_async) for _ in range(workers)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=5)

    assert len(results) == workers
    assert all(code == 202 for code, _ in results)
    statuses = [st for _, st in results]
    assert statuses.count("started") == 1
    assert statuses.count("already_running") == workers - 1

    assert entered.wait(timeout=5)
    release.set()

    deadline = time.monotonic() + 5.0
    while poller_service.is_polling_active() and time.monotonic() < deadline:
        time.sleep(0.01)

    assert not poller_service.is_polling_active()
    assert call_count == 1

    # Verify lock is always released if an error occurs inside a manual poll
    def failing_poll(device, config):
        raise RuntimeError("simulated collector crash")

    monkeypatch.setattr(poller_service, "poll_and_persist_device", failing_poll)
    with flask_app.test_client() as client:
        with pytest.raises(RuntimeError):
            client.post("/api/devices/Core-Router-01/poll")
    assert not poller_service.is_polling_active()

    # Subsequent poll works cleanly after failure
    monkeypatch.setattr(poller_service, "poll_and_persist_device", orig_poll_device)
    with flask_app.test_client() as client:
        ok = client.post("/api/devices/Core-Router-01/poll")
        assert ok.status_code == 200
        assert ok.get_json()["device_name"] == "Core-Router-01"


def test_device_diagnostics_reports_multilayer_results_and_event(tmp_path, monkeypatch):
    client = _make_test_client(tmp_path, monkeypatch, simulate=False)
    monkeypatch.setattr(
        poller_service,
        "probe_icmp",
        lambda *args, **kwargs: IcmpResult(
            reachable=True,
            latency_ms=4.2,
            latency_min_ms=3.1,
            latency_max_ms=5.0,
            jitter_ms=0.4,
            packet_loss_pct=0.0,
        ),
    )
    monkeypatch.setattr(
        poller_service,
        "_check_tcp_port",
        lambda *args, **kwargs: (True, 1.5, None),
    )

    response = client.post("/api/devices/Core-Router-01/diagnostics")
    assert response.status_code == 200
    body = response.get_json()
    assert body["device_name"] == "Core-Router-01"
    assert body["device_ip"] == "10.10.1.1"
    assert body["overall"] == "healthy"
    checks = {check["layer"]: check for check in body["checks"]}
    assert checks["L3 ICMP Echo"]["status"] == "pass"
    assert checks["L4 TCP/22 (SSH)"]["status"] == "pass"
    assert checks["L4 TCP/22 (SSH)"]["latency_ms"] == 1.5
    assert checks["L7 Netmiko SSH"]["status"] == "warn"
    assert checks["L7 SNMP/161"]["status"] == "warn"

    events = client.get("/api/events?device_name=Core-Router-01").get_json()
    assert events[0]["event_type"] == "diagnostics_run"
    assert events[0]["data_source"] == "live"
    assert "healthy" in events[0]["message"]


def test_device_diagnostics_reports_unreachable_when_probes_fail(tmp_path, monkeypatch):
    client = _make_test_client(tmp_path, monkeypatch, simulate=False)
    monkeypatch.setattr(
        poller_service,
        "probe_icmp",
        lambda *args, **kwargs: IcmpResult(
            reachable=False, packet_loss_pct=100.0, error="ICMP unreachable"
        ),
    )
    monkeypatch.setattr(
        poller_service,
        "_check_tcp_port",
        lambda *args, **kwargs: (False, 2500.0, "timed out"),
    )

    response = client.post("/api/devices/Core-Router-01/diagnostics")
    assert response.status_code == 200
    body = response.get_json()
    assert body["overall"] == "unreachable"
    statuses = {check["layer"]: check["status"] for check in body["checks"]}
    assert statuses["L3 ICMP Echo"] == "fail"
    assert statuses["L4 TCP/22 (SSH)"] == "fail"


def test_device_diagnostics_unknown_device_returns_404(tmp_path, monkeypatch):
    client = _make_test_client(tmp_path, monkeypatch, simulate=True)

    response = client.post("/api/devices/Does-Not-Exist/diagnostics")
    assert response.status_code == 404
    assert "error" in response.get_json()
    assert client.get("/api/events").get_json() == []


def test_create_and_delete_manual_topology_link_logs_events(tmp_path, monkeypatch):
    client = _make_test_client(tmp_path, monkeypatch, simulate=True)

    created = client.post(
        "/api/topology/links",
        json={
            "source_device": "Core-Router-01",
            "source_interface": "Gi0/2",
            "target_device": "Branch-Router-02",
            "target_interface": "Gi0/1",
        },
    )
    assert created.status_code == 201
    link = created.get_json()
    assert link["id"] >= 1
    assert link["source_device"] == "Core-Router-01"
    assert link["source_interface"] == "Gi0/2"
    assert link["target_device"] == "Branch-Router-02"
    assert link["target_interface"] == "Gi0/1"
    assert link["protocol"] == "manual"
    assert link["status"] == "up"
    assert link["data_source"] == "system"

    topo = client.get("/api/topology").get_json()
    listed = next(item for item in topo["links"] if item["id"] == link["id"])
    assert listed["protocol"] == "manual"
    assert listed["freshness_status"] == "manual"

    events = client.get("/api/events?limit=10").get_json()
    created_event = next(item for item in events if item["event_type"] == "topology_link_created")
    assert created_event["device_name"] == "Core-Router-01"
    assert created_event["data_source"] == "system"
    assert created_event["details"]["link_id"] == link["id"]

    deleted = client.delete(f"/api/topology/links/{link['id']}")
    assert deleted.status_code == 200
    assert deleted.get_json() == {"status": "deleted", "link_id": link["id"]}

    remaining = client.get("/api/topology").get_json()["links"]
    assert all(item["id"] != link["id"] for item in remaining)

    events = client.get("/api/events?limit=10").get_json()
    deleted_event = next(item for item in events if item["event_type"] == "topology_link_deleted")
    assert deleted_event["device_name"] == "Core-Router-01"
    assert deleted_event["data_source"] == "system"
    assert deleted_event["details"]["link_id"] == link["id"]
    assert deleted_event["details"]["protocol"] == "manual"

    missing = client.delete(f"/api/topology/links/{link['id']}")
    assert missing.status_code == 404
    assert "error" in missing.get_json()


def test_create_manual_topology_link_upserts_existing_endpoints(tmp_path, monkeypatch):
    client = _make_test_client(tmp_path, monkeypatch, simulate=True)
    payload = {
        "source_device": "Core-Router-01",
        "source_interface": "Gi0/2",
        "target_device": "Branch-Router-02",
        "target_interface": "Gi0/1",
        "target_ip": "192.168.50.2",
        "status": "up",
    }
    first = client.post("/api/topology/links", json=payload).get_json()
    assert first["target_ip"] == "192.168.50.2"

    # Re-posting the same endpoints updates status on the existing manual row.
    updated = client.post("/api/topology/links", json={**payload, "status": "down"})
    assert updated.status_code == 201
    second = updated.get_json()
    assert second["id"] == first["id"]
    assert second["status"] == "down"
    assert second["target_ip"] == "192.168.50.2"

    topo = client.get("/api/topology").get_json()
    assert [link["id"] for link in topo["links"] if link["protocol"] == "manual"] == [first["id"]]


@pytest.mark.parametrize(
    "payload",
    [
        ["not", "an", "object"],
        {},
        {
            "source_device": "Core-Router-01",
            "source_interface": "Gi0/2",
            "target_device": "Branch-Router-02",
        },
        {
            "source_device": "Core-Router-01",
            "source_interface": "   ",
            "target_device": "Branch-Router-02",
            "target_interface": "Gi0/1",
        },
        {
            "source_device": "Core-Router-01",
            "source_interface": "Gi0/2",
            "target_device": 123,
            "target_interface": "Gi0/1",
        },
        {
            "source_device": "Core-Router-01",
            "source_interface": "Gi0/2",
            "target_device": "Branch-Router-02",
            "target_interface": "Gi0/1",
            "target_ip": "10.10.1.1; rm -rf",
        },
        {
            "source_device": "Core-Router-01",
            "source_interface": "Gi0/2",
            "target_device": "Branch-Router-02",
            "target_interface": "Gi0/1",
            "status": "bogus",
        },
    ],
)
def test_create_manual_topology_link_rejects_bad_input(tmp_path, monkeypatch, payload):
    client = _make_test_client(tmp_path, monkeypatch, simulate=True)

    response = client.post("/api/topology/links", json=payload)
    assert response.status_code == 400
    assert "error" in response.get_json()
    assert client.get("/api/topology").get_json()["links"] == []
    assert client.get("/api/events").get_json() == []


def test_delete_unknown_topology_link_returns_404(tmp_path, monkeypatch):
    client = _make_test_client(tmp_path, monkeypatch, simulate=True)

    response = client.delete("/api/topology/links/9999")
    assert response.status_code == 404
    assert "error" in response.get_json()
    assert client.get("/api/events").get_json() == []
