"""
Modular telemetry collector interfaces and normalized data structures.
"""

from netpulse.collectors.base import (
    IcmpResult,
    InterfaceMetric,
    NeighborLink,
    TelemetryResult,
    validate_target_host,
)

__all__ = [
    "IcmpResult",
    "InterfaceMetric",
    "NeighborLink",
    "TelemetryResult",
    "validate_target_host",
]
