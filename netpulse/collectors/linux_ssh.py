"""
Linux Server SSH Telemetry Collector (Netmiko).

Provides modular support for monitoring Linux servers / routers over SSH
using standard procfs/iproute2 commands (`uptime`, `free -m`, `/proc/net/dev`, `uname -sr`).
"""

from datetime import datetime, timezone
import logging
import re
import threading
from typing import Any, Dict, List, Optional, Tuple

from netmiko import ConnectHandler
from netmiko.exceptions import NetmikoAuthenticationException, NetmikoTimeoutException

from netpulse.collectors.base import InterfaceMetric
from netpulse.collectors.snmp import compute_counter_bps

logger = logging.getLogger(__name__)

_LINUX_COUNTERS_LOCK = threading.Lock()
_PREV_PROC_NET: Dict[Tuple[str, str], Tuple[float, int, int]] = {}


def parse_linux_free(output: str) -> Tuple[Optional[float], Optional[float], Optional[float]]:
    """Parse `free -m` Mem line -> (used_mb, total_mb, pct)."""
    match = re.search(r"^Mem:\s+(\d+)\s+(\d+)", output, re.MULTILINE)
    if not match:
        return None, None, None
    total = float(match.group(1))
    used = float(match.group(2))
    if total <= 0:
        return None, None, None
    return used, total, round((used / total) * 100.0, 1)


def parse_linux_uptime_and_cpu(output: str, cores: int = 1) -> Tuple[str, Optional[float]]:
    """Parse `uptime` output for uptime string and normalized 1m load %."""
    up_m = re.search(r"up\s+(.+?),\s+\d+\s+user", output)
    load_m = re.search(r"load average[s]?:\s*([\d.]+)", output)
    uptime_str = up_m.group(1).strip() if up_m else "Unknown"
    cpu_pct = None
    if load_m:
        load_1m = float(load_m.group(1))
        cpu_pct = round(min(100.0, (load_1m / max(1, cores)) * 100.0), 1)
    return uptime_str, cpu_pct


def parse_proc_net_dev(
    output: str,
    host_ip: str,
    now_epoch: Optional[float] = None,
) -> List[InterfaceMetric]:
    """Parse `/proc/net/dev` into InterfaceMetric records with delta bps."""
    ts = now_epoch if now_epoch is not None else datetime.now(timezone.utc).timestamp()
    interfaces: List[InterfaceMetric] = []

    for line in output.splitlines():
        if ":" not in line:
            continue
        iface, rest = line.split(":", 1)
        name = iface.strip()
        if not name or name == "lo":
            continue
        cols = rest.split()
        if len(cols) < 16:
            continue
        rx_bytes = int(cols[0])
        rx_errs = int(cols[2])
        rx_drop = int(cols[3])
        tx_bytes = int(cols[8])
        tx_errs = int(cols[10])
        tx_drop = int(cols[11])

        rx_bps = tx_bps = None
        with _LINUX_COUNTERS_LOCK:
            prev = _PREV_PROC_NET.get((host_ip, name))
            if prev is not None:
                elapsed = ts - prev[0]
                rx_bps = compute_counter_bps(prev[1], rx_bytes, elapsed)
                tx_bps = compute_counter_bps(prev[2], tx_bytes, elapsed)
            _PREV_PROC_NET[(host_ip, name)] = (ts, rx_bytes, tx_bytes)

        interfaces.append(
            InterfaceMetric(
                name=name,
                admin_status="up",
                oper_status="up" if (rx_bytes > 0 or tx_bytes > 0) else "down",
                rx_bps=rx_bps,
                tx_bps=tx_bps,
                in_octets=rx_bytes,
                out_octets=tx_bytes,
                in_errors=rx_errs,
                out_errors=tx_errs,
                in_discards=rx_drop,
                out_discards=tx_drop,
            )
        )
    return interfaces


def collect_linux_ssh(
    *,
    ip: str,
    username: str,
    password: str,
    port: int = 22,
    timeout: int = 10,
) -> Dict[str, Any]:
    """Collect CPU, memory, uptime, kernel, and interface counters from Linux via SSH."""
    conn_params = {
        "device_type": "linux",
        "host": ip,
        "port": port,
        "username": username,
        "password": password,
        "timeout": timeout,
    }
    try:
        with ConnectHandler(**conn_params) as net_connect:
            hostname = net_connect.send_command("hostname").strip()
            os_ver = net_connect.send_command("uname -sr").strip()
            cores_raw = net_connect.send_command("nproc").strip()
            uptime_raw = net_connect.send_command("uptime")
            free_raw = net_connect.send_command("free -m")
            net_raw = net_connect.send_command("cat /proc/net/dev")

        cores = int(cores_raw) if cores_raw.isdigit() else 1
        uptime_str, cpu_1m = parse_linux_uptime_and_cpu(uptime_raw, cores=cores)
        mem_used, mem_total, mem_pct = parse_linux_free(free_raw)
        interfaces = parse_proc_net_dev(net_raw, ip)
        up_count = sum(1 for i in interfaces if i.oper_status == "up")
        down_count = len(interfaces) - up_count

        rx_vals = [i.rx_bps for i in interfaces if i.rx_bps is not None]
        tx_vals = [i.tx_bps for i in interfaces if i.tx_bps is not None]

        return {
            "ssh_reachable": True,
            "hostname": hostname or None,
            "vendor": "Linux",
            "model": "Linux Host",
            "os_version": os_ver or None,
            "uptime": uptime_str,
            "cpu_5s": cpu_1m,
            "cpu_1m": cpu_1m,
            "cpu_5m": cpu_1m,
            "memory_used_mb": mem_used,
            "memory_total_mb": mem_total,
            "memory_pct": mem_pct,
            "interfaces_up": up_count,
            "interfaces_down": down_count,
            "rx_bps": round(sum(rx_vals), 2) if rx_vals else None,
            "tx_bps": round(sum(tx_vals), 2) if tx_vals else None,
            "interfaces": interfaces,
            "neighbors": [],
            "error": None,
        }
    except NetmikoTimeoutException:
        return {"ssh_reachable": False, "error": f"SSH timeout connecting to {ip}:{port} after {timeout}s"}
    except NetmikoAuthenticationException:
        return {"ssh_reachable": False, "error": f"SSH authentication failed for {ip}:{port}"}
    except Exception as exc:
        logger.debug("Linux SSH collection error on %s: %s", ip, exc, exc_info=True)
        return {"ssh_reachable": False, "error": f"Linux SSH error on {ip}: {exc}"}
