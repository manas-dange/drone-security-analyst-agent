from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional


@dataclass
class Telemetry:
    """Simulated drone telemetry for a single frame."""

    timestamp: str  # HH:MM format (e.g. "00:01", "12:00")
    location: str  # Zone name (e.g. "main gate", "garage", "loading dock")
    altitude_m: float = 15.0
    battery_pct: int = 95
    latitude: Optional[float] = None
    longitude: Optional[float] = None


@dataclass
class FrameInput:
    """A single simulated video frame paired with telemetry."""

    frame_id: int
    description: str
    telemetry: Telemetry


@dataclass
class Alert:
    """Security or safety alert raised by the rule engine."""

    frame_id: int
    timestamp: str
    location: str
    rule_id: str
    severity: str  # "LOW", "MEDIUM", "HIGH", "CRITICAL"
    message: str
    recommendation: str


@dataclass
class IndexedFrame:
    """Processed frame stored in the SQLite index."""

    frame_id: int
    timestamp: str
    location: str
    altitude_m: float
    battery_pct: int
    description: str
    objects: List[str]
    event_log: str
    alert_flag: bool = False
    alert_messages: List[str] = field(default_factory=list)


@dataclass
class PatrolResult:
    """Aggregated output from processing a patrol sequence."""

    frames: List[IndexedFrame]
    logs: List[str]
    alerts: List[Alert]
    summary: str
    object_counts: Dict[str, int]
    context_notes: List[str] = field(default_factory=list)
    metadata: Dict[str, Any] = field(default_factory=dict)
