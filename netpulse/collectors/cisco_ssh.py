"""
Cisco IOS SSH Telemetry Collector (Netmiko).

Collects real control-plane and data-plane metrics over SSH:
  - CPU utilization (5s, 1m, 5m)
  - Processor memory pool usage
  - Device version, model, hostname, and uptime
  - Per-interface operational status, bandwidth rates (5-min), and error counters
  - Layer-2 topology neighbors via CDP and LLDP
"""

import logging
import re
from typing import Any, Dict, List, Optional, Tuple

from netmiko import ConnectHandler
from netmiko.exceptions import (
    NetmikoAuthenticationException,
    NetmikoTimeoutException,
)

from netpulse.collectors.base import InterfaceMetric, NeighborLink

logger = logging.getLogger(__name__)

_CPU_RE = re.compile(
    r"five seconds:\s*(\d+)%.*?one minute:\s*(\d+)%.*?five minutes:\s*(\d+)%",
    re.IGNORECASE,
)
_PROC_MEM_RE = re.compile(
    r"Processor\s+Pool\s+Total:\s*(\d+)\s+Used:\s*(\d+)\s+Free:\s*(\d+)",
    re.IGNORECASE,
)
_MEM_STATS_RE = re.compile(
    r"Processor\s+\S+\s+(\d+)\s+(\d+)\s+(\d+)",
    re.IGNORECASE,
)
_UPTIME_RE = re.compile(r"^(.+?)\s+uptime is\s+(.+)$", re.IGNORECASE | re.MULTILINE)
_IOS_VERSION_RE = re.compile(r"Version\s+([0-9A-Za-z.()]+)", re.IGNORECASE)
_MODEL_RE = re.compile(
    r"(?:cisco|Model\s+number\s*:)\s*([A-Za-z0-9-]+(?:/[A-Za-z0-9-]+)?)",
    re.IGNORECASE,
)
_INTF_BRIEF_STATUS = {"up", "down", "administratively", "deleted", "reset"}


def parse_cpu_usage(output: str) -> Tuple[Optional[float], Optional[float], Optional[float]]:
    """Parse Cisco IOS `show processes cpu | include CPU utilization` output."""
    match = _CPU_RE.search(output)
    if not match:
        return None, None, None
    return float(match.group(1)), float(match.group(2)), float(match.group(3))


def parse_memory_usage(output: str) -> Tuple[Optional[float], Optional[float], Optional[float]]:
    """
    Parse Cisco IOS `show processes memory sorted | include Processor Pool`
    or `show memory statistics` output.

    Returns (used_mb, total_mb, used_pct).
    """
    match = _PROC_MEM_RE.search(output) or _MEM_STATS_RE.search(output)
    if not match:
        return None, None, None
    total_bytes = int(match.group(1))
    used_bytes = int(match.group(2))
    if total_bytes <= 0:
        return None, None, None
    total_mb = round(total_bytes / (1024 * 1024), 2)
    used_mb = round(used_bytes / (1024 * 1024), 2)
    pct = round((used_bytes / total_bytes) * 100.0, 1)
    return used_mb, total_mb, pct


def parse_version_info(output: str) -> Dict[str, Optional[str]]:
    """Parse hostname, uptime, IOS version, and hardware model from `show version`."""
    hostname: Optional[str] = None
    uptime: Optional[str] = None
    os_version: Optional[str] = None
    model: Optional[str] = None

    uptime_match = _UPTIME_RE.search(output)
    if uptime_match:
        hostname = uptime_match.group(1).strip()
        uptime = uptime_match.group(2).strip()

    ver_match = _IOS_VERSION_RE.search(output)
    if ver_match:
        os_version = f"IOS {ver_match.group(1).strip()}"

    for line in output.splitlines():
        if "bytes of memory" in line.lower() or "processor" in line.lower():
            m = re.search(r"cisco\s+([A-Za-z0-9-]+(?:/[A-Za-z0-9-]+)?)", line, re.IGNORECASE)
            if m:
                model = m.group(1)
                break
        if "model number" in line.lower():
            m = _MODEL_RE.search(line)
            if m:
                model = m.group(1)
                break

    return {
        "hostname": hostname,
        "uptime": uptime or "Unknown",
        "os_version": os_version,
        "model": model,
    }


def parse_uptime(output: str) -> str:
    """Backward-compatible helper returning uptime string from `show version`."""
    match = re.search(r"uptime is\s+(.+)", output, re.IGNORECASE)
    return match.group(1).strip() if match else "Unknown"


def parse_ip_interface_brief(output: str) -> Tuple[int, int, Dict[str, Dict[str, str]]]:
    """
    Parse `show ip interface brief` cleanly without false positives.

    Returns (up_count, down_count, {intf_name: {ip, admin_status, oper_status}}).
    """
    up_count = 0
    down_count = 0
    parsed: Dict[str, Dict[str, str]] = {}

    row_re = re.compile(
        r"^(\S+)\s+"  # Interface name
        r"(\d+\.\d+\.\d+\.\d+|unassigned)\s+"  # IP-Address
        r"(?:YES|NO)\s+\S+\s+"  # OK? Method
        r"(administratively\s+down|up|down|deleted|reset)\s+"  # Status
        r"(up|down)\s*$",  # Protocol
        re.IGNORECASE,
    )

    for line in output.splitlines():
        clean = line.strip()
        if not clean or clean.lower().startswith("interface"):
            continue
        match = row_re.match(clean)
        if not match:
            continue

        intf_name = match.group(1)
        ip_addr = match.group(2)
        status_raw = match.group(3).lower()
        protocol = match.group(4).lower()

        admin_status = "admin-down" if "administratively" in status_raw else "up"
        is_up = status_raw == "up" and protocol == "up"
        oper_status = "up" if is_up else "down"

        if is_up:
            up_count += 1
        else:
            down_count += 1

        parsed[intf_name] = {
            "ip_address": "" if ip_addr.lower() == "unassigned" else ip_addr,
            "admin_status": admin_status,
            "oper_status": oper_status,
        }

    return up_count, down_count, parsed


def parse_interface_counts(output: str) -> Tuple[int, int]:
    """Backward-compatible wrapper returning (up_count, down_count)."""
    up_count, down_count, _ = parse_ip_interface_brief(output)
    return up_count, down_count


def parse_show_interfaces(
    output: str,
    brief_map: Optional[Dict[str, Dict[str, str]]] = None,
) -> List[InterfaceMetric]:
    """
    Parse `show interfaces` output into InterfaceMetric objects including
    descriptions, speeds, 5-min RX/TX bit rates, and input/output error counters.
    """
    blocks = re.split(r"(?=^\S+\s+is\s+(?:up|down|administratively down))", output, flags=re.MULTILINE)
    metrics: List[InterfaceMetric] = []
    brief_map = brief_map or {}

    for block in blocks:
        header = re.match(
            r"^(\S+)\s+is\s+(administratively down|up|down),\s+line protocol is\s+(up|down)",
            block.strip(),
            re.IGNORECASE,
        )
        if not header:
            continue

        name = header.group(1)
        raw_admin = header.group(2).lower()
        line_proto = header.group(3).lower()
        admin_status = "admin-down" if "administratively" in raw_admin else "up"
        oper_status = "up" if raw_admin == "up" and line_proto == "up" else "down"

        desc_m = re.search(r"Description:\s*(.+)", block)
        mac_m = re.search(r"address is\s+([0-9a-fA-F.]{14}|(?:[0-9a-fA-F]{2}:){5}[0-9a-fA-F]{2})", block)
        bw_m = re.search(r"BW\s+(\d+)\s+Kbit", block, re.IGNORECASE)
        rx_m = re.search(r"5 minute input rate\s+(\d+)\s+bits/sec", block, re.IGNORECASE)
        tx_m = re.search(r"5 minute output rate\s+(\d+)\s+bits/sec", block, re.IGNORECASE)
        in_err_m = re.search(r"(\d+)\s+input errors", block, re.IGNORECASE)
        out_err_m = re.search(r"(\d+)\s+output errors", block, re.IGNORECASE)
        drops_m = re.search(r"Total output drops:\s*(\d+)", block, re.IGNORECASE)

        brief = brief_map.get(name, {})
        speed_mbps = round(int(bw_m.group(1)) / 1000.0, 2) if bw_m else None

        metrics.append(
            InterfaceMetric(
                name=name,
                description=desc_m.group(1).strip() if desc_m else None,
                ip_address=brief.get("ip_address") or None,
                mac_address=mac_m.group(1) if mac_m else None,
                admin_status=admin_status,
                oper_status=oper_status,
                speed_mbps=speed_mbps,
                rx_bps=float(rx_m.group(1)) if rx_m else None,
                tx_bps=float(tx_m.group(1)) if tx_m else None,
                in_errors=int(in_err_m.group(1)) if in_err_m else 0,
                out_errors=int(out_err_m.group(1)) if out_err_m else 0,
                out_discards=int(drops_m.group(1)) if drops_m else 0,
            )
        )

    return metrics


def parse_cdp_neighbors_detail(output: str) -> List[NeighborLink]:
    """Parse Cisco `show cdp neighbors detail` into NeighborLink entries."""
    links: List[NeighborLink] = []
    entries = re.split(r"-{10,}", output)
    for entry in entries:
        dev_m = re.search(r"Device ID:\s*([^\s(]+)", entry, re.IGNORECASE)
        if not dev_m:
            continue
        target_device = dev_m.group(1).split(".")[0].strip()
        ip_m = re.search(r"IP address:\s*(\d+\.\d+\.\d+\.\d+)", entry, re.IGNORECASE)
        plat_m = re.search(r"Platform:\s*([^,\n]+)", entry, re.IGNORECASE)
        intf_m = re.search(
            r"Interface:\s*([^,\s]+),\s*Port ID \(outgoing port\):\s*(\S+)",
            entry,
            re.IGNORECASE,
        )
        if not intf_m:
            continue
        links.append(
            NeighborLink(
                source_interface=intf_m.group(1).strip(),
                target_device=target_device,
                target_interface=intf_m.group(2).strip(),
                target_ip=ip_m.group(1) if ip_m else None,
                target_platform=plat_m.group(1).strip() if plat_m else None,
                protocol="cdp",
                status="up",
            )
        )
    return links


def parse_lldp_neighbors_detail(output: str) -> List[NeighborLink]:
    """Parse Cisco `show lldp neighbors detail` into NeighborLink entries."""
    links: List[NeighborLink] = []
    entries = re.split(r"-{10,}", output)
    for entry in entries:
        sys_m = re.search(r"System Name:\s*(\S+)", entry, re.IGNORECASE)
        local_m = re.search(r"Local Intf:\s*(\S+)", entry, re.IGNORECASE)
        port_m = re.search(r"Port id:\s*(\S+)", entry, re.IGNORECASE)
        if not (sys_m and local_m and port_m):
            continue
        ip_m = re.search(r"Management Addresses:[\s\S]*?IP:\s*(\d+\.\d+\.\d+\.\d+)", entry, re.IGNORECASE)
        desc_m = re.search(r"System Description:\s*\n\s*(.+)", entry, re.IGNORECASE)
        links.append(
            NeighborLink(
                source_interface=local_m.group(1).strip(),
                target_device=sys_m.group(1).split(".")[0].strip(),
                target_interface=port_m.group(1).strip(),
                target_ip=ip_m.group(1) if ip_m else None,
                target_platform=desc_m.group(1).strip()[:80] if desc_m else None,
                protocol="lldp",
                status="up",
            )
        )
    return links


def collect_cisco_ssh(
    *,
    ip: str,
    device_type: str,
    username: str,
    password: str,
    secret: str = "",
    port: int = 22,
    timeout: int = 10,
) -> Dict[str, Any]:
    """
    Open a Netmiko SSH connection to a Cisco IOS/IOS-XE device and collect
    CPU, memory, version/uptime, interface stats, and CDP/LLDP neighbors.
    """
    conn_params = {
        "device_type": device_type or "cisco_ios",
        "host": ip,
        "port": port,
        "username": username,
        "password": password,
        "secret": secret,
        "timeout": timeout,
        "banner_timeout": timeout,
        "auth_timeout": timeout,
    }

    try:
        with ConnectHandler(**conn_params) as net_connect:
            if secret:
                net_connect.enable()

            cpu_raw = net_connect.send_command("show processes cpu | include CPU utilization")
            mem_raw = net_connect.send_command("show processes memory sorted | include Processor Pool")
            ver_raw = net_connect.send_command("show version")
            brief_raw = net_connect.send_command("show ip interface brief")
            intf_raw = net_connect.send_command("show interfaces")
            cdp_raw = net_connect.send_command("show cdp neighbors detail")
            lldp_raw = net_connect.send_command("show lldp neighbors detail")

        cpu_5s, cpu_1m, cpu_5m = parse_cpu_usage(cpu_raw)
        mem_used_mb, mem_total_mb, mem_pct = parse_memory_usage(mem_raw)
        ver_info = parse_version_info(ver_raw)
        up_count, down_count, brief_map = parse_ip_interface_brief(brief_raw)
        interfaces = parse_show_interfaces(intf_raw, brief_map)

        # Fallback if `show interfaces` produced nothing
        if not interfaces and brief_map:
            interfaces = [
                InterfaceMetric(
                    name=iname,
                    ip_address=info["ip_address"] or None,
                    admin_status=info["admin_status"],
                    oper_status=info["oper_status"],
                )
                for iname, info in brief_map.items()
            ]

        neighbors = parse_cdp_neighbors_detail(cdp_raw)
        if not neighbors:
            neighbors = parse_lldp_neighbors_detail(lldp_raw)

        rx_vals = [i.rx_bps for i in interfaces if i.rx_bps is not None]
        tx_vals = [i.tx_bps for i in interfaces if i.tx_bps is not None]

        return {
            "ssh_reachable": True,
            "cpu_5s": cpu_5s,
            "cpu_1m": cpu_1m,
            "cpu_5m": cpu_5m,
            "memory_used_mb": mem_used_mb,
            "memory_total_mb": mem_total_mb,
            "memory_pct": mem_pct,
            "interfaces_up": up_count,
            "interfaces_down": down_count,
            "rx_bps": round(sum(rx_vals), 2) if rx_vals else None,
            "tx_bps": round(sum(tx_vals), 2) if tx_vals else None,
            "uptime": ver_info["uptime"],
            "hostname": ver_info["hostname"],
            "vendor": "Cisco",
            "model": ver_info["model"],
            "os_version": ver_info["os_version"],
            "interfaces": interfaces,
            "neighbors": neighbors,
            "error": None,
        }

    except NetmikoTimeoutException:
        return {
            "ssh_reachable": False,
            "error": f"SSH timeout connecting to {ip}:{port} after {timeout}s",
        }
    except NetmikoAuthenticationException:
        return {
            "ssh_reachable": False,
            "error": f"SSH authentication failed for {ip}:{port}",
        }
    except Exception as exc:
        logger.debug("SSH collection error on %s: %s", ip, exc, exc_info=True)
        return {
            "ssh_reachable": False,
            "error": f"SSH error on {ip}: {exc}",
        }
