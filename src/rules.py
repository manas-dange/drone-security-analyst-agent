from __future__ import annotations

from typing import List, Optional

from src.models import Alert, FrameInput


def _is_nighttime(timestamp: str) -> bool:
    """Return True if HH:MM timestamp is between 22:00 and 05:00."""
    try:
        hour_str, minute_str = timestamp.strip().split(":")
        hour = int(hour_str)
        minute = int(minute_str)
        if not (0 <= hour <= 23 and 0 <= minute <= 59):
            return False
        return hour >= 22 or hour < 5
    except (ValueError, AttributeError):
        return False


class RuleEngine:
    """Evaluates security and safety rules over analyzed frames and context."""

    def evaluate(
        self,
        frame: FrameInput,
        objects: List[str],
        primary_subject: Optional[str],
        frame_meta: dict,
    ) -> List[Alert]:
        alerts: List[Alert] = []
        ts = frame.telemetry.timestamp
        loc = frame.telemetry.location
        desc_lower = frame.description.lower()
        is_night = _is_nighttime(ts)

        is_person = "person" in objects and "maintenance worker" not in objects
        person_streak = frame_meta.get("person_streak", 0)
        repeat_count = frame_meta.get("repeat_count", 0)

        # Rule 1: Loitering (explicit keyword or >= 2 consecutive frames at same zone)
        if is_person and (person_streak >= 2 or "loiter" in desc_lower):
            severity = "CRITICAL" if is_night else "HIGH"
            alerts.append(
                Alert(
                    frame_id=frame.frame_id,
                    timestamp=ts,
                    location=loc,
                    rule_id="loitering",
                    severity=severity,
                    message=f"Person loitering at {loc}, {ts}.",
                    recommendation=(
                        f"Activate spotlight and audio warning at {loc}; dispatch on-site security to verify."
                    ),
                )
            )
        # Rule 2: After-hours person at perimeter
        elif is_person and is_night:
            alerts.append(
                Alert(
                    frame_id=frame.frame_id,
                    timestamp=ts,
                    location=loc,
                    rule_id="after_hours_person",
                    severity="HIGH",
                    message=f"Person detected at {loc} after hours, {ts}.",
                    recommendation=(
                        f"Keep drone locked on {loc} and alert night watch to monitor for loitering."
                    ),
                )
            )

        # Rule 3: Repeat vehicle appearance
        if "vehicle" in objects and repeat_count >= 2 and primary_subject:
            alerts.append(
                Alert(
                    frame_id=frame.frame_id,
                    timestamp=ts,
                    location=loc,
                    rule_id="repeat_vehicle",
                    severity="LOW",
                    message=f"Repeat vehicle: {primary_subject} spotted {repeat_count} times (at {loc}, {ts}).",
                    recommendation=f"Verify {primary_subject} against authorized visitor/fleet list.",
                )
            )

        # Rule 4: Drone low battery safety check
        if frame.telemetry.battery_pct < 20:
            alerts.append(
                Alert(
                    frame_id=frame.frame_id,
                    timestamp=ts,
                    location=loc,
                    rule_id="low_battery_safety",
                    severity="MEDIUM",
                    message=f"Low drone battery ({frame.telemetry.battery_pct}%) near {loc}, {ts}.",
                    recommendation="Abort patrol and initiate immediate Return-to-Dock (RTD) for charging.",
                )
            )

        return alerts
