"""Unit tests for Cisco IOS, Linux, ICMP, SNMP, and host-validation parsers."""

import pytest

from netpulse.collectors.base import validate_target_host
from netpulse.collectors.cisco_ssh import (
    parse_cdp_neighbors_detail,
    parse_cpu_usage,
    parse_interface_counts,
    parse_ip_interface_brief,
    parse_lldp_neighbors_detail,
    parse_memory_usage,
    parse_show_interfaces,
    parse_version_info,
)
from netpulse.collectors.icmp import parse_ping_output
from netpulse.collectors.linux_ssh import (
    parse_linux_free,
    parse_linux_uptime_and_cpu,
    parse_proc_net_dev,
)
from netpulse.collectors.snmp import compute_counter_bps, format_timeticks


def test_validate_target_host():
    assert validate_target_host("10.10.1.1") == "10.10.1.1"
    assert validate_target_host("router-01.corp.local") == "router-01.corp.local"
    for bad in ("", "-n 1 10.0.0.1", "10.0.0.1; whoami", "10.0.0.1 && dir", "bad host"):
        with pytest.raises(ValueError):
            validate_target_host(bad)


def test_cisco_cpu_and_memory_parsers():
    cpu_raw = "CPU utilization for five seconds: 23%/4%; one minute: 18%; five minutes: 15%"
    assert parse_cpu_usage(cpu_raw) == (23.0, 18.0, 15.0)
    assert parse_cpu_usage("No CPU data") == (None, None, None)

    mem_raw = "Processor Pool Total: 1048576000 Used: 419430400 Free: 629145600"
    used_mb, total_mb, pct = parse_memory_usage(mem_raw)
    assert total_mb == 1000.0
    assert used_mb == 400.0
    assert pct == 40.0


def test_cisco_version_and_interfaces_parsers():
    ver_raw = """
Cisco IOS XE Software, Version 17.06.04
Core-Router-01 uptime is 4 weeks, 2 days, 11 hours, 18 minutes
cisco ISR4451-X/K9 (1RU) processor with 1795999K/6147K bytes of memory.
"""
    ver = parse_version_info(ver_raw)
    assert ver["hostname"] == "Core-Router-01"
    assert "4 weeks, 2 days" in ver["uptime"]
    assert ver["os_version"] == "IOS 17.06.04"
    assert ver["model"] == "ISR4451-X/K9"

    brief_raw = """
Interface                  IP-Address      OK? Method Status                Protocol
GigabitEthernet0/0         10.10.1.1       YES NVRAM  up                    up
GigabitEthernet0/1         unassigned      YES unset  administratively down down
GigabitEthernet0/2         10.10.9.1       YES manual down                  down
Some random banner line that contains down or up
"""
    up, down, brief_map = parse_ip_interface_brief(brief_raw)
    assert up == 1
    assert down == 2
    assert parse_interface_counts(brief_raw) == (1, 2)
    assert brief_map["GigabitEthernet0/1"]["admin_status"] == "admin-down"
    assert brief_map["GigabitEthernet0/2"]["admin_status"] == "up"
    assert brief_map["GigabitEthernet0/2"]["oper_status"] == "down"

    intf_raw = """
GigabitEthernet0/0 is up, line protocol is up
  Hardware is ISR4451-X-4x1GE, address is aabb.cc00.0100 (bia aabb.cc00.0100)
  Description: Uplink to Edge-Gateway-01
  MTU 1500 bytes, BW 1000000 Kbit/sec, DLY 10 usec,
  5 minute input rate 125000000 bits/sec, 14000 packets/sec
  5 minute output rate 95000000 bits/sec, 11000 packets/sec
     2 input errors, 0 CRC, 0 frame, 0 overrun, 0 ignored
     0 output errors, 0 collisions, 1 interface resets
     Total output drops: 3
"""
    intfs = parse_show_interfaces(intf_raw, brief_map)
    assert len(intfs) == 1
    g0 = intfs[0]
    assert g0.name == "GigabitEthernet0/0"
    assert g0.description == "Uplink to Edge-Gateway-01"
    assert g0.ip_address == "10.10.1.1"
    assert g0.speed_mbps == 1000.0
    assert g0.rx_bps == 125000000.0
    assert g0.tx_bps == 95000000.0
    assert g0.in_errors == 2
    assert g0.out_drops if hasattr(g0, "out_drops") else g0.out_discards == 3


def test_cdp_and_lldp_parsers():
    cdp_raw = """
-------------------------
Device ID: Dist-Switch-01.corp.local
Entry address(es):
  IP address: 10.10.2.1
Platform: cisco C9300-48P,  Capabilities: Switch IGMP
Interface: GigabitEthernet0/0/1,  Port ID (outgoing port): GigabitEthernet1/0/1
"""
    cdp = parse_cdp_neighbors_detail(cdp_raw)
    assert len(cdp) == 1
    assert cdp[0].target_device == "Dist-Switch-01"
    assert cdp[0].source_interface == "GigabitEthernet0/0/1"
    assert cdp[0].target_interface == "GigabitEthernet1/0/1"
    assert cdp[0].target_ip == "10.10.2.1"

    lldp_raw = """
------------------------------------------------
Local Intf: Gi0/1
Chassis id: 001e.bd00.1200
Port id: Gi1/0/2
System Name: Access-Switch-Lab.local
System Description:
  Cisco IOS Software, C2960X
Management Addresses:
    IP: 10.10.10.15
"""
    lldp = parse_lldp_neighbors_detail(lldp_raw)
    assert len(lldp) == 1
    assert lldp[0].target_device == "Access-Switch-Lab"
    assert lldp[0].target_ip == "10.10.10.15"
    assert lldp[0].protocol == "lldp"


def test_icmp_parsers_windows_and_linux():
    win_ok = """
Ping statistics for 10.10.1.1:
    Packets: Sent = 3, Received = 3, Lost = 0 (0% loss),
Approximate round trip times in milli-seconds:
    Minimum = 2ms, Maximum = 6ms, Average = 4ms
"""
    res = parse_ping_output(win_ok, 0)
    assert res.reachable is True
    assert res.latency_ms == 4.0
    assert res.jitter_ms == 2.0
    assert res.packet_loss_pct == 0.0

    linux_ok = """
3 packets transmitted, 3 received, 0% packet loss, time 2003ms
rtt min/avg/max/mdev = 1.120/2.450/4.110/1.230 ms
"""
    res_lx = parse_ping_output(linux_ok, 0)
    assert res_lx.reachable is True
    assert res_lx.latency_ms == 2.45
    assert res_lx.jitter_ms == 1.23

    win_down = """
Ping statistics for 192.168.50.1:
    Packets: Sent = 3, Received = 0, Lost = 3 (100% loss),
"""
    res_down = parse_ping_output(win_down, 1)
    assert res_down.reachable is False
    assert res_down.packet_loss_pct == 100.0


def test_snmp_helpers_and_linux_parsers():
    assert format_timeticks(12345600) == "1d 10h 17m"
    assert compute_counter_bps(1000, 2000, 10.0) == 800.0
    # 32-bit wrap-around check
    assert compute_counter_bps(2**32 - 500, 500, 10.0) == 800.0

    used, total, pct = parse_linux_free("Mem:           4096        1024        2048")
    assert (used, total, pct) == (1024.0, 4096.0, 25.0)

    up, cpu = parse_linux_uptime_and_cpu(" 12:00:00 up 5 days,  4:12,  1 user,  load average: 1.00, 0.80, 0.70", cores=4)
    assert "5 days" in up
    assert cpu == 25.0

    proc_net = """
Inter-|   Receive                                                |  Transmit
 face |bytes    packets errs drop fifo frame compressed multicast|bytes    packets errs drop fifo colls carrier compressed
    lo: 1000    10      0    0    0     0          0         0     1000     10      0    0    0     0       0          0
  eth0: 100000  500     1    2    0     0          0         0     200000   600     0    0    0     0       0          0
"""
    intfs = parse_proc_net_dev(proc_net, "10.0.0.99", now_epoch=100.0)
    assert len(intfs) == 1
    assert intfs[0].name == "eth0"
    assert intfs[0].in_errors == 1
    assert intfs[0].in_discards == 2
