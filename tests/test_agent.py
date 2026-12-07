from __future__ import annotations

from pathlib import Path

from src.agent import DroneSecurityAgent, load_patrol_json
from src.llm import LLMClient
from src.models import FrameInput, Telemetry

SAMPLE_JSON = Path(__file__).resolve().parent.parent / "data" / "sample_patrol.json"


def _make_agent() -> DroneSecurityAgent:
    # Force deterministic fallback in tests (no external network call)
    return DroneSecurityAgent(db_path=":memory:", llm_client=LLMClient(api_key=""))


def test_truck_logged_and_repeat_context_tracked() -> None:
    agent = _make_agent()
    frames = load_patrol_json(SAMPLE_JSON)
    result = agent.process_patrol(frames)

    # Frame 3: Blue Ford F150 at garage, 12:00
    f3 = result.frames[2]
    assert "Blue Ford F150" in f3.event_log
    assert "garage" in f3.event_log
    assert "12:00" in f3.event_log

    # Cross-frame context: entered twice today
    assert result.object_counts.get("blue ford f150") == 2
    assert any("twice today" in note for note in result.context_notes)


def test_midnight_and_loitering_alerts_raised() -> None:
    agent = _make_agent()
    frames = load_patrol_json(SAMPLE_JSON)
    result = agent.process_patrol(frames)

    rule_ids = [a.rule_id for a in result.alerts]
    assert "after_hours_person" in rule_ids
    assert "loitering" in rule_ids
    assert "low_battery_safety" in rule_ids

    loitering_alerts = [a for a in result.alerts if a.rule_id == "loitering"]
    assert loitering_alerts[0].severity == "CRITICAL"
    assert "main gate" in loitering_alerts[0].message.lower()


def test_frame_index_queries_by_object_location_and_time() -> None:
    agent = _make_agent()
    frames = load_patrol_json(SAMPLE_JSON)
    agent.process_patrol(frames)

    truck_frames = agent.query_index(object_query="truck")
    assert len(truck_frames) == 2
    assert all("truck" in f.objects for f in truck_frames)

    gate_frames = agent.query_index(location="main gate")
    assert len(gate_frames) == 3

    overnight_frames = agent.query_index(start_time="23:00", end_time="01:00")
    assert len(overnight_frames) == 3
    assert [f.timestamp for f in overnight_frames] == ["00:01", "00:03", "00:08"]


def test_dynamic_frame_injection_and_qa() -> None:
    agent = _make_agent()
    frames = load_patrol_json(SAMPLE_JSON)
    agent.process_patrol(frames)

    new_frame = FrameInput(
        frame_id=10,
        description="Red pickup truck parked near main gate",
        telemetry=Telemetry(timestamp="00:12", location="main gate", altitude_m=15.0, battery_pct=15),
    )
    indexed = agent.add_frame(new_frame)
    assert indexed.alert_flag is True
    assert len(agent.query_index(object_query="truck")) == 3

    summary = agent.summarize()
    assert "patrol frames" in summary.lower()

    qa_objects = agent.answer_question("What objects were in the video?")
    assert "Blue Ford F150" in qa_objects

    qa_trucks = agent.answer_question("Show all truck events")
    assert "Frame 3" in qa_trucks and "Frame 5" in qa_trucks
