"""
Normalized telemetry dataclasses and host validation shared across all collectors.
"""

from dataclasses import dataclass, field
import ipaddress
import re
from typing import Any, Dict, List, Optional

_HOSTNAME_RE = re.compile(
    r"^(?=.{1,253}$)(?!-)[A-Za-z0-9-]{1,63}(?<!-)(\.(?!-)[A-Za-z0-9-]{1,63}(?<!-))*$"
)


def validate_target_host(host: str) -> str:
    """
    Validate an IPv4/IPv6 address or DNS hostname before passing to network tools.
    Prevents command/argument injection when invoking system ping or SSH/SNMP.
    """
    cleaned = host.strip()
    if not cleaned or cleaned.startswith("-"):
        raise ValueError(f"Invalid target host: {host!r}")
    try:
        ipaddress.ip_address(cleaned)
        return cleaned
    except ValueError:
        if _HOSTNAME_RE.match(cleaned):
            return cleaned
    raise ValueError(f"Invalid IP address or hostname: {host!r}")


@dataclass
class InterfaceMetric:
    name: str
    admin_status: str = "up"
    oper_status: str = "down"
    description: Optional[str] = None
    ip_address: Optional[str] = None
    mac_address: Optional[str] = None
    speed_mbps: Optional[float] = None
    rx_bps: Optional[float] = None
    tx_bps: Optional[float] = None
    in_octets: Optional[int] = None
    out_octets: Optional[int] = None
    in_errors: int = 0
    out_errors: int = 0
    in_discards: int = 0
    out_discards: int = 0

    def to_dict(self) -> Dict[str, Any]:
        return {
            "name": self.name,
            "description": self.description,
            "ip_address": self.ip_address,
            "mac_address": self.mac_address,
            "admin_status": self.admin_status,
            "oper_status": self.oper_status,
            "speed_mbps": self.speed_mbps,
            "rx_bps": self.rx_bps,
            "tx_bps": self.tx_bps,
            "in_octets": self.in_octets,
            "out_octets": self.out_octets,
            "in_errors": self.in_errors,
            "out_errors": self.out_errors,
            "in_discards": self.in_discards,
            "out_discards": self.out_discards,
        }


@dataclass
class NeighborLink:
    source_interface: str
    target_device: str
    target_interface: str
    target_ip: Optional[str] = None
    target_platform: Optional[str] = None
    protocol: str = "cdp"
    status: str = "up"

    def to_dict(self) -> Dict[str, Any]:
        return {
            "source_interface": self.source_interface,
            "target_device": self.target_device,
            "target_interface": self.target_interface,
            "target_ip": self.target_ip,
            "target_platform": self.target_platform,
            "protocol": self.protocol,
            "status": self.status,
        }


@dataclass
class IcmpResult:
    reachable: bool
    latency_ms: Optional[float] = None
    latency_min_ms: Optional[float] = None
    latency_max_ms: Optional[float] = None
    jitter_ms: Optional[float] = None
    packet_loss_pct: float = 100.0
    error: Optional[str] = None


@dataclass
class TelemetryResult:
    device_name: str
    device_ip: str
    timestamp: str
    reachable: Optional[bool]
    data_source: str = "live"  # "live" | "simulated"
    collector_used: str = "icmp"
    execution_status: str = "completed"  # "completed" | "partial" | "failed"
    failure_category: Optional[str] = None
    interfaces_collected: bool = False
    topology_collected: bool = False

    icmp_reachable: Optional[bool] = None
    ssh_reachable: Optional[bool] = None
    snmp_reachable: Optional[bool] = None

    latency_ms: Optional[float] = None
    latency_min_ms: Optional[float] = None
    latency_max_ms: Optional[float] = None
    jitter_ms: Optional[float] = None
    packet_loss_pct: Optional[float] = None

    cpu_5s: Optional[float] = None
    cpu_1m: Optional[float] = None
    cpu_5m: Optional[float] = None
    memory_used_mb: Optional[float] = None
    memory_total_mb: Optional[float] = None
    memory_pct: Optional[float] = None

    interfaces_up: int = 0
    interfaces_down: int = 0
    rx_bps: Optional[float] = None
    tx_bps: Optional[float] = None
    uptime: Optional[str] = None

    hostname: Optional[str] = None
    vendor: Optional[str] = None
    model: Optional[str] = None
    os_version: Optional[str] = None

    interfaces: List[InterfaceMetric] = field(default_factory=list)
    neighbors: List[NeighborLink] = field(default_factory=list)
    error: Optional[str] = None
    poll_duration_ms: int = 0
