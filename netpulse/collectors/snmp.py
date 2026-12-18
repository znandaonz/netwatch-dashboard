"""
SNMPv2c Collector using pysnmp asyncio API.

Queries standard MIB-II & IF-MIB OIDs (sysDescr, sysUpTime, sysName, interface
status, speed, octets, errors, discards) plus Cisco Process/Memory MIBs when
available. Computes real-time bps throughput from consecutive octet counter deltas.
"""

import asyncio
from datetime import datetime, timezone
import logging
import threading
from typing import Any, Dict, List, Optional, Tuple

from pysnmp.hlapi.v3arch.asyncio import (
    CommunityData,
    ContextData,
    ObjectIdentity,
    ObjectType,
    SnmpEngine,
    UdpTransportTarget,
    get_cmd,
    walk_cmd,
)

from netpulse.collectors.base import InterfaceMetric

logger = logging.getLogger(__name__)

# Standard MIB-2 System OIDs
OID_SYS_DESCR = "1.3.6.1.2.1.1.1.0"
OID_SYS_UPTIME = "1.3.6.1.2.1.1.3.0"
OID_SYS_NAME = "1.3.6.1.2.1.1.5.0"

# Cisco CPU & Memory Pool OIDs (falls back gracefully if unsupported)
OID_CISCO_CPU_5S = "1.3.6.1.4.1.9.9.109.1.1.1.1.6.1"
OID_CISCO_CPU_1M = "1.3.6.1.4.1.9.9.109.1.1.1.1.7.1"
OID_CISCO_CPU_5M = "1.3.6.1.4.1.9.9.109.1.1.1.1.8.1"
OID_CISCO_MEM_USED = "1.3.6.1.4.1.9.9.48.1.1.1.5.1"
OID_CISCO_MEM_FREE = "1.3.6.1.4.1.9.9.48.1.1.1.6.1"

# IF-MIB Table Column Base OIDs
OID_IF_DESCR = "1.3.6.1.2.1.2.2.1.2"
OID_IF_SPEED = "1.3.6.1.2.1.2.2.1.5"
OID_IF_ADMIN_STATUS = "1.3.6.1.2.1.2.2.1.7"
OID_IF_OPER_STATUS = "1.3.6.1.2.1.2.2.1.8"
OID_IF_IN_OCTETS = "1.3.6.1.2.1.2.2.1.10"
OID_IF_IN_DISCARDS = "1.3.6.1.2.1.2.2.1.13"
OID_IF_IN_ERRORS = "1.3.6.1.2.1.2.2.1.14"
OID_IF_OUT_OCTETS = "1.3.6.1.2.1.2.2.1.16"
OID_IF_OUT_DISCARDS = "1.3.6.1.2.1.2.2.1.19"
OID_IF_OUT_ERRORS = "1.3.6.1.2.1.2.2.1.20"

# Thread-safe in-memory octet counter cache: {(device_ip, if_index): (timestamp_s, in_octets, out_octets)}
_COUNTER_LOCK = threading.Lock()
_PREV_COUNTERS: Dict[Tuple[str, str], Tuple[float, int, int]] = {}


def format_timeticks(ticks: int) -> str:
    """Convert SNMP TimeTicks (hundredths of a second) to human-readable uptime."""
    total_seconds = max(0, int(ticks) // 100)
    days, rem = divmod(total_seconds, 86400)
    hours, rem = divmod(rem, 3600)
    minutes, _ = divmod(rem, 60)
    return f"{days}d {hours:02d}h {minutes:02d}m"


def compute_counter_bps(
    prev_val: Optional[int],
    curr_val: Optional[int],
    elapsed_seconds: float,
) -> Optional[float]:
    """Compute bits/sec from two 32-bit or 64-bit octet counters."""
    if prev_val is None or curr_val is None or elapsed_seconds <= 0:
        return None
    if curr_val >= prev_val:
        delta = curr_val - prev_val
    else:
        # Handle 32-bit counter wrap-around
        delta = (2**32 - prev_val) + curr_val
    return round((delta * 8.0) / elapsed_seconds, 2)


async def _snmp_walk_map(
    engine: SnmpEngine,
    auth: CommunityData,
    target: UdpTransportTarget,
    base_oid: str,
) -> Dict[str, Any]:
    results: Dict[str, Any] = {}
    async for err_ind, err_status, _, var_binds in walk_cmd(
        engine,
        auth,
        target,
        ContextData(),
        ObjectType(ObjectIdentity(base_oid)),
        lexicographicMode=False,
    ):
        if err_ind or err_status:
            break
        for oid, val in var_binds:
            oid_str = str(oid)
            if not oid_str.startswith(base_oid + "."):
                continue
            idx = oid_str[len(base_oid) + 1 :]
            results[idx] = val
    return results


async def _collect_snmp_async(
    ip: str,
    community: str,
    port: int,
    timeout: float,
) -> Dict[str, Any]:
    engine = SnmpEngine()
    auth = CommunityData(community, mpModel=1)  # SNMPv2c
    try:
        target = await UdpTransportTarget.create((ip, port), timeout=timeout, retries=1)

        err_ind, err_status, _, var_binds = await get_cmd(
            engine,
            auth,
            target,
            ContextData(),
            ObjectType(ObjectIdentity(OID_SYS_DESCR)),
            ObjectType(ObjectIdentity(OID_SYS_UPTIME)),
            ObjectType(ObjectIdentity(OID_SYS_NAME)),
        )
        if err_ind:
            return {"snmp_reachable": False, "error": f"SNMP error on {ip}:{port}: {err_ind}"}
        if err_status:
            return {
                "snmp_reachable": False,
                "error": f"SNMP status error on {ip}:{port}: {err_status.prettyPrint()}",
            }

        sys_descr = str(var_binds[0][1]) if len(var_binds) > 0 else ""
        uptime_ticks = int(var_binds[1][1]) if len(var_binds) > 1 else 0
        sys_name = str(var_binds[2][1]) if len(var_binds) > 2 else ""

        # Optional Cisco CPU & memory OIDs
        cpu_5s = cpu_1m = cpu_5m = mem_used_mb = mem_total_mb = mem_pct = None
        _, c_err_status, _, c_binds = await get_cmd(
            engine,
            auth,
            target,
            ContextData(),
            ObjectType(ObjectIdentity(OID_CISCO_CPU_5S)),
            ObjectType(ObjectIdentity(OID_CISCO_CPU_1M)),
            ObjectType(ObjectIdentity(OID_CISCO_CPU_5M)),
            ObjectType(ObjectIdentity(OID_CISCO_MEM_USED)),
            ObjectType(ObjectIdentity(OID_CISCO_MEM_FREE)),
        )
        if not c_err_status and len(c_binds) >= 5:
            def _try_int(vb: Any) -> Optional[int]:
                txt = vb[1].prettyPrint()
                if "No Such" in txt:
                    return None
                try:
                    return int(vb[1])
                except (TypeError, ValueError):
                    return None

            c5s = _try_int(c_binds[0])
            c1m = _try_int(c_binds[1])
            c5m = _try_int(c_binds[2])
            m_used = _try_int(c_binds[3])
            m_free = _try_int(c_binds[4])
            if c5s is not None:
                cpu_5s = float(c5s)
            if c1m is not None:
                cpu_1m = float(c1m)
            if c5m is not None:
                cpu_5m = float(c5m)
            if m_used is not None and m_free is not None and (m_used + m_free) > 0:
                total_b = m_used + m_free
                mem_used_mb = round(m_used / (1024 * 1024), 2)
                mem_total_mb = round(total_b / (1024 * 1024), 2)
                mem_pct = round((m_used / total_b) * 100.0, 1)

        # Walk IF-MIB interface columns
        if_descr = await _snmp_walk_map(engine, auth, target, OID_IF_DESCR)
        if_speed = await _snmp_walk_map(engine, auth, target, OID_IF_SPEED)
        if_admin = await _snmp_walk_map(engine, auth, target, OID_IF_ADMIN_STATUS)
        if_oper = await _snmp_walk_map(engine, auth, target, OID_IF_OPER_STATUS)
        if_in_oct = await _snmp_walk_map(engine, auth, target, OID_IF_IN_OCTETS)
        if_out_oct = await _snmp_walk_map(engine, auth, target, OID_IF_OUT_OCTETS)
        if_in_err = await _snmp_walk_map(engine, auth, target, OID_IF_IN_ERRORS)
        if_out_err = await _snmp_walk_map(engine, auth, target, OID_IF_OUT_ERRORS)
        if_in_disc = await _snmp_walk_map(engine, auth, target, OID_IF_IN_DISCARDS)
        if_out_disc = await _snmp_walk_map(engine, auth, target, OID_IF_OUT_DISCARDS)

        now_epoch = datetime.now(timezone.utc).timestamp()
        interfaces: List[InterfaceMetric] = []
        up_count = 0
        down_count = 0
        total_rx = 0.0
        total_tx = 0.0
        has_rates = False

        for idx, name_val in if_descr.items():
            name = str(name_val)
            admin_code = int(if_admin[idx]) if idx in if_admin else 1
            oper_code = int(if_oper[idx]) if idx in if_oper else 2
            admin_status = "up" if admin_code == 1 else "admin-down"
            oper_status = "up" if oper_code == 1 else "down"
            if oper_status == "up":
                up_count += 1
            else:
                down_count += 1

            speed_bps = int(if_speed[idx]) if idx in if_speed else 0
            speed_mbps = round(speed_bps / 1_000_000.0, 2) if speed_bps > 0 else None

            in_oct = int(if_in_oct[idx]) if idx in if_in_oct else None
            out_oct = int(if_out_oct[idx]) if idx in if_out_oct else None

            rx_bps = tx_bps = None
            with _COUNTER_LOCK:
                prev = _PREV_COUNTERS.get((ip, idx))
                if in_oct is not None and out_oct is not None:
                    if prev is not None:
                        elapsed = now_epoch - prev[0]
                        rx_bps = compute_counter_bps(prev[1], in_oct, elapsed)
                        tx_bps = compute_counter_bps(prev[2], out_oct, elapsed)
                    _PREV_COUNTERS[(ip, idx)] = (now_epoch, in_oct, out_oct)

            if rx_bps is not None:
                total_rx += rx_bps
                has_rates = True
            if tx_bps is not None:
                total_tx += tx_bps
                has_rates = True

            interfaces.append(
                InterfaceMetric(
                    name=name,
                    admin_status=admin_status,
                    oper_status=oper_status,
                    speed_mbps=speed_mbps,
                    rx_bps=rx_bps,
                    tx_bps=tx_bps,
                    in_octets=in_oct,
                    out_octets=out_oct,
                    in_errors=int(if_in_err[idx]) if idx in if_in_err else 0,
                    out_errors=int(if_out_err[idx]) if idx in if_out_err else 0,
                    in_discards=int(if_in_disc[idx]) if idx in if_in_disc else 0,
                    out_discards=int(if_out_disc[idx]) if idx in if_out_disc else 0,
                )
            )

        return {
            "snmp_reachable": True,
            "hostname": sys_name or None,
            "os_version": sys_descr[:100] if sys_descr else None,
            "uptime": format_timeticks(uptime_ticks),
            "cpu_5s": cpu_5s,
            "cpu_1m": cpu_1m,
            "cpu_5m": cpu_5m,
            "memory_used_mb": mem_used_mb,
            "memory_total_mb": mem_total_mb,
            "memory_pct": mem_pct,
            "interfaces_up": up_count,
            "interfaces_down": down_count,
            "rx_bps": round(total_rx, 2) if has_rates else None,
            "tx_bps": round(total_tx, 2) if has_rates else None,
            "interfaces": interfaces,
            "error": None,
        }
    finally:
        engine.close_dispatcher()


def collect_snmp(
    *,
    ip: str,
    community: str,
    port: int = 161,
    timeout: float = 2.0,
) -> Dict[str, Any]:
    """Synchronous wrapper around async pysnmp collector safe for worker threads."""
    try:
        return asyncio.run(_collect_snmp_async(ip, community, port, timeout))
    except Exception as exc:
        logger.debug("SNMP collection error on %s: %s", ip, exc, exc_info=True)
        return {"snmp_reachable": False, "error": f"SNMP error on {ip}:{port}: {exc}"}
