"""
Unified Flask REST API Blueprint for NetPulse Monitor.

Preserves v1 legacy endpoints (`/api/devices/latest`, `/api/history/<device>`,
`/api/poll`) while exposing enterprise NOC endpoints for inventory CRUD,
interface analytics, CDP/LLDP topology, alerts, events, and fleet health.
"""

import sqlite3
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from flask import Blueprint, jsonify, request

from netpulse.collectors.base import validate_target_host
from netpulse.config import AppConfig
from netpulse.db.repositories import (
    acknowledge_alert,
    create_device,
    delete_device,
    get_alerts,
    get_device,
    get_device_history,
    get_device_interfaces,
    get_events,
    get_fleet_history,
    get_interface_history,
    get_topology_links,
    record_event,
    resolve_alert,
    update_device,
)
from netpulse.services.poller_service import (
    compute_fleet_overview,
    get_fleet_latest,
    is_polling_active,
    poll_all_devices,
    poll_single_device_by_name,
    start_fleet_poll_async,
)

VALID_ROLES = {"router", "switch", "firewall", "server", "gateway"}
VALID_POLL_MODES = {"auto", "live", "simulated"}
VALID_DEVICE_TYPES = {"cisco_ios", "linux"}
VALID_SNMP_VERSIONS = {"2c"}


def _validate_device_fields(body: Dict[str, Any], *, creating: bool = False) -> Optional[Dict[str, Any]]:
    """Validate collector-related device fields and return a JSON error if invalid."""
    for field, default in (("ssh_port", 22), ("snmp_port", 161)):
        if field not in body:
            if creating:
                body[field] = default
            continue
        value = body[field]
        if isinstance(value, bool) or not isinstance(value, (int, str)):
            return {"error": f"'{field}' must be an integer between 1 and 65535."}
        if isinstance(value, str) and not value.strip().isdigit():
            return {"error": f"'{field}' must be an integer between 1 and 65535."}
        try:
            value = int(value)
        except (TypeError, ValueError):
            return {"error": f"'{field}' must be an integer between 1 and 65535."}
        if not 1 <= value <= 65535:
            return {"error": f"'{field}' must be an integer between 1 and 65535."}
        body[field] = value

    for field, allowed, default in (
        ("device_type", VALID_DEVICE_TYPES, "cisco_ios"),
        ("snmp_version", VALID_SNMP_VERSIONS, "2c"),
    ):
        if field not in body:
            if creating:
                body[field] = default
            continue
        value = body[field]
        if not isinstance(value, str) or value.strip().lower() not in allowed:
            return {"error": f"Invalid {field}. Must be one of {sorted(allowed)}."}
        body[field] = value.strip().lower()
    return None


def create_api_blueprint(config: AppConfig) -> Blueprint:
    api = Blueprint("netpulse_api", __name__, url_prefix="/api")

    def freshness(items: List[Dict[str, Any]], timestamp_key: str, interval: Optional[int] = None) -> List[Dict[str, Any]]:
        now = datetime.now(timezone.utc)
        for item in items:
            if item.get("protocol") == "manual":
                item["freshness_status"] = "manual"
                continue
            try:
                observed = datetime.fromisoformat(str(item[timestamp_key]).replace("Z", "+00:00"))
                if observed.tzinfo is None:
                    observed = observed.replace(tzinfo=timezone.utc)
                age = max(0.0, (now - observed).total_seconds())
                item["freshness_status"] = "fresh" if age <= max(10, interval or config.poll_interval_seconds) * 2 + 30 else "stale"
                item["observation_age_seconds"] = age
                if item["freshness_status"] == "stale":
                    if "oper_status" in item:
                        item["oper_status"] = "unknown"
                    if "status" in item:
                        item["status"] = "unknown"
            except (ValueError, TypeError, KeyError):
                item["freshness_status"] = "unknown"
        return items

    @api.route("/health", methods=["GET"])
    def api_health():
        """Container/orchestrator healthcheck verifying SQLite connectivity."""
        try:
            overview = compute_fleet_overview(config.db_path, config)
            return jsonify(
                {
                    "status": "ok",
                    "database": "connected",
                    "is_polling": is_polling_active(),
                    "total_devices": overview["total_devices"],
                    "simulate_polling": config.simulate_polling,
                }
            )
        except Exception as exc:
            return jsonify({"status": "error", "detail": str(exc)}), 500

    @api.route("/overview", methods=["GET"])
    def api_overview():
        """High-level NOC dashboard KPIs and telemetry source breakdown."""
        return jsonify(compute_fleet_overview(config.db_path, config))

    # ------------------------------------------------------------------
    # Legacy Compatible Endpoints + Device Inventory CRUD
    # ------------------------------------------------------------------

    @api.route("/devices/latest", methods=["GET"])
    def api_devices_latest():
        """Return latest poll telemetry merged with inventory metadata."""
        return jsonify(get_fleet_latest(config.db_path, config.poll_interval_seconds))

    @api.route("/devices", methods=["GET"])
    def api_list_devices():
        """List all configured devices along with latest telemetry snapshot."""
        return jsonify(get_fleet_latest(config.db_path, config.poll_interval_seconds))

    @api.route("/devices", methods=["POST"])
    def api_create_device():
        body = request.get_json(silent=True) or {}
        validation_error = _validate_device_fields(body, creating=True)
        if validation_error:
            return jsonify(validation_error), 400
        name = str(body.get("name", "")).strip()
        ip = str(body.get("ip", "")).strip()

        if not name or len(name) > 64:
            return jsonify({"error": "Device 'name' is required (1-64 chars)."}), 400
        try:
            ip = validate_target_host(ip)
        except ValueError as exc:
            return jsonify({"error": str(exc)}), 400

        role = str(body.get("role", "router")).lower()
        if role not in VALID_ROLES:
            return jsonify({"error": f"Invalid role. Must be one of {sorted(VALID_ROLES)}"}), 400

        poll_mode = str(body.get("poll_mode", "auto")).lower()
        if poll_mode not in VALID_POLL_MODES:
            return jsonify({"error": f"Invalid poll_mode. Must be one of {sorted(VALID_POLL_MODES)}"}), 400

        try:
            created = create_device(
                config.db_path,
                {
                    "name": name,
                    "ip": ip,
                    "hostname": body.get("hostname") or name,
                    "device_type": body["device_type"],
                    "role": role,
                    "vendor": body.get("vendor", "Cisco"),
                    "model": body.get("model"),
                    "location": body.get("location"),
                    "poll_mode": poll_mode,
                    "ssh_port": body["ssh_port"],
                    "ssh_username": body.get("ssh_username"),
                    "ssh_password_env": body.get("ssh_password_env"),
                    "snmp_enabled": bool(body.get("snmp_enabled", False)),
                    "snmp_version": body["snmp_version"],
                    "snmp_port": body["snmp_port"],
                    "snmp_community_env": body.get("snmp_community_env"),
                    "enabled": bool(body.get("enabled", True)),
                },
            )
        except sqlite3.IntegrityError:
            return jsonify({"error": f"Device '{name}' already exists."}), 409

        record_event(
            config.db_path,
            device_name=name,
            severity="info",
            event_type="device_added",
            message=f"Added device {name} ({ip}) [role={role}, mode={poll_mode}]",
            data_source="system",
        )
        return jsonify(created), 201

    @api.route("/devices/<device_name>", methods=["GET"])
    def api_get_device_detail(device_name: str):
        device = get_device(config.db_path, device_name)
        if device is None:
            return jsonify({"error": f"Unknown device: {device_name}"}), 404

        fleet_device = next((d for d in get_fleet_latest(config.db_path, config.poll_interval_seconds) if d["device_name"] == device_name), None)
        latest = fleet_device
        interfaces = freshness(get_device_interfaces(config.db_path, device_name), "updated_at")
        alerts = get_alerts(config.db_path, status="all", device_name=device_name, limit=25)
        links = [
            lnk
            for lnk in freshness(get_topology_links(config.db_path), "last_seen")
            if lnk["source_device"] == device_name or lnk["target_device"] == device_name
        ]
        return jsonify(
            {
                "device": device,
                "latest_poll": latest,
                "interfaces": interfaces,
                "alerts": alerts,
                "neighbors": links,
            }
        )

    @api.route("/devices/<device_name>", methods=["PATCH"])
    def api_update_device(device_name: str):
        body = request.get_json(silent=True) or {}
        validation_error = _validate_device_fields(body)
        if validation_error:
            return jsonify(validation_error), 400
        if "ip" in body:
            try:
                body["ip"] = validate_target_host(str(body["ip"]))
            except ValueError as exc:
                return jsonify({"error": str(exc)}), 400
        if "role" in body and str(body["role"]).lower() not in VALID_ROLES:
            return jsonify({"error": f"Invalid role. Must be one of {sorted(VALID_ROLES)}"}), 400
        if "poll_mode" in body and str(body["poll_mode"]).lower() not in VALID_POLL_MODES:
            return jsonify({"error": f"Invalid poll_mode. Must be one of {sorted(VALID_POLL_MODES)}"}), 400

        updated = update_device(config.db_path, device_name, body)
        if updated is None:
            return jsonify({"error": f"Unknown device: {device_name}"}), 404
        return jsonify(updated)

    @api.route("/devices/<device_name>", methods=["DELETE"])
    def api_delete_device(device_name: str):
        deleted = delete_device(config.db_path, device_name)
        if not deleted:
            return jsonify({"error": f"Unknown device: {device_name}"}), 404
        record_event(
            config.db_path,
            device_name=device_name,
            severity="info",
            event_type="device_removed",
            message=f"Removed device {device_name} from inventory",
            data_source="system",
        )
        return jsonify({"status": "deleted", "device_name": device_name})

    @api.route("/devices/<device_name>/poll", methods=["POST"])
    def api_poll_single_device(device_name: str):
        result = poll_single_device_by_name(device_name, config)
        if result is None:
            return jsonify({"error": f"Unknown device: {device_name}"}), 404
        if result.get("status") == "already_running":
            return jsonify(result), 409
        return jsonify(result)

    @api.route("/devices/<device_name>/interfaces", methods=["GET"])
    def api_device_interfaces(device_name: str):
        if get_device(config.db_path, device_name) is None:
            return jsonify({"error": f"Unknown device: {device_name}"}), 404
        return jsonify(freshness(get_device_interfaces(config.db_path, device_name), "updated_at"))

    @api.route("/devices/<device_name>/interfaces/<path:interface_name>/history", methods=["GET"])
    def api_interface_history(device_name: str, interface_name: str):
        if get_device(config.db_path, device_name) is None:
            return jsonify({"error": f"Unknown device: {device_name}"}), 404
        limit = min(500, max(1, request.args.get("limit", default=60, type=int)))
        return jsonify(get_interface_history(config.db_path, device_name, interface_name, limit=limit))

    @api.route("/history/fleet", methods=["GET"])
    def api_fleet_history():
        """Return bucketed fleet-wide historical telemetry for overview charts."""
        minutes = min(10080, max(5, request.args.get("minutes", default=60, type=int)))
        limit = min(500, max(10, request.args.get("limit", default=120, type=int)))
        return jsonify(get_fleet_history(config.db_path, since_minutes=minutes, limit=limit))

    @api.route("/history/<device_name>", methods=["GET"])
    def api_device_history(device_name: str):
        """Return historical poll telemetry for one device, supporting ?limit= and ?minutes=."""
        if get_device(config.db_path, device_name) is None:
            return jsonify({"error": f"Unknown device: {device_name}"}), 404
        limit = min(1000, max(1, request.args.get("limit", default=60, type=int)))
        minutes = request.args.get("minutes", default=None, type=int)
        return jsonify(
            get_device_history(config.db_path, device_name, limit=limit, since_minutes=minutes)
        )

    @api.route("/poll", methods=["POST"])
    def api_trigger_poll():
        """Trigger an immediate fleet poll cycle (async=true supported)."""
        async_mode = request.args.get("async", "false").lower() == "true"
        if async_mode:
            return jsonify(start_fleet_poll_async(config)), 202

        summary = poll_all_devices(config)
        return jsonify(summary)

    # ------------------------------------------------------------------
    # Topology, Alerts, and Events
    # ------------------------------------------------------------------

    @api.route("/topology", methods=["GET"])
    def api_topology():
        """Return device nodes and discovered CDP/LLDP/simulated links."""
        fleet = get_fleet_latest(config.db_path, config.poll_interval_seconds)
        links = freshness(get_topology_links(config.db_path), "last_seen")

        nodes_by_id: Dict[str, Dict[str, Any]] = {}
        for dev in fleet:
            nodes_by_id[dev["device_name"]] = {
                "id": dev["device_name"],
                "ip": dev["device_ip"],
                "role": dev.get("role", "router"),
                "vendor": dev.get("vendor"),
                "model": dev.get("model"),
                "reachable": dev["reachable"],
                "freshness_status": dev.get("freshness_status", "unknown"),
                "cpu_5s": dev.get("cpu_5s"),
                "latency_ms": dev.get("latency_ms"),
                "interfaces_up": dev.get("interfaces_up", 0),
                "interfaces_down": dev.get("interfaces_down", 0),
                "data_source": dev.get("data_source", "live"),
                "managed": True,
            }

        for lnk in links:
            target = lnk["target_device"]
            if target not in nodes_by_id:
                nodes_by_id[target] = {
                    "id": target,
                    "ip": lnk.get("target_ip"),
                    "role": "switch" if "switch" in target.lower() else "router",
                    "vendor": "Cisco" if "cisco" in (lnk.get("target_platform") or "").lower() else None,
                    "model": lnk.get("target_platform"),
                    "reachable": None,
                    "freshness_status": lnk.get("freshness_status", "unknown"),
                    "data_source": lnk.get("data_source", "live"),
                    "managed": False,
                }

        live_links = sum(1 for lnk in links if lnk.get("data_source") == "live")
        sim_links = sum(1 for lnk in links if lnk.get("data_source") == "simulated")

        return jsonify(
            {
                "nodes": list(nodes_by_id.values()),
                "links": links,
                "summary": {
                    "node_count": len(nodes_by_id),
                    "link_count": len(links),
                    "live_links": live_links,
                    "simulated_links": sim_links,
                },
            }
        )

    @api.route("/alerts", methods=["GET"])
    def api_list_alerts():
        status = request.args.get("status", "all")
        severity = request.args.get("severity", "all")
        device_name = request.args.get("device_name")
        limit = min(500, max(1, request.args.get("limit", default=100, type=int)))
        return jsonify(
            get_alerts(
                config.db_path,
                status=status,
                severity=severity,
                device_name=device_name,
                limit=limit,
            )
        )

    @api.route("/alerts/<int:alert_id>/acknowledge", methods=["POST"])
    def api_acknowledge_alert(alert_id: int):
        body = request.get_json(silent=True) or {}
        actor = str(body.get("actor", "noc-operator")).strip() or "noc-operator"
        alert = acknowledge_alert(config.db_path, alert_id, actor=actor)
        if alert is None:
            return jsonify({"error": f"Alert {alert_id} not found"}), 404
        return jsonify(alert)

    @api.route("/alerts/<int:alert_id>/resolve", methods=["POST"])
    def api_resolve_alert(alert_id: int):
        body = request.get_json(silent=True) or {}
        actor = str(body.get("actor", "noc-operator")).strip() or "noc-operator"
        alert = resolve_alert(config.db_path, alert_id, actor=actor)
        if alert is None:
            return jsonify({"error": f"Alert {alert_id} not found"}), 404
        return jsonify(alert)

    @api.route("/events", methods=["GET"])
    def api_list_events():
        limit = min(500, max(1, request.args.get("limit", default=50, type=int)))
        device_name = request.args.get("device_name")
        severity = request.args.get("severity", "all")
        return jsonify(
            get_events(config.db_path, limit=limit, device_name=device_name, severity=severity)
        )

    return api
