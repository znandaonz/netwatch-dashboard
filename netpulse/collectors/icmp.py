"""
Cross-platform ICMP echo collector (reachability, RTT latency, jitter, packet loss).

Uses the OS `ping` binary with `shell=False` and strict target host validation,
avoiding raw-socket root/Administrator requirements while measuring real ICMP RTT.
"""

import platform
import re
import subprocess
from typing import Optional, Tuple

from netpulse.collectors.base import IcmpResult, validate_target_host

_WIN_LOSS_RE = re.compile(r"\((\d+)%\s+loss\)", re.IGNORECASE)
_POSIX_LOSS_RE = re.compile(r"(\d+(?:\.\d+)?)%\s+packet loss", re.IGNORECASE)
_WIN_RTT_RE = re.compile(
    r"Minimum\s*=\s*(\d+)\s*ms,\s*Maximum\s*=\s*(\d+)\s*ms,\s*Average\s*=\s*(\d+)\s*ms",
    re.IGNORECASE,
)
_POSIX_RTT_RE = re.compile(
    r"(?:rtt|round-trip)\s+min/avg/max/(?:mdev|stddev)\s*=\s*"
    r"([\d.]+)/([\d.]+)/([\d.]+)/([\d.]+)\s*ms",
    re.IGNORECASE,
)


def parse_ping_output(output: str, returncode: int) -> IcmpResult:
    """Parse Windows or Linux/macOS ping output into an IcmpResult."""
    loss_pct: Optional[float] = None
    win_loss = _WIN_LOSS_RE.search(output)
    if win_loss:
        loss_pct = float(win_loss.group(1))
    else:
        posix_loss = _POSIX_LOSS_RE.search(output)
        if posix_loss:
            loss_pct = float(posix_loss.group(1))

    rtt_min: Optional[float] = None
    rtt_avg: Optional[float] = None
    rtt_max: Optional[float] = None
    jitter: Optional[float] = None

    posix_rtt = _POSIX_RTT_RE.search(output)
    if posix_rtt:
        rtt_min = round(float(posix_rtt.group(1)), 2)
        rtt_avg = round(float(posix_rtt.group(2)), 2)
        rtt_max = round(float(posix_rtt.group(3)), 2)
        jitter = round(float(posix_rtt.group(4)), 2)
    else:
        win_rtt = _WIN_RTT_RE.search(output)
        if win_rtt:
            rtt_min = float(win_rtt.group(1))
            rtt_max = float(win_rtt.group(2))
            rtt_avg = float(win_rtt.group(3))
            # Windows ping reports integer ms without stddev; approximate jitter from half-range
            jitter = round((rtt_max - rtt_min) / 2.0, 2)

    matched_loss = loss_pct is not None
    if loss_pct is None:
        loss_pct = 0.0 if returncode == 0 else 100.0

    reachable = loss_pct < 100.0 and (returncode == 0 or rtt_avg is not None)
    error = None
    if not reachable:
        if not matched_loss and output.strip():
            first_line = output.strip().splitlines()[0].strip()
            error = f"ICMP unreachable: {first_line}"
        else:
            error = f"ICMP unreachable ({loss_pct:.0f}% packet loss)"

    return IcmpResult(
        reachable=reachable,
        latency_ms=rtt_avg,
        latency_min_ms=rtt_min,
        latency_max_ms=rtt_max,
        jitter_ms=jitter,
        packet_loss_pct=loss_pct,
        error=error,
    )


def _build_ping_command(host: str, count: int, timeout_seconds: float) -> Tuple[str, ...]:
    system = platform.system().lower()
    if system == "windows":
        timeout_ms = max(250, int(timeout_seconds * 1000))
        return ("ping", "-n", str(count), "-w", str(timeout_ms), host)
    timeout_sec = max(1, int(round(timeout_seconds)))
    flag = "-t" if system == "darwin" else "-W"
    return ("ping", "-c", str(count), flag, str(timeout_sec), host)


def probe_icmp(host: str, count: int = 3, timeout_seconds: float = 1.5) -> IcmpResult:
    """Run an ICMP echo probe against `host` and return RTT and loss metrics."""
    try:
        safe_host = validate_target_host(host)
    except ValueError as exc:
        return IcmpResult(reachable=False, packet_loss_pct=100.0, error=str(exc))

    cmd = _build_ping_command(safe_host, count=count, timeout_seconds=timeout_seconds)
    overall_timeout = max(3.0, count * timeout_seconds + 2.0)

    try:
        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=overall_timeout,
            shell=False,
            check=False,
        )
        combined = f"{proc.stdout}\n{proc.stderr}"
        return parse_ping_output(combined, proc.returncode)
    except subprocess.TimeoutExpired:
        return IcmpResult(
            reachable=False,
            packet_loss_pct=100.0,
            error=f"ICMP probe timed out after {overall_timeout:.1f}s",
        )
    except OSError as exc:
        return IcmpResult(
            reachable=False,
            packet_loss_pct=100.0,
            error=f"ICMP probe failed: {exc}",
        )
