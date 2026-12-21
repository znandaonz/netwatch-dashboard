"""
Concurrent Polling Orchestrator & Fleet Health Aggregator.

Coordinates ICMP, SSH (Netmiko), SNMP, and clearly labeled Simulated collectors
across all enabled devices using a bounded ThreadPoolExecutor and mutex lock so
periodic scheduler runs and manual "Poll Now" triggers never overlap.
"""

from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
import logging
import os
import socket
import threading
import time
from typing import Any, Dict, List, Optional, Tuple

from netpulse.collectors.base import IcmpResult, TelemetryResult, resolve_allowed_target
from netpulse.collectors.cisco_ssh import collect_cisco_ssh
from netpulse.collectors.icmp import probe_icmp
from netpulse.collectors.linux_ssh import collect_linux_ssh
from netpulse.collectors.simulator import simulate_device_telemetry
from netpulse.collectors.snmp import collect_snmp
from netpulse.config import AppConfig
from netpulse.db.repositories import (
    get_alerts,
    get_device,
    get_latest_poll_for_device,
    get_latest_successful_poll_for_device,
    list_devices,
    record_event,
    save_poll,
    update_device_discovered_metadata,
    upsert_device_interfaces,
    upsert_topology_links,
)
from netpulse.services.alert_engine import evaluate_alerts

logger = logging.getLogger(__name__)

_POLL_LOCK = threading.Lock()
_IS_POLLING = False


def is_polling_active() -> bool:
    """Return True if a fleet or manual device poll cycle is currently in progress."""
    return _IS_POLLING or _POLL_LOCK.locked()


def _resolve_ssh_credentials(device: Dict[str, Any], config: AppConfig) -> Tuple[str, str, str]:
    username = device.get("ssh_username") or config.cisco_ssh_username
    pw_env = device.get("ssh_password_env")
    password = os.environ.get(pw_env, "") if pw_env else config.cisco_ssh_password
    secret = config.cisco_enable_secret
    return username, password, secret


def _resolve_snmp_community(device: Dict[str, Any], config: AppConfig) -> str:
    comm_env = device.get("snmp_community_env")
    if comm_env:
        return os.environ.get(comm_env, "")
    return config.snmp_default_community


def _failure_category(error: Optional[str] = None, exc: Optional[BaseException] = None) -> str:
    """Map collector failures to stable, non-sensitive API categories."""
    text = f"{error or ''} {exc or ''}".lower()
    if isinstance(exc, TimeoutError) or "timeout" in text or "timed out" in text:
        return "timeout"
    if "authentication" in text or "auth failed" in text or "permission denied" in text:
        return "authentication"
    if "refused" in text or "unreachable" in text or "network is down" in text:
        return "connection"
    return "collector_error" if error else "collector_exception"


def collect_live_device_telemetry(device: Dict[str, Any], config: AppConfig) -> TelemetryResult:
    """
    Collect real telemetry for one device:
      1. ICMP echo probe (latency, jitter, packet loss)
      2. SNMPv2c walk (if snmp_enabled and community configured)
      3. Netmiko SSH (Cisco IOS or Linux, if SSH credentials configured)
    """
    started = time.perf_counter()
    name = device["name"]
    ip = device["ip"]
    poll_ip = resolve_allowed_target(ip, list(config.device_allowed_cidrs))
    timestamp = datetime.now(timezone.utc).isoformat()

    collectors_used = ["icmp"]
    errors: List[str] = []
    failure_categories: List[str] = []
    successful_checks = 0

    try:
        icmp = probe_icmp(poll_ip, count=config.icmp_count, timeout_seconds=config.icmp_timeout_seconds)
        # A normal no-reply result is still a completed reachability measurement.
        icmp_completed = not icmp.error or icmp.error.lower().startswith("icmp unreachable")
    except Exception as exc:
        logger.warning("ICMP collection failed for %s", name, exc_info=True)
        icmp = IcmpResult(reachable=False, packet_loss_pct=100.0, error="ICMP collection failed.")
        icmp_completed = False
        failure_categories.append(_failure_category(exc=exc))
    if icmp_completed:
        successful_checks += 1
    if icmp.error:
        errors.append(icmp.error)

    ssh_data: Dict[str, Any] = {}
    snmp_data: Dict[str, Any] = {}

    snmp_community = _resolve_snmp_community(device, config)
    if device.get("snmp_enabled") and snmp_community:
        collectors_used.append("snmp")
        try:
            snmp_data = collect_snmp(
                ip=poll_ip,
                community=snmp_community,
                port=int(device.get("snmp_port") or 161),
                timeout=config.snmp_timeout_seconds,
            )
        except Exception as exc:
            logger.warning("SNMP collection failed for %s", name, exc_info=True)
            snmp_data = {"snmp_reachable": False, "error": "SNMP collection failed."}
            failure_categories.append(_failure_category(exc=exc))
        if snmp_data.get("snmp_reachable"):
            successful_checks += 1
        else:
            snmp_error = str(snmp_data.get("error") or "SNMP collector returned no data.")
            errors.append(snmp_error)
            if not any(c == "collector_exception" for c in failure_categories):
                failure_categories.append(_failure_category(error=snmp_error))

    ssh_user, ssh_pass, ssh_secret = _resolve_ssh_credentials(device, config)
    if device.get("ssh_enabled", True) and ssh_user and ssh_pass:
        collectors_used.append("ssh")
        dev_type = (device.get("device_type") or "cisco_ios").lower()
        ssh_port = int(device.get("ssh_port") or 22)
        try:
            if dev_type == "linux":
                ssh_data = collect_linux_ssh(
                    ip=poll_ip,
                    username=ssh_user,
                    password=ssh_pass,
                    port=ssh_port,
                    timeout=config.ssh_timeout_seconds,
                )
            else:
                ssh_data = collect_cisco_ssh(
                    ip=poll_ip,
                    device_type=dev_type,
                    username=ssh_user,
                    password=ssh_pass,
                    secret=ssh_secret,
                    port=ssh_port,
                    timeout=config.ssh_timeout_seconds,
                )
        except Exception as exc:
            logger.warning("SSH collection failed for %s", name, exc_info=True)
            ssh_data = {"ssh_reachable": False, "error": "SSH collection failed."}
            failure_categories.append(_failure_category(exc=exc))
        if ssh_data.get("ssh_reachable"):
            successful_checks += 1
        else:
            ssh_error = str(ssh_data.get("error") or "SSH collector returned no data.")
            errors.append(ssh_error)
            if not any(c == "collector_exception" for c in failure_categories):
                failure_categories.append(_failure_category(error=ssh_error))

    ssh_ok = ssh_data.get("ssh_reachable")
    snmp_ok = snmp_data.get("snmp_reachable")
    reachable: Optional[bool] = (
        True if ssh_ok is True or snmp_ok is True or (icmp_completed and icmp.reachable)
        else False if icmp_completed
        else None
    )
    execution_status = (
        "failed" if failure_categories and successful_checks == 0
        else "partial" if failure_categories
        else "completed"
    )

    # Prefer SSH details for Cisco CLI metrics, supplement with SNMP IF-MIB counters
    interfaces = ssh_data.get("interfaces") or snmp_data.get("interfaces") or []
    if ssh_data.get("interfaces") and snmp_data.get("interfaces"):
        snmp_by_name = {i.name.lower(): i for i in snmp_data["interfaces"]}
        for intf in interfaces:
            match = snmp_by_name.get(intf.name.lower())
            if match:
                intf.in_discards = match.in_discards
                intf.out_discards = match.out_discards
                if intf.rx_bps is None:
                    intf.rx_bps = match.rx_bps
                if intf.tx_bps is None:
                    intf.tx_bps = match.tx_bps

    interfaces_collected = bool(ssh_data.get("ssh_reachable") or snmp_data.get("snmp_reachable"))
    topology_collected = bool(ssh_data.get("ssh_reachable") and device.get("device_type", "cisco_ios").lower() != "linux")

    duration_ms = int((time.perf_counter() - started) * 1000)
    combined_error = (
        "Polling collection failed."
        if execution_status == "failed"
        else "; ".join(errors) if errors and reachable is not True else None
    )

    return TelemetryResult(
        device_name=name,
        device_ip=ip,
        timestamp=timestamp,
        reachable=reachable,
        data_source="live",
        collector_used="+".join(collectors_used),
        execution_status=execution_status,
        failure_category=failure_categories[0] if failure_categories else None,
        icmp_reachable=icmp.reachable if icmp_completed else None,
        ssh_reachable=ssh_ok,
        snmp_reachable=snmp_ok,
        latency_ms=icmp.latency_ms if icmp_completed else None,
        latency_min_ms=icmp.latency_min_ms if icmp_completed else None,
        latency_max_ms=icmp.latency_max_ms if icmp_completed else None,
        jitter_ms=icmp.jitter_ms if icmp_completed else None,
        packet_loss_pct=icmp.packet_loss_pct if icmp_completed else None,
        cpu_5s=ssh_data.get("cpu_5s") if ssh_data.get("cpu_5s") is not None else snmp_data.get("cpu_5s"),
        cpu_1m=ssh_data.get("cpu_1m") if ssh_data.get("cpu_1m") is not None else snmp_data.get("cpu_1m"),
        cpu_5m=ssh_data.get("cpu_5m") if ssh_data.get("cpu_5m") is not None else snmp_data.get("cpu_5m"),
        memory_used_mb=ssh_data.get("memory_used_mb") or snmp_data.get("memory_used_mb"),
        memory_total_mb=ssh_data.get("memory_total_mb") or snmp_data.get("memory_total_mb"),
        memory_pct=ssh_data.get("memory_pct") or snmp_data.get("memory_pct"),
        interfaces_up=ssh_data.get("interfaces_up") if ssh_data.get("interfaces_up") is not None else int(snmp_data.get("interfaces_up") or 0),
        interfaces_down=ssh_data.get("interfaces_down") if ssh_data.get("interfaces_down") is not None else int(snmp_data.get("interfaces_down") or 0),
        rx_bps=ssh_data.get("rx_bps") if ssh_data.get("rx_bps") is not None else snmp_data.get("rx_bps"),
        tx_bps=ssh_data.get("tx_bps") if ssh_data.get("tx_bps") is not None else snmp_data.get("tx_bps"),
        uptime=ssh_data.get("uptime") or snmp_data.get("uptime"),
        hostname=ssh_data.get("hostname") or snmp_data.get("hostname"),
        vendor=ssh_data.get("vendor") or device.get("vendor"),
        model=ssh_data.get("model"),
        os_version=ssh_data.get("os_version") or snmp_data.get("os_version"),
        interfaces=interfaces,
        neighbors=ssh_data.get("neighbors") or [],
        interfaces_collected=interfaces_collected,
        topology_collected=topology_collected,
        error=combined_error,
        poll_duration_ms=duration_ms,
    )


def poll_and_persist_device(device: Dict[str, Any], config: AppConfig) -> TelemetryResult:
    """Poll one device (live or simulated based on config/device poll_mode) and persist results."""
    poll_mode = (device.get("poll_mode") or "auto").lower()
    use_simulation = config.simulate_polling or poll_mode == "simulated"
    started = time.perf_counter()

    try:
        if use_simulation:
            timestamp = datetime.now(timezone.utc).isoformat()
            result = simulate_device_telemetry(device, timestamp)
        else:
            result = collect_live_device_telemetry(device, config)
    except Exception as exc:
        logger.exception("Unexpected polling failure for %s", device.get("name", "unknown"))
        result = TelemetryResult(
            device_name=str(device.get("name", "unknown")),
            device_ip=str(device.get("ip", "")),
            timestamp=datetime.now(timezone.utc).isoformat(),
            reachable=None,
            data_source="simulated" if use_simulation else "live",
            collector_used="simulator" if use_simulation else "collector",
            execution_status="failed",
            failure_category=_failure_category(exc=exc),
            error="Polling collection failed.",
            poll_duration_ms=int((time.perf_counter() - started) * 1000),
        )
    else:
        result.poll_duration_ms = int((time.perf_counter() - started) * 1000)

    save_poll(
        config.db_path,
        device_name=result.device_name,
        device_ip=result.device_ip,
        timestamp=result.timestamp,
        reachable=result.reachable is True,
        cpu_5s=result.cpu_5s,
        cpu_1m=result.cpu_1m,
        cpu_5m=result.cpu_5m,
        interfaces_up=result.interfaces_up,
        interfaces_down=result.interfaces_down,
        uptime=result.uptime,
        error=result.error,
        data_source=result.data_source,
        collector_used=result.collector_used,
        icmp_reachable=result.icmp_reachable,
        ssh_reachable=result.ssh_reachable,
        snmp_reachable=result.snmp_reachable,
        latency_ms=result.latency_ms,
        latency_min_ms=result.latency_min_ms,
        latency_max_ms=result.latency_max_ms,
        jitter_ms=result.jitter_ms,
        packet_loss_pct=result.packet_loss_pct,
        memory_used_mb=result.memory_used_mb,
        memory_total_mb=result.memory_total_mb,
        memory_pct=result.memory_pct,
        rx_bps=result.rx_bps,
        tx_bps=result.tx_bps,
        poll_duration_ms=result.poll_duration_ms,
        execution_status=result.execution_status,
        failure_category=result.failure_category,
    )

    if result.reachable and any((result.hostname, result.vendor, result.model, result.os_version)):
        update_device_discovered_metadata(
            config.db_path,
            result.device_name,
            hostname=result.hostname,
            vendor=result.vendor,
            model=result.model,
            os_version=result.os_version,
        )

    if result.interfaces_collected and result.execution_status != "failed":
        upsert_device_interfaces(
            config.db_path,
            result.device_name,
            [i.to_dict() for i in result.interfaces],
            result.timestamp,
            result.data_source,
        )

    if result.topology_collected and result.execution_status != "failed":
        upsert_topology_links(
            config.db_path,
            result.device_name,
            [n.to_dict() for n in result.neighbors],
            result.timestamp,
            result.data_source,
        )

    if result.execution_status != "failed" and result.reachable is not None:
        evaluate_alerts(config.db_path, config, result)

    logger.info(
        "Polled %s (%s) [%s/%s] status=%s failure=%s reachable=%s cpu=%s%% rtt=%sms duration=%sms",
        result.device_name,
        result.device_ip,
        result.data_source,
        result.collector_used,
        result.execution_status,
        result.failure_category,
        result.reachable,
        result.cpu_5s,
        result.latency_ms,
        result.poll_duration_ms,
        extra={"device_name": result.device_name, "data_source": result.data_source},
    )
    return result


def _run_fleet_poll_locked(config: AppConfig) -> Dict[str, Any]:
    """Execute a fleet poll cycle while holding _POLL_LOCK, always releasing it on exit."""
    global _IS_POLLING

    started = time.perf_counter()
    results: List[TelemetryResult] = []
    unhandled_failures = 0
    try:
        devices = list_devices(config.db_path, enabled_only=True)
        if not devices:
            return {
                "status": "completed", "polled": 0, "attempted": 0,
                "completed": 0, "partial": 0, "failed": 0,
                "online": 0, "offline": 0, "duration_ms": 0,
            }

        max_workers = min(config.poll_max_workers, len(devices))
        with ThreadPoolExecutor(max_workers=max_workers) as pool:
            future_map = {
                pool.submit(poll_and_persist_device, dev, config): dev
                for dev in devices
            }
            for future in as_completed(future_map):
                dev = future_map[future]
                try:
                    results.append(future.result())
                except Exception as exc:
                    unhandled_failures += 1
                    logger.error("Unexpected poll failure for %s: %s", dev["name"], exc, exc_info=True)

        duration_ms = int((time.perf_counter() - started) * 1000)
        attempted = len(devices)
        completed = sum(1 for r in results if r.execution_status == "completed")
        partial = sum(1 for r in results if r.execution_status == "partial")
        failed = sum(1 for r in results if r.execution_status == "failed") + unhandled_failures
        return {
            "status": "completed",
            "polled": attempted,
            "attempted": attempted,
            "completed": completed,
            "partial": partial,
            "failed": failed,
            "online": sum(1 for r in results if r.reachable is True),
            "offline": sum(1 for r in results if r.reachable is False),
            "duration_ms": duration_ms,
        }
    finally:
        _IS_POLLING = False
        _POLL_LOCK.release()


def poll_all_devices(config: AppConfig) -> Dict[str, Any]:
    """
    Concurrently poll all enabled devices in inventory under a mutex lock.
    Returns summary metadata (or status='already_running' if locked).
    """
    global _IS_POLLING

    if not _POLL_LOCK.acquire(blocking=False):
        return {
            "status": "already_running", "polled": 0, "attempted": 0,
            "completed": 0, "partial": 0, "failed": 0,
        }

    _IS_POLLING = True
    return _run_fleet_poll_locked(config)


def start_fleet_poll_async(config: AppConfig) -> Dict[str, Any]:
    """
    Atomically acquire the poll lock and start a background fleet poll thread.
    Returns {'status': 'started'} or {'status': 'already_running'}.
    """
    global _IS_POLLING

    if not _POLL_LOCK.acquire(blocking=False):
        return {"status": "already_running"}

    _IS_POLLING = True
    try:
        thread = threading.Thread(
            target=_run_fleet_poll_locked,
            args=(config,),
            daemon=True,
        )
        thread.start()
    except BaseException:
        _IS_POLLING = False
        _POLL_LOCK.release()
        raise
    return {"status": "started"}


def poll_single_device_by_name(device_name: str, config: AppConfig) -> Optional[Dict[str, Any]]:
    """
    Poll one named device on demand under the shared poll lock so it cannot
    overlap with fleet polling or another manual poll.
    Returns None if unknown, {'status': 'already_running', ...} if busy, or latest poll row.
    """
    global _IS_POLLING

    device = get_device(config.db_path, device_name)
    if device is None or device.get("archived"):
        return None

    if not _POLL_LOCK.acquire(blocking=False):
        return {
            "status": "already_running",
            "error": "A polling cycle is already in progress.",
        }

    _IS_POLLING = True
    try:
        device = get_device(config.db_path, device_name)
        if device is None or device.get("archived"):
            return None
        result = poll_and_persist_device(device, config)
        record_event(
            config.db_path,
            device_name=device_name,
            severity="info",
            event_type="manual_poll",
            message=f"On-demand poll {result.execution_status} for {device_name}",
            data_source=result.data_source,
        )
        return get_latest_poll_for_device(config.db_path, device_name)
    finally:
        _IS_POLLING = False
        _POLL_LOCK.release()


def get_fleet_latest(
    db_path: str,
    default_poll_interval_seconds: int = 60,
    include_archived: bool = False,
) -> List[Dict[str, Any]]:
    """Return latest poll merged with inventory metadata for every enabled device."""
    devices = list_devices(db_path, enabled_only=False, include_archived=include_archived)
    results: List[Dict[str, Any]] = []
    for dev in devices:
        attempt = get_latest_poll_for_device(db_path, dev["name"])
        latest = get_latest_successful_poll_for_device(db_path, dev["name"])
        configured_interval = dev.get("poll_interval_seconds") or dev.get("poll_interval") or default_poll_interval_seconds
        freshness_interval = max(10, int(configured_interval))
        now = datetime.now(timezone.utc)
        last_success = latest.get("timestamp") if latest else None
        age_seconds = None
        if last_success:
            try:
                observed = datetime.fromisoformat(last_success.replace("Z", "+00:00"))
                if observed.tzinfo is None:
                    observed = observed.replace(tzinfo=timezone.utc)
                age_seconds = max(0.0, (now - observed).total_seconds())
            except (ValueError, TypeError):
                age_seconds = None
        freshness = "unknown" if age_seconds is None else ("fresh" if age_seconds <= freshness_interval * 2 + 30 else "stale")
        if latest is None:
            results.append(
                {
                    "device_name": dev["name"],
                    "device_ip": dev["ip"],
                    "role": dev["role"],
                    "vendor": dev["vendor"],
                    "model": dev["model"],
                    "os_version": dev["os_version"],
                    "device_type": dev["device_type"],
                    "poll_mode": dev["poll_mode"],
                    "enabled": dev["enabled"],
                    "archived": dev["archived"],
                    "timestamp": None,
                    "reachable": None,
                    "freshness_status": "unknown",
                    "last_successful_poll_timestamp": None,
                    "last_attempt_timestamp": attempt.get("timestamp") if attempt else None,
                    "latest_attempt_execution_status": attempt.get("execution_status") if attempt else None,
                    "latest_attempt_failure_category": attempt.get("failure_category") if attempt else None,
                    "poll_interval_seconds": freshness_interval,
                    "data_source": "simulated" if dev["poll_mode"] == "simulated" else "live",
                    "collector_used": None,
                    "cpu_5s": None,
                    "cpu_1m": None,
                    "cpu_5m": None,
                    "memory_pct": None,
                    "memory_used_mb": None,
                    "memory_total_mb": None,
                    "latency_ms": None,
                    "packet_loss_pct": None,
                    "interfaces_up": 0,
                    "interfaces_down": 0,
                    "rx_bps": None,
                    "tx_bps": None,
                    "uptime": None,
                    "error": attempt.get("error") if attempt else "Waiting for first poll cycle...",
                }
            )
        else:
            latest["freshness_status"] = freshness
            latest["last_successful_poll_timestamp"] = last_success
            latest["last_attempt_timestamp"] = attempt.get("timestamp") if attempt else last_success
            latest["latest_attempt_execution_status"] = attempt.get("execution_status") if attempt else latest["execution_status"]
            latest["latest_attempt_failure_category"] = attempt.get("failure_category") if attempt else None
            latest["poll_interval_seconds"] = freshness_interval
            if freshness != "fresh":
                latest["reachable"] = None
                latest["stale_since_seconds"] = age_seconds
            latest["role"] = dev["role"]
            latest["vendor"] = dev["vendor"]
            latest["model"] = dev["model"]
            latest["os_version"] = dev["os_version"]
            latest["device_type"] = dev["device_type"]
            latest["poll_mode"] = dev["poll_mode"]
            latest["enabled"] = dev["enabled"]
            latest["archived"] = dev["archived"]
            results.append(latest)
    return results


def compute_fleet_overview(db_path: str, config: AppConfig) -> Dict[str, Any]:
    """Compute high-level NOC KPIs including weighted overall network health score."""
    fleet = get_fleet_latest(db_path, config.poll_interval_seconds)
    total = len(fleet)
    online = sum(1 for d in fleet if d["reachable"] is True)
    offline = sum(1 for d in fleet if d["reachable"] is False)
    unknown = total - online - offline
    known_total = online + offline
    availability_pct = (
        round((online / known_total) * 100.0, 1)
        if known_total > 0
        else (100.0 if total == 0 else 0.0)
    )

    live_count = sum(1 for d in fleet if d.get("data_source") == "live")
    sim_count = sum(1 for d in fleet if d.get("data_source") == "simulated")

    cpu_vals = [d["cpu_5s"] for d in fleet if d["reachable"] and d.get("cpu_5s") is not None]
    mem_vals = [d["memory_pct"] for d in fleet if d["reachable"] and d.get("memory_pct") is not None]
    lat_vals = [d["latency_ms"] for d in fleet if d["reachable"] and d.get("latency_ms") is not None]
    loss_vals = [d["packet_loss_pct"] for d in fleet if d.get("freshness_status") == "fresh" and d.get("packet_loss_pct") is not None]
    rx_vals = [d["rx_bps"] for d in fleet if d["reachable"] and d.get("rx_bps") is not None]
    tx_vals = [d["tx_bps"] for d in fleet if d["reachable"] and d.get("tx_bps") is not None]

    fresh_devices = {d["device_name"] for d in fleet if d.get("freshness_status") == "fresh"}
    active_alerts = [
        a for a in get_alerts(db_path, status="active", limit=500)
        if a.get("device_name") in fresh_devices
    ]
    crit_count = sum(1 for a in active_alerts if a["severity"] == "critical")
    warn_count = sum(1 for a in active_alerts if a["severity"] == "warning")
    info_count = sum(1 for a in active_alerts if a["severity"] == "info")

    # Weighted Network Health Score (0 - 100)
    if total == 0:
        health_score = 100.0
    elif known_total == 0:
        health_score = None
    else:
        score = availability_pct
        score -= crit_count * 6.0
        score -= warn_count * 2.5
        if cpu_vals and (sum(cpu_vals) / len(cpu_vals)) > 75.0:
            score -= 5.0
        health_score = round(max(0.0, min(100.0, score)), 1)

    return {
        "health_score": health_score,
        "total_devices": total,
        "online_devices": online,
        "offline_devices": offline,
        "unknown_devices": unknown,
        "availability_pct": availability_pct if known_total > 0 or total == 0 else None,
        "fresh_devices": sum(1 for d in fleet if d.get("freshness_status") == "fresh"),
        "stale_devices": sum(1 for d in fleet if d.get("freshness_status") == "stale"),
        "live_devices": live_count,
        "simulated_devices": sim_count,
        "global_simulate_polling": config.simulate_polling,
        "poll_interval_seconds": config.poll_interval_seconds,
        "is_polling": is_polling_active(),
        "alerts": {
            "active_total": len(active_alerts),
            "critical": crit_count,
            "warning": warn_count,
            "info": info_count,
        },
        "avg_cpu_5s": round(sum(cpu_vals) / len(cpu_vals), 1) if cpu_vals else None,
        "avg_memory_pct": round(sum(mem_vals) / len(mem_vals), 1) if mem_vals else None,
        "avg_latency_ms": round(sum(lat_vals) / len(lat_vals), 2) if lat_vals else None,
        "avg_packet_loss_pct": round(sum(loss_vals) / len(loss_vals), 1) if loss_vals else None,
        "total_rx_bps": round(sum(rx_vals), 2) if rx_vals else 0.0,
        "total_tx_bps": round(sum(tx_vals), 2) if tx_vals else 0.0,
    }


def _check_tcp_port(host: str, port: int, timeout: float = 2.5) -> Tuple[bool, Optional[float], Optional[str]]:
    """Measure TCP handshake reachability and RTT to host:port."""
    started = time.perf_counter()
    try:
        with socket.create_connection((host, port), timeout=timeout):
            elapsed_ms = round((time.perf_counter() - started) * 1000.0, 2)
            return True, elapsed_ms, None
    except OSError as exc:
        elapsed_ms = round((time.perf_counter() - started) * 1000.0, 2)
        return False, elapsed_ms, str(exc)


def run_device_diagnostics(device_name: str, config: AppConfig) -> Optional[Dict[str, Any]]:
    """
    Execute multi-layer connectivity diagnostics for a single device:
      1. Layer 3: ICMP echo probe (RTT, jitter, packet loss)
      2. Layer 4: TCP handshake on configured SSH port
      3. Application (SSH / Netmiko) capability & credential check
      4. Application (SNMPv2c) check if enabled
    Never fakes live checks; clearly reports skipped/unconfigured steps.
    """
    device = get_device(config.db_path, device_name)
    if device is None or device.get("archived"):
        return None

    ip = device["ip"]
    poll_ip = resolve_allowed_target(ip, list(config.device_allowed_cidrs))
    ssh_port = int(device.get("ssh_port") or 22)
    snmp_port = int(device.get("snmp_port") or 161)
    timestamp = datetime.now(timezone.utc).isoformat()
    checks: List[Dict[str, Any]] = []

    # 1. ICMP Echo
    icmp = probe_icmp(poll_ip, count=config.icmp_count, timeout_seconds=config.icmp_timeout_seconds)
    checks.append(
        {
            "layer": "L3 ICMP Echo",
            "status": "pass" if icmp.reachable else "fail",
            "latency_ms": icmp.latency_ms,
            "detail": (
                f"RTT avg {icmp.latency_ms} ms (min {icmp.latency_min_ms}, max {icmp.latency_max_ms}, loss {icmp.packet_loss_pct}%)"
                if icmp.reachable
                else (icmp.error or "ICMP unreachable")
            ),
        }
    )

    # 2. TCP SSH Port Handshake
    tcp_ok, tcp_ms, tcp_err = _check_tcp_port(poll_ip, ssh_port, timeout=2.5)
    checks.append(
        {
            "layer": f"L4 TCP/{ssh_port} (SSH)",
            "status": "pass" if tcp_ok else "fail",
            "latency_ms": tcp_ms,
            "detail": (
                f"TCP handshake succeeded in {tcp_ms} ms"
                if tcp_ok
                else f"TCP connect failed ({tcp_err})"
            ),
        }
    )

    # 3. SSH Session Check
    ssh_user, ssh_pass, ssh_secret = _resolve_ssh_credentials(device, config)
    if not device.get("ssh_enabled", True):
        checks.append(
            {
                "layer": "L7 Netmiko SSH",
                "status": "warn",
                "latency_ms": None,
                "detail": "SSH polling is disabled for this device.",
            }
        )
    elif not (ssh_user and ssh_pass):
        checks.append(
            {
                "layer": "L7 Netmiko SSH",
                "status": "warn",
                "latency_ms": None,
                "detail": "SSH credentials not configured (set device ssh_username/ssh_password_env or CISCO_SSH_* env vars)",
            }
        )
    elif not tcp_ok:
        checks.append(
            {
                "layer": "L7 Netmiko SSH",
                "status": "fail",
                "latency_ms": None,
                "detail": f"Skipped because TCP/{ssh_port} is unreachable",
            }
        )
    else:
        t0 = time.perf_counter()
        dev_type = (device.get("device_type") or "cisco_ios").lower()
        ssh_res = (
            collect_linux_ssh(ip=poll_ip, username=ssh_user, password=ssh_pass, port=ssh_port, timeout=config.ssh_timeout_seconds)
            if dev_type == "linux"
            else collect_cisco_ssh(
                ip=poll_ip,
                device_type=dev_type,
                username=ssh_user,
                password=ssh_pass,
                secret=ssh_secret,
                port=ssh_port,
                timeout=config.ssh_timeout_seconds,
            )
        )
        ssh_ms = round((time.perf_counter() - t0) * 1000.0, 1)
        checks.append(
            {
                "layer": "L7 Netmiko SSH",
                "status": "pass" if ssh_res.get("ssh_reachable") else "fail",
                "latency_ms": ssh_ms,
                "detail": (
                    f"Authenticated as {ssh_user}; collected {ssh_res.get('interfaces_up', 0)} up / {ssh_res.get('interfaces_down', 0)} down interfaces"
                    if ssh_res.get("ssh_reachable")
                    else str(ssh_res.get("error") or "SSH session failed")
                ),
            }
        )

    # 4. SNMPv2c Check
    snmp_comm = _resolve_snmp_community(device, config)
    if not device.get("snmp_enabled"):
        checks.append(
            {
                "layer": f"L7 SNMP/{snmp_port}",
                "status": "warn",
                "latency_ms": None,
                "detail": "SNMP polling disabled for this device",
            }
        )
    elif not snmp_comm:
        checks.append(
            {
                "layer": f"L7 SNMP/{snmp_port}",
                "status": "warn",
                "latency_ms": None,
                "detail": "SNMP enabled but community string env var not configured",
            }
        )
    else:
        t0 = time.perf_counter()
        snmp_res = collect_snmp(ip=poll_ip, community=snmp_comm, port=snmp_port, timeout=config.snmp_timeout_seconds)
        snmp_ms = round((time.perf_counter() - t0) * 1000.0, 1)
        checks.append(
            {
                "layer": f"L7 SNMP/{snmp_port}",
                "status": "pass" if snmp_res.get("snmp_reachable") else "fail",
                "latency_ms": snmp_ms,
                "detail": (
                    f"SNMPv2c responded ({snmp_res.get('hostname') or ip})"
                    if snmp_res.get("snmp_reachable")
                    else str(snmp_res.get("error") or "SNMP query failed")
                ),
            }
        )

    passed = sum(1 for c in checks if c["status"] == "pass")
    failed = sum(1 for c in checks if c["status"] == "fail")
    overall = "healthy" if failed == 0 and passed > 0 else ("degraded" if passed > 0 else "unreachable")

    record_event(
        config.db_path,
        device_name=device_name,
        severity="info" if overall == "healthy" else "warning",
        event_type="diagnostics_run",
        message=f"Connectivity diagnostics for {device_name} ({ip}): {overall} ({passed} pass, {failed} fail)",
        data_source="live",
    )

    return {
        "device_name": device_name,
        "device_ip": ip,
        "timestamp": timestamp,
        "overall": overall,
        "checks": checks,
    }
