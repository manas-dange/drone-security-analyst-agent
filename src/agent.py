from __future__ import annotations

import json
from pathlib import Path
from typing import Dict, List, Optional

from src.analyzer import FrameAnalyzer, PatrolContext
from src.indexer import FrameIndexer
from src.llm import LLMClient
from src.models import Alert, FrameInput, IndexedFrame, PatrolResult, Telemetry
from src.rules import RuleEngine


def load_patrol_json(path: str | Path) -> List[FrameInput]:
    """Load simulated frames + telemetry from a JSON file."""
    raw = json.loads(Path(path).read_text(encoding="utf-8"))
    return parse_patrol_records(raw)


def parse_patrol_records(records: list) -> List[FrameInput]:
    """Parse a list of dicts into FrameInput objects."""
    frames: List[FrameInput] = []
    for idx, item in enumerate(records, start=1):
        tel = item.get("telemetry", {})
        frames.append(
            FrameInput(
                frame_id=int(item.get("frame_id", idx)),
                description=str(item["description"]),
                telemetry=Telemetry(
                    timestamp=str(tel.get("timestamp", "00:00")),
                    location=str(tel.get("location", "unknown")),
                    altitude_m=float(tel.get("altitude_m", 15.0)),
                    battery_pct=int(tel.get("battery_pct", 95)),
                    latitude=tel.get("latitude"),
                    longitude=tel.get("longitude"),
                ),
            )
        )
    return frames


class DroneSecurityAgent:
    """Coordinates frame analysis, context tracking, alerting, indexing, and Q&A."""

    def __init__(
        self,
        db_path: str = ":memory:",
        llm_client: Optional[LLMClient] = None,
    ) -> None:
        self.analyzer = FrameAnalyzer()
        self.rules = RuleEngine()
        self.indexer = FrameIndexer(db_path=db_path)
        self.context = PatrolContext()
        self.llm = llm_client or LLMClient()
        self.alerts: List[Alert] = []
        self.logs: List[str] = []

    def process_patrol(self, frames: List[FrameInput]) -> PatrolResult:
        """Reset state and process a full sequence of simulated frames."""
        self.indexer.clear()
        self.context.reset()
        self.alerts.clear()
        self.logs.clear()

        indexed_frames: List[IndexedFrame] = []
        for frame in frames:
            indexed = self._process_single(frame)
            indexed_frames.append(indexed)

        summary = self.summarize()
        return PatrolResult(
            frames=indexed_frames,
            logs=list(self.logs),
            alerts=list(self.alerts),
            summary=summary,
            object_counts=dict(self.context.entity_counts),
            context_notes=list(self.context.context_notes),
        )

    def add_frame(self, frame: FrameInput) -> IndexedFrame:
        """Process and index a single new frame into the ongoing patrol."""
        return self._process_single(frame)

    def _process_single(self, frame: FrameInput) -> IndexedFrame:
        objects, primary, event_log, meta = self.analyzer.analyze_frame(frame, self.context)
        frame_alerts = self.rules.evaluate(frame, objects, primary, meta)

        self.logs.append(event_log)
        self.alerts.extend(frame_alerts)

        indexed = IndexedFrame(
            frame_id=frame.frame_id,
            timestamp=frame.telemetry.timestamp,
            location=frame.telemetry.location,
            altitude_m=frame.telemetry.altitude_m,
            battery_pct=frame.telemetry.battery_pct,
            description=frame.description,
            objects=objects,
            event_log=event_log,
            alert_flag=len(frame_alerts) > 0,
            alert_messages=[a.message for a in frame_alerts],
        )
        self.indexer.add_frame(indexed)
        return indexed

    def query_index(
        self,
        object_query: Optional[str] = None,
        location: Optional[str] = None,
        start_time: Optional[str] = None,
        end_time: Optional[str] = None,
        alerts_only: bool = False,
    ) -> List[IndexedFrame]:
        return self.indexer.query_frames(
            object_query=object_query,
            location=location,
            start_time=start_time,
            end_time=end_time,
            alerts_only=alerts_only,
        )

    def summarize(self) -> str:
        """Return a one-sentence summary of the processed patrol."""
        frames = self.indexer.query_frames()
        if not frames:
            return "No patrol frames have been processed yet."

        if self.llm.is_available:
            prompt = (
                "Summarize this drone security patrol in exactly ONE concise sentence, "
                "highlighting key vehicles/people and any security alerts.\n\n"
                f"Logs:\n" + "\n".join(self.logs) + "\n\n"
                f"Alerts:\n" + "\n".join(a.message for a in self.alerts)
            )
            ai_summary = self.llm.generate(prompt)
            if ai_summary:
                return ai_summary

        # Deterministic one-sentence fallback
        entities = ", ".join(
            f"{name.title()} ({count}x)" for name, count in self.context.entity_counts.items()
        ) or "routine perimeter checks"
        high_alerts = [a for a in self.alerts if a.severity in ("HIGH", "CRITICAL")]
        if high_alerts:
            lead_alert = high_alerts[-1].message.rstrip(".")
            return (
                f"Across {len(frames)} patrol frames, the drone logged {entities} "
                f"and raised {len(self.alerts)} alerts including: {lead_alert}."
            )
        return (
            f"Across {len(frames)} patrol frames, the drone logged {entities} "
            f"with {len(self.alerts)} total alerts."
        )

    def answer_question(self, question: str) -> str:
        """Answer follow-up questions using the indexed frames and patrol context."""
        frames = self.indexer.query_frames()
        if not frames:
            return "No patrol data is loaded yet. Run a patrol first."

        if self.llm.is_available:
            context_lines = [
                f"- Frame {f.frame_id} [{f.timestamp} @ {f.location}]: {f.description} | Objects: {f.objects}"
                for f in frames
            ]
            alert_lines = [
                f"- [{a.severity}] {a.message} (Recommendation: {a.recommendation})"
                for a in self.alerts
            ]
            prompt = (
                "You are a Drone Security Analyst Agent. Answer the user's question concisely "
                "using ONLY the patrol frames, context notes, and alerts below.\n\n"
                "Frames:\n" + "\n".join(context_lines) + "\n\n"
                "Context Notes:\n" + ("\n".join(self.context.context_notes) or "None") + "\n\n"
                "Alerts:\n" + ("\n".join(alert_lines) or "None") + "\n\n"
                f"Question: {question}"
            )
            ai_answer = self.llm.generate(prompt)
            if ai_answer:
                return ai_answer

        return self._fallback_qa(question, frames)

    def _fallback_qa(self, question: str, frames: List[IndexedFrame]) -> str:
        q = question.lower().strip()

        if "object" in q or "what" in q and ("seen" in q or "in the video" in q or "detected" in q):
            if not self.context.entity_counts:
                return "No vehicles or people were detected in the patrol."
            items = [f"{k.title()} ({v}x)" for k, v in self.context.entity_counts.items()]
            return "Detected objects: " + ", ".join(items) + "."

        if "alert" in q or "suspicious" in q or "incident" in q or "loiter" in q:
            if not self.alerts:
                return "No security or safety alerts were raised during this patrol."
            return "Alerts raised:\n" + "\n".join(
                f"- [{a.severity}] {a.message} Recommendation: {a.recommendation}"
                for a in self.alerts
            )

        if "summary" in q:
            return self.summarize()

        # Keyword search across indexed frames (e.g., "truck", "f150", "gate", "garage")
        stop_words = {
            "what", "when", "where", "who", "did", "was", "were", "the", "a", "an",
            "in", "on", "at", "to", "for", "of", "all", "show", "me", "any", "how",
            "many", "times", "come", "back", "events", "video", "patrol",
        }
        keywords = [w.strip("?.,!") for w in q.split() if w.strip("?.,!") not in stop_words]
        matched: List[IndexedFrame] = []
        for kw in keywords:
            if not kw:
                continue
            for f in self.indexer.query_frames(object_query=kw):
                if f not in matched:
                    matched.append(f)
            for f in self.indexer.query_frames(location=kw):
                if f not in matched:
                    matched.append(f)

        if matched:
            lines = [f"- Frame {f.frame_id} ({f.timestamp} at {f.location}): {f.event_log}" for f in matched]
            return "Matching patrol events:\n" + "\n".join(lines)

        return self.summarize()
