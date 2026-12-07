from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

from src.models import FrameInput

# Canonical object keywords mapped to searchable tags
VEHICLE_PATTERNS: List[Tuple[str, List[str]]] = [
    (r"\bblue\s+ford\s+f-?150\b", ["blue ford f150", "ford f150", "truck", "vehicle"]),
    (r"\bford\s+f-?150\b", ["ford f150", "truck", "vehicle"]),
    (r"\bdelivery\s+van\b", ["delivery van", "van", "vehicle"]),
    (r"\b(?:blue|red|white|black|silver|gray|grey)?\s*(?:pickup\s+)?truck\b", ["truck", "vehicle"]),
    (r"\bvan\b", ["van", "vehicle"]),
    (r"\b(?:car|sedan|suv|vehicle)\b", ["vehicle"]),
]

PERSON_PATTERNS: List[Tuple[str, List[str]]] = [
    (r"\bmaintenance\s+worker\b", ["maintenance worker", "person"]),
    (r"\bdelivery\s+(?:driver|person)\b", ["delivery driver", "person"]),
    (r"\b(?:person|individual|intruder|suspect|man|woman|pedestrian)\b", ["person"]),
]


@dataclass
class PatrolContext:
    """Maintains cross-frame state across an entire patrol."""

    entity_counts: Dict[str, int] = field(default_factory=dict)
    entity_locations: Dict[str, List[str]] = field(default_factory=dict)
    zone_person_streak: Dict[str, int] = field(default_factory=dict)
    last_location: Optional[str] = None
    context_notes: List[str] = field(default_factory=list)

    def reset(self) -> None:
        self.entity_counts.clear()
        self.entity_locations.clear()
        self.zone_person_streak.clear()
        self.last_location = None
        self.context_notes.clear()


class FrameAnalyzer:
    """Extracts objects, events, and cross-frame context from simulated frames."""

    def extract_objects(self, description: str) -> Tuple[List[str], Optional[str]]:
        """Return (searchable_tags, primary_subject_label)."""
        text = description.lower()
        tags: List[str] = []
        primary: Optional[str] = None

        for pattern, mapped_tags in VEHICLE_PATTERNS:
            match = re.search(pattern, text)
            if match:
                matched_phrase = " ".join(match.group(0).split())
                if primary is None:
                    primary = matched_phrase.title() if "ford" not in matched_phrase else self._format_f150(matched_phrase)
                for tag in mapped_tags:
                    if tag not in tags:
                        tags.append(tag)
                if matched_phrase not in tags:
                    tags.append(matched_phrase)

        for pattern, mapped_tags in PERSON_PATTERNS:
            match = re.search(pattern, text)
            if match:
                matched_phrase = " ".join(match.group(0).split())
                if primary is None:
                    primary = matched_phrase.title()
                for tag in mapped_tags:
                    if tag not in tags:
                        tags.append(tag)

        if not tags and "clear" not in text:
            if "drone" in text:
                tags.append("drone")

        return tags, primary

    @staticmethod
    def _format_f150(phrase: str) -> str:
        words = phrase.split()
        formatted = []
        for w in words:
            if re.match(r"f-?150", w, re.IGNORECASE):
                formatted.append("F150")
            else:
                formatted.append(w.capitalize())
        return " ".join(formatted)

    def analyze_frame(
        self, frame: FrameInput, context: PatrolContext
    ) -> Tuple[List[str], Optional[str], str, Dict[str, int]]:
        """Analyze one frame and update cross-frame context.

        Returns:
            objects: list of normalized object tags
            primary_subject: human-readable subject name if detected
            event_log: formatted log string
            frame_meta: dict with repeat_count and person_streak
        """
        objects, primary = self.extract_objects(frame.description)
        loc = frame.telemetry.location.strip().lower()
        ts = frame.telemetry.timestamp.strip()

        # Update person loitering streak per zone
        if "person" in objects and "maintenance worker" not in objects:
            context.zone_person_streak[loc] = context.zone_person_streak.get(loc, 0) + 1
        else:
            context.zone_person_streak[loc] = 0

        person_streak = context.zone_person_streak[loc]

        # Track repeat appearances of named entities (e.g., Blue Ford F150)
        repeat_count = 0
        if primary:
            key = primary.lower()
            context.entity_counts[key] = context.entity_counts.get(key, 0) + 1
            repeat_count = context.entity_counts[key]
            context.entity_locations.setdefault(key, []).append(f"{frame.telemetry.location} ({ts})")

            if repeat_count == 2 and "vehicle" in objects:
                note = f"{primary} entered twice today (seen at {', '.join(context.entity_locations[key])})."
                if note not in context.context_notes:
                    context.context_notes.append(note)

        # Build concise human-readable event log
        if primary:
            action = self._infer_action(frame.description)
            suffix = f" ({repeat_count}x today)" if repeat_count > 1 and "vehicle" in objects else ""
            event_log = f"{primary} {action} at {frame.telemetry.location}, {ts}.{suffix}"
        else:
            event_log = f"{frame.description.rstrip('.')} at {frame.telemetry.location}, {ts}."

        context.last_location = loc
        return objects, primary, event_log, {
            "repeat_count": repeat_count,
            "person_streak": person_streak,
        }

    @staticmethod
    def _infer_action(description: str) -> str:
        text = description.lower()
        if "loiter" in text:
            return "loitering"
        if "entered again" in text or "re-entered" in text:
            return "entered again"
        if "enter" in text:
            return "entering"
        if "park" in text:
            return "parked"
        if "inspect" in text:
            return "inspecting"
        return "spotted"
