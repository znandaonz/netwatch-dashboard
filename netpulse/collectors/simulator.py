"""
Clearly labeled Simulated Telemetry Collector for local development and demos.

Produces realistic metrics, interface traffic/errors, and CDP/LLDP neighbor
relationships, while ALWAYS setting `data_source="simulated"` so real telemetry
and synthetic data are never confused.
"""

import math
import random
import time
from typing import Any, Dict, List

from netpulse.collectors.base import InterfaceMetric, NeighborLink, TelemetryResult

SIMULATED_PROFILES: Dict[str, Dict[str, Any]] = {
    "Core-Router-01": {
        "model": "ISR4451-X/K9",
        "os_version": "IOS-XE 17.6.4",
        "base_cpu": 26.0,
        "base_mem": 42.0,
        "mem_total_mb": 4096.0,
        "base_latency": 2.4,
        "up": 18,
        "down": 2,
        "uptime": "42d 11h 18m",
        "interfaces": [
            ("GigabitEthernet0/0/0", "Uplink to Edge-Gateway-01", 1000.0, "up", 412e6, 288e6),
            ("GigabitEthernet0/0/1", "Trunk to Dist-Switch-01", 1000.0, "up", 310e6, 395e6),
            ("GigabitEthernet0/0/2", "Trunk to Dist-Switch-02", 1000.0, "up", 220e6, 205e6),
            ("Loopback0", "OSPF Router-ID", 8000.0, "up", 12000.0, 12000.0),
        ],
        "neighbors": [
            ("GigabitEthernet0/0/0", "Edge-Gateway-01", "GigabitEthernet0/0", "10.10.0.254", "cisco ASR1001-X", "cdp"),
            ("GigabitEthernet0/0/1", "Dist-Switch-01", "GigabitEthernet1/0/1", "10.10.2.1", "cisco C9300-48P", "cdp"),
            ("GigabitEthernet0/0/2", "Dist-Switch-02", "GigabitEthernet1/0/1", "10.10.2.2", "cisco C9300-48P", "cdp"),
        ],
    },
    "Dist-Switch-01": {
        "model": "C9300-48P",
        "os_version": "IOS-XE 17.3.5",
        "base_cpu": 73.5,
        "base_mem": 68.0,
        "mem_total_mb": 8192.0,
        "base_latency": 4.8,
        "up": 44,
        "down": 4,
        "uptime": "19d 04h 52m",
        "interfaces": [
            ("GigabitEthernet1/0/1", "Uplink to Core-Router-01", 1000.0, "up", 390e6, 315e6),
            ("GigabitEthernet1/0/2", "Link to Access-Switch-Lab", 1000.0, "up", 145e6, 98e6),
            ("TenGigabitEthernet1/1/1", "Crosslink to Dist-Switch-02", 10000.0, "up", 620e6, 580e6),
        ],
        "neighbors": [
            ("GigabitEthernet1/0/1", "Core-Router-01", "GigabitEthernet0/0/1", "10.10.1.1", "cisco ISR4451-X", "cdp"),
            ("GigabitEthernet1/0/2", "Access-Switch-Lab", "GigabitEthernet0/1", "10.10.10.15", "cisco WS-C2960X", "lldp"),
            ("TenGigabitEthernet1/1/1", "Dist-Switch-02", "TenGigabitEthernet1/1/1", "10.10.2.2", "cisco C9300-48P", "cdp"),
        ],
    },
    "Dist-Switch-02": {
        "model": "C9300-48P",
        "os_version": "IOS-XE 17.3.5",
        "base_cpu": 21.0,
        "base_mem": 48.0,
        "mem_total_mb": 8192.0,
        "base_latency": 4.2,
        "up": 40,
        "down": 8,
        "uptime": "19d 04h 49m",
        "interfaces": [
            ("GigabitEthernet1/0/1", "Uplink to Core-Router-01", 1000.0, "up", 205e6, 218e6),
            ("TenGigabitEthernet1/1/1", "Crosslink to Dist-Switch-01", 10000.0, "up", 580e6, 610e6),
            ("GigabitEthernet1/0/48", "Branch Tunnel Backup", 1000.0, "down", 0.0, 0.0),
        ],
        "neighbors": [
            ("GigabitEthernet1/0/1", "Core-Router-01", "GigabitEthernet0/0/2", "10.10.1.1", "cisco ISR4451-X", "cdp"),
            ("TenGigabitEthernet1/1/1", "Dist-Switch-01", "TenGigabitEthernet1/1/1", "10.10.2.1", "cisco C9300-48P", "cdp"),
        ],
    },
    "Edge-Gateway-01": {
        "model": "ASR1001-X",
        "os_version": "IOS-XE 17.9.2",
        "base_cpu": 84.0,
        "base_mem": 76.5,
        "mem_total_mb": 8192.0,
        "base_latency": 11.6,
        "up": 8,
        "down": 0,
        "uptime": "87d 22h 05m",
        "interfaces": [
            ("GigabitEthernet0/0", "Core Transit", 1000.0, "up", 290e6, 415e6),
            ("GigabitEthernet0/1", "ISP-Primary BGP", 1000.0, "up", 760e6, 520e6),
            ("Tunnel0", "DMVPN Branch Hub", 100.0, "up", 28e6, 19e6),
        ],
        "neighbors": [
            ("GigabitEthernet0/0", "Core-Router-01", "GigabitEthernet0/0/0", "10.10.1.1", "cisco ISR4451-X", "cdp"),
        ],
    },
    "Access-Switch-Lab": {
        "model": "WS-C2960X-24TS-L",
        "os_version": "IOS 15.2(7)E",
        "base_cpu": 14.0,
        "base_mem": 37.0,
        "mem_total_mb": 512.0,
        "base_latency": 7.1,
        "up": 16,
        "down": 8,
        "uptime": "6d 15h 31m",
        "interfaces": [
            ("GigabitEthernet0/1", "Uplink to Dist-Switch-01", 1000.0, "up", 98e6, 142e6),
            ("FastEthernet0/12", "Lab Rack Telemetry", 100.0, "up", 18e6, 12e6),
        ],
        "neighbors": [
            ("GigabitEthernet0/1", "Dist-Switch-01", "GigabitEthernet1/0/2", "10.10.2.1", "cisco C9300-48P", "lldp"),
        ],
    },
    "Branch-Router-02": {
        "model": "ISR4331/K9",
        "os_version": "IOS-XE 17.3.4",
        "offline": True,
        "error": "NetmikoTimeoutException: TCP connection to 192.168.50.1:22 timed out after 10s (simulated)",
        "neighbors": [
            ("GigabitEthernet0/0/0", "Edge-Gateway-01", "Tunnel0", "10.10.0.254", "cisco ASR1001-X", "cdp"),
        ],
    },
}


def simulate_device_telemetry(device: Dict[str, Any], timestamp: str) -> TelemetryResult:
    """Generate clearly labeled simulated telemetry for local demos."""
    name = device["name"]
    ip = device["ip"]
    profile = SIMULATED_PROFILES.get(
        name,
        {
            "model": "IOSv",
            "os_version": "IOS 15.9(3)M",
            "base_cpu": 24.0,
            "base_mem": 44.0,
            "mem_total_mb": 2048.0,
            "base_latency": 6.0,
            "up": 10,
            "down": 2,
            "uptime": "14d 08h 10m",
            "interfaces": [
                ("GigabitEthernet0/0", "Management", 1000.0, "up", 45e6, 32e6),
            ],
            "neighbors": [],
        },
    )

    if profile.get("offline"):
        neighbors = [
            NeighborLink(
                source_interface=n[0],
                target_device=n[1],
                target_interface=n[2],
                target_ip=n[3],
                target_platform=n[4],
                protocol=n[5],
                status="down",
            )
            for n in profile.get("neighbors", [])
        ]
        return TelemetryResult(
            device_name=name,
            device_ip=ip,
            timestamp=timestamp,
            reachable=False,
            data_source="simulated",
            collector_used="simulator",
            icmp_reachable=False,
            ssh_reachable=False,
            snmp_reachable=False,
            packet_loss_pct=100.0,
            model=profile.get("model"),
            os_version=profile.get("os_version"),
            neighbors=neighbors,
            interfaces_collected=False,
            topology_collected=False,
            error=profile.get("error", f"Simulated timeout connecting to {ip}:22"),
            poll_duration_ms=12,
        )

    phase = (time.time() / 60.0) + (abs(hash(name)) % 17)
    wave = math.sin(phase / 3.0) * 7.5
    jitter_noise = random.uniform(-4.0, 4.5)

    cpu_5s = round(min(97.0, max(3.0, profile["base_cpu"] + wave + jitter_noise)), 1)
    cpu_1m = round(min(95.0, max(3.0, profile["base_cpu"] + wave * 0.65)), 1)
    cpu_5m = round(min(94.0, max(3.0, profile["base_cpu"] + wave * 0.35)), 1)

    mem_pct = round(min(96.0, max(12.0, profile["base_mem"] + math.cos(phase / 5.0) * 3.0)), 1)
    mem_total = float(profile["mem_total_mb"])
    mem_used = round(mem_total * (mem_pct / 100.0), 2)

    latency = round(max(0.4, profile["base_latency"] + random.uniform(-0.8, 2.4)), 2)
    lat_min = round(max(0.2, latency - random.uniform(0.3, 1.0)), 2)
    lat_max = round(latency + random.uniform(0.6, 3.2), 2)
    jitter = round((lat_max - lat_min) / 2.0, 2)

    interfaces: List[InterfaceMetric] = []
    total_rx = 0.0
    total_tx = 0.0
    for intf_name, desc, speed, oper, base_rx, base_tx in profile.get("interfaces", []):
        scale = random.uniform(0.84, 1.18) if oper == "up" else 0.0
        rx = round(base_rx * scale, 2)
        tx = round(base_tx * scale, 2)
        total_rx += rx
        total_tx += tx
        interfaces.append(
            InterfaceMetric(
                name=intf_name,
                description=desc,
                admin_status="up" if oper == "up" else "admin-down",
                oper_status=oper,
                speed_mbps=speed,
                rx_bps=rx,
                tx_bps=tx,
                in_errors=random.randint(0, 2) if oper == "up" and "Edge" in name else 0,
                out_errors=0,
            )
        )

    neighbors = [
        NeighborLink(
            source_interface=n[0],
            target_device=n[1],
            target_interface=n[2],
            target_ip=n[3],
            target_platform=n[4],
            protocol=n[5],
            status="up",
        )
        for n in profile.get("neighbors", [])
    ]

    return TelemetryResult(
        device_name=name,
        device_ip=ip,
        timestamp=timestamp,
        reachable=True,
        data_source="simulated",
        collector_used="simulator",
        icmp_reachable=True,
        ssh_reachable=True,
        snmp_reachable=False,
        latency_ms=latency,
        latency_min_ms=lat_min,
        latency_max_ms=lat_max,
        jitter_ms=jitter,
        packet_loss_pct=0.0,
        cpu_5s=cpu_5s,
        cpu_1m=cpu_1m,
        cpu_5m=cpu_5m,
        memory_used_mb=mem_used,
        memory_total_mb=mem_total,
        memory_pct=mem_pct,
        interfaces_up=int(profile["up"]),
        interfaces_down=int(profile["down"]),
        rx_bps=round(total_rx, 2),
        tx_bps=round(total_tx, 2),
        uptime=profile["uptime"],
        hostname=name,
        vendor=device.get("vendor", "Cisco"),
        model=profile.get("model"),
        os_version=profile.get("os_version"),
        interfaces=interfaces,
        neighbors=neighbors,
        interfaces_collected=True,
        topology_collected=True,
        error=None,
        poll_duration_ms=random.randint(15, 48),
    )
