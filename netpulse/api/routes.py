"""
Unified Flask REST API Blueprint for NetPulse Monitor.

Preserves v1 legacy endpoints (`/api/devices/latest`, `/api/history/<device>`,
`/api/poll`) while exposing enterprise NOC endpoints for inventory CRUD,
interface analytics, CDP/LLDP topology, alerts, events, and fleet health.
"""

import sqlite3
import logging
import re
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from flask import Blueprint, jsonify, request

from netpulse.collectors.base import resolve_allowed_addresses, validate_target_host
from netpulse.config import AppConfig
from netpulse.db.repositories import (
    acknowledge_alert,
    create_device,
    create_manual_topology_link,
    delete_topology_link,
    get_alerts,
    get_device,
    get_device_history,
    get_device_interfaces,
    get_events,
    get_fleet_history,
    get_interface_history,
    get_topology_links,
    list_devices,
    record_event,
    resolve_alert,
    set_device_archived,
    update_device,
)
from netpulse.services.poller_service import (
    compute_fleet_overview,
    get_fleet_latest,
    is_polling_active,
    poll_all_devices,
    poll_single_device_by_name,
    run_device_diagnostics,
    start_fleet_poll_async,
)

VALID_ROLES = {"router", "switch", "firewall", "server", "gateway"}
VALID_POLL_MODES = {"auto", "live", "simulated"}
VALID_DEVICE_TYPES = {"cisco_ios", "linux"}
VALID_SNMP_VERSIONS = {"2c"}
VALID_LINK_STATUSES = {"up", "down"}
logger = logging.getLogger(__name__)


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

    for field in ("snmp_enabled", "ssh_enabled", "enabled"):
        if field in body and not isinstance(body[field], bool):
            return {"error": f"'{field}' must be true or false."}

    string_limits = {
        "hostname": 253,
        "vendor": 80,
        "model": 120,
        "os_version": 120,
        "location": 160,
        "description": 500,
        "ssh_username": 128,
        "ssh_password_env": 128,
        "snmp_community_env": 128,
    }
    for field, maximum in string_limits.items():
        if field not in body or body[field] is None:
            continue
        value = body[field]
        if not isinstance(value, str) or len(value.strip()) > maximum:
            return {"error": f"'{field}' must be text no longer than {maximum} characters."}
        body[field] = value.strip() or None
    for field in ("ssh_password_env", "snmp_community_env"):
        value = body.get(field)
        if value and not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", value):
            return {"error": f"'{field}' must be a valid environment variable name."}
    return None


def _validated_target_addresses(config: AppConfig, host: str, exclude_name: Optional[str] = None) -> List[str]:
    addresses = set(resolve_allowed_addresses(host, list(config.device_allowed_cidrs)))
    for device in get_all_inventory_devices(config):
        if exclude_name and device["name"].casefold() == exclude_name.casefold():
            continue
        try:
            existing = set(resolve_allowed_addresses(device["ip"], list(config.device_allowed_cidrs)))
        except ValueError:
            continue
        if addresses & existing:
            raise ValueError(f"A device with target '{host}' already exists.")
    return sorted(addresses)


def get_all_inventory_devices(config: AppConfig) -> List[Dict[str, Any]]:
    """Read active inventory for duplicate target checks."""
    return list_devices(config.db_path, include_archived=False)


def create_api_blueprint(config: AppConfig) -> Blueprint:
    api = Blueprint("netpulse_api", __name__, url_prefix="/api")

    @api.errorhandler(sqlite3.Error)
    def database_error(exc: sqlite3.Error):
        logger.exception("Device management database operation failed", exc_info=exc)
        return jsonify({"error": "Database operation failed. Please retry."}), 500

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
        include_archived = request.args.get("include_archived", "false").lower() == "true"
        return jsonify(
            get_fleet_latest(
                config.db_path,
                config.poll_interval_seconds,
                include_archived=include_archived,
            )
        )

    @api.route("/devices", methods=["POST"])
    def api_create_device():
        body = request.get_json(silent=True) or {}
        if not isinstance(body, dict):
            return jsonify({"error": "Request body must be a JSON object."}), 400
        validation_error = _validate_device_fields(body, creating=True)
        if validation_error:
            return jsonify(validation_error), 400
        if not isinstance(body.get("name"), str) or not isinstance(body.get("ip"), str):
            return jsonify({"error": "Device name and IP address are required text fields."}), 400
        name = body["name"].strip()
        ip = body["ip"].strip()

        if not name or len(name) > 64:
            return jsonify({"error": "Device 'name' is required (1-64 chars)."}), 400
        try:
            validate_target_host(ip)
            _validated_target_addresses(config, ip, exclude_name=name)
        except ValueError as exc:
            status = 409 if "already exists" in str(exc).lower() else 400
            return jsonify({"error": str(exc)}), status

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
                    "ssh_enabled": body.get("ssh_enabled", True),
                    "snmp_enabled": bool(body.get("snmp_enabled", False)),
                    "snmp_version": body["snmp_version"],
                    "snmp_port": body["snmp_port"],
                    "snmp_community_env": body.get("snmp_community_env"),
                    "enabled": bool(body.get("enabled", True)),
                    "description": body.get("description"),
                },
            )
        except sqlite3.IntegrityError as exc:
            return jsonify({"error": str(exc) or f"Device '{name}' already exists."}), 409

        return jsonify(created), 201

    @api.route("/devices/<device_name>", methods=["GET"])
    def api_get_device_detail(device_name: str):
        device = get_device(config.db_path, device_name)
        if device is None:
            return jsonify({"error": f"Unknown device: {device_name}"}), 404

        fleet_device = next((
            d for d in get_fleet_latest(
                config.db_path, config.poll_interval_seconds, include_archived=True
            ) if d["device_name"] == device_name
        ), None)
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
        if not isinstance(body, dict):
            return jsonify({"error": "Request body must be a JSON object."}), 400
        if "archived" in body:
            if set(body) != {"archived"} or not isinstance(body["archived"], bool):
                return jsonify({"error": "Archive state must be updated on its own and be true or false."}), 400
            try:
                if body["archived"] is False:
                    current = get_device(config.db_path, device_name)
                    if current is None:
                        return jsonify({"error": f"Unknown device: {device_name}"}), 404
                    _validated_target_addresses(config, current["ip"], exclude_name=device_name)
                updated = set_device_archived(config.db_path, device_name, body["archived"])
            except sqlite3.IntegrityError as exc:
                return jsonify({"error": str(exc)}), 409
            except ValueError as exc:
                status = 409 if "already exists" in str(exc).lower() else 400
                return jsonify({"error": str(exc)}), status
            if updated is None:
                return jsonify({"error": f"Unknown device: {device_name}"}), 404
            return jsonify(updated)
        validation_error = _validate_device_fields(body)
        if validation_error:
            return jsonify(validation_error), 400
        if "ip" in body:
            if not isinstance(body["ip"], str):
                return jsonify({"error": "'ip' must be an IP address or hostname."}), 400
            try:
                body["ip"] = validate_target_host(body["ip"])
                _validated_target_addresses(config, body["ip"], exclude_name=device_name)
            except ValueError as exc:
                status = 409 if "already exists" in str(exc).lower() else 400
                return jsonify({"error": str(exc)}), status
        if "role" in body:
            if not isinstance(body["role"], str) or body["role"].strip().lower() not in VALID_ROLES:
                return jsonify({"error": f"Invalid role. Must be one of {sorted(VALID_ROLES)}"}), 400
            body["role"] = body["role"].strip().lower()
        if "poll_mode" in body:
            if not isinstance(body["poll_mode"], str) or body["poll_mode"].strip().lower() not in VALID_POLL_MODES:
                return jsonify({"error": f"Invalid poll_mode. Must be one of {sorted(VALID_POLL_MODES)}"}), 400
            body["poll_mode"] = body["poll_mode"].strip().lower()

        try:
            updated = update_device(config.db_path, device_name, body)
        except sqlite3.IntegrityError as exc:
            return jsonify({"error": str(exc)}), 409
        if updated is None:
            return jsonify({"error": f"Unknown device: {device_name}"}), 404
        return jsonify(updated)

    @api.route("/devices/<device_name>", methods=["DELETE"])
    def api_delete_device(device_name: str):
        archived = set_device_archived(config.db_path, device_name, True)
        if archived is None:
            return jsonify({"error": f"Unknown device: {device_name}"}), 404
        return jsonify({"status": "deleted", "device_name": device_name, "archived": True})

    @api.route("/devices/<device_name>/poll", methods=["POST"])
    def api_poll_single_device(device_name: str):
        result = poll_single_device_by_name(device_name, config)
        if result is None:
            return jsonify({"error": f"Unknown device: {device_name}"}), 404
        if result.get("status") == "already_running":
            return jsonify(result), 409
        return jsonify(result)

    @api.route("/devices/<device_name>/diagnostics", methods=["POST"])
    def api_device_diagnostics(device_name: str):
        """Run live multi-layer connectivity diagnostics (ICMP, TCP, SSH, SNMP)."""
        try:
            result = run_device_diagnostics(device_name, config)
        except ValueError as exc:
            return jsonify({"error": str(exc)}), 400
        if result is None:
            return jsonify({"error": f"Unknown device: {device_name}"}), 404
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

    @api.route("/topology/links", methods=["POST"])
    def api_create_topology_link():
        """Create or update an operator-defined manual topology link."""
        body = request.get_json(silent=True)
        if not isinstance(body, dict):
            return jsonify({"error": "Request body must be a JSON object."}), 400

        payload: Dict[str, Any] = {}
        for field in ("source_device", "source_interface", "target_device", "target_interface"):
            value = body.get(field)
            if not isinstance(value, str) or not value.strip():
                return jsonify({"error": f"'{field}' is required and must be a non-empty string."}), 400
            payload[field] = value.strip()

        if body.get("target_ip") not in (None, ""):
            if not isinstance(body["target_ip"], str):
                return jsonify({"error": "'target_ip' must be a valid IP address or hostname."}), 400
            try:
                payload["target_ip"] = validate_target_host(body["target_ip"])
            except ValueError as exc:
                return jsonify({"error": str(exc)}), 400

        if body.get("target_platform") not in (None, ""):
            if not isinstance(body["target_platform"], str):
                return jsonify({"error": "'target_platform' must be a string."}), 400
            payload["target_platform"] = body["target_platform"].strip()

        status = str(body.get("status", "up")).strip().lower()
        if status not in VALID_LINK_STATUSES:
            return jsonify({"error": f"Invalid status. Must be one of {sorted(VALID_LINK_STATUSES)}."}), 400
        payload["status"] = status

        link = create_manual_topology_link(config.db_path, payload)
        record_event(
            config.db_path,
            device_name=link["source_device"],
            severity="info",
            event_type="topology_link_created",
            message=(
                f"Manual link {link['source_device']} {link['source_interface']} -> "
                f"{link['target_device']} {link['target_interface']} created"
            ),
            details={
                "link_id": link["id"],
                "source_device": link["source_device"],
                "source_interface": link["source_interface"],
                "target_device": link["target_device"],
                "target_interface": link["target_interface"],
            },
            data_source="system",
        )
        return jsonify(link), 201

    @api.route("/topology/links/<int:link_id>", methods=["DELETE"])
    def api_delete_topology_link(link_id: int):
        """Remove a topology link by ID and record the change in the audit log."""
        deleted = delete_topology_link(config.db_path, link_id)
        if deleted is None:
            return jsonify({"error": f"Unknown topology link: {link_id}"}), 404
        record_event(
            config.db_path,
            device_name=deleted["source_device"],
            severity="info",
            event_type="topology_link_deleted",
            message=(
                f"Topology link {deleted['source_device']} {deleted['source_interface']} -> "
                f"{deleted['target_device']} {deleted['target_interface']} ({deleted['protocol']}) deleted"
            ),
            details={
                "link_id": link_id,
                "protocol": deleted["protocol"],
                "source_device": deleted["source_device"],
                "target_device": deleted["target_device"],
            },
            data_source="system",
        )
        return jsonify({"status": "deleted", "link_id": link_id})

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
