from __future__ import annotations

import json
from pathlib import Path

import streamlit as st
from dotenv import load_dotenv

from src.agent import DroneSecurityAgent, load_patrol_json, parse_patrol_records
from src.models import FrameInput, Telemetry

load_dotenv()

SAMPLE_PATH = Path(__file__).parent / "data" / "sample_patrol.json"
ICON_PATH = Path(__file__).parent / "assets" / "drone_icon.png"

st.set_page_config(
    page_title="Drone Security Analyst Agent",
    page_icon=str(ICON_PATH) if ICON_PATH.exists() else None,
    layout="wide",
)


def _init_agent() -> DroneSecurityAgent:
    if "agent" not in st.session_state:
        agent = DroneSecurityAgent(db_path=":memory:")
        frames = load_patrol_json(SAMPLE_PATH)
        agent.process_patrol(frames)
        st.session_state.agent = agent
        st.session_state.next_frame_id = len(frames) + 1
    return st.session_state.agent


agent = _init_agent()

head_col1, head_col2 = st.columns([0.08, 0.92])
with head_col1:
    if ICON_PATH.exists():
        st.image(str(ICON_PATH), width=56)
with head_col2:
    st.title("Drone Security Analyst Agent")
    st.caption("Simulated drone telemetry + video frame analysis, cross-frame context, alerting, and SQLite indexing.")

# --- Sidebar: Patrol Controls & Dynamic Frame Injection ---
with st.sidebar:
    st.header("Patrol Controls")
    if st.button("Reset to Sample Patrol", use_container_width=True):
        frames = load_patrol_json(SAMPLE_PATH)
        agent.process_patrol(frames)
        st.session_state.next_frame_id = len(frames) + 1
        st.rerun()

    uploaded = st.file_uploader("Upload Custom Patrol JSON", type=["json"])
    if uploaded is not None:
        try:
            records = json.loads(uploaded.read().decode("utf-8"))
            frames = parse_patrol_records(records)
            agent.process_patrol(frames)
            st.session_state.next_frame_id = len(frames) + 1
            st.success(f"Loaded {len(frames)} frames from {uploaded.name}")
        except Exception as exc:
            st.error(f"Invalid JSON format: {exc}")

    st.divider()
    st.subheader("Inject Live Frame + Telemetry")
    with st.form("inject_frame_form"):
        inj_time = st.text_input("Timestamp (HH:MM)", value="00:05")
        inj_loc = st.text_input("Location / Zone", value="main gate")
        inj_alt = st.number_input("Altitude (m)", min_value=0.0, max_value=120.0, value=14.0)
        inj_bat = st.slider("Battery (%)", min_value=1, max_value=100, value=40)
        inj_desc = st.text_area(
            "Frame Description",
            value="Person loitering near main gate holding flashlight",
        )
        submitted = st.form_submit_button("Process New Frame", use_container_width=True)
        if submitted and inj_desc.strip():
            new_frame = FrameInput(
                frame_id=st.session_state.next_frame_id,
                description=inj_desc.strip(),
                telemetry=Telemetry(
                    timestamp=inj_time.strip(),
                    location=inj_loc.strip(),
                    altitude_m=float(inj_alt),
                    battery_pct=int(inj_bat),
                ),
            )
            agent.add_frame(new_frame)
            st.session_state.next_frame_id += 1
            st.success(f"Processed Frame {new_frame.frame_id}")
            st.rerun()

    st.divider()
    llm_status = "Connected (Gemini)" if agent.llm.is_available else "Deterministic Fallback (No API Key)"
    st.caption(f"AI Mode: **{llm_status}**")

# --- Top Metrics & One-Sentence Summary ---
all_frames = agent.query_index()
high_alerts = [a for a in agent.alerts if a.severity in ("HIGH", "CRITICAL")]

c1, c2, c3, c4 = st.columns(4)
c1.metric("Frames Indexed", len(all_frames))
c2.metric("Total Alerts", len(agent.alerts))
c3.metric("High / Critical Alerts", len(high_alerts))
c4.metric("Tracked Entities", len(agent.context.entity_counts))

st.info(f"**Patrol Summary:** {agent.summarize()}")

if agent.context.context_notes:
    with st.expander("Cross-Frame Context Notes", expanded=True):
        for note in agent.context.context_notes:
            st.write(f"- {note}")

# --- Main Tabs ---
tab_alerts, tab_logs, tab_index, tab_qa = st.tabs(
    ["Alerts & Recommendations", "Activity Logs", "Frame Index Search", "Ask the Agent"]
)

with tab_alerts:
    if not agent.alerts:
        st.success("No security or safety alerts raised.")
    else:
        for alert in reversed(agent.alerts):
            with st.container(border=True):
                if alert.severity in ("CRITICAL", "HIGH"):
                    st.error(f"[{alert.severity}] {alert.message}")
                elif alert.severity == "MEDIUM":
                    st.warning(f"[{alert.severity}] {alert.message}")
                else:
                    st.info(f"[{alert.severity}] {alert.message}")
                st.caption(
                    f"Frame #{alert.frame_id} | Rule: `{alert.rule_id}` | Location: `{alert.location}` | Time: `{alert.timestamp}`"
                )
                st.write(f"**Recommendation:** {alert.recommendation}")

with tab_logs:
    if not all_frames:
        st.write("No logs yet.")
    else:
        for f in all_frames:
            status = "[ALERT]" if f.alert_flag else "[OK]"
            st.write(
                f"**{status} Frame {f.frame_id}** (`{f.timestamp}` | `{f.location}` | {f.altitude_m}m | Battery {f.battery_pct}%): {f.event_log}"
            )

with tab_index:
    col_q, col_loc, col_s, col_e, col_a = st.columns([2, 1.5, 1, 1, 1])
    obj_query = col_q.text_input("Object keyword", placeholder="e.g. truck, person, f150")
    locations = ["All"] + sorted({f.location for f in all_frames})
    loc_filter = col_loc.selectbox("Location", locations)
    start_t = col_s.text_input("Start time (HH:MM)", placeholder="00:00")
    end_t = col_e.text_input("End time (HH:MM)", placeholder="23:59")
    alerts_only = col_a.checkbox("Alerts only", value=False)

    results = agent.query_index(
        object_query=obj_query or None,
        location=None if loc_filter == "All" else loc_filter,
        start_time=start_t or None,
        end_time=end_t or None,
        alerts_only=alerts_only,
    )
    st.caption(f"Showing {len(results)} matching frame(s)")
    if results:
        table_rows = [
            {
                "Frame": f.frame_id,
                "Time": f.timestamp,
                "Location": f.location,
                "Alt (m)": f.altitude_m,
                "Battery (%)": f.battery_pct,
                "Objects": ", ".join(f.objects) if f.objects else "-",
                "Event Log": f.event_log,
                "Alert": "YES" if f.alert_flag else "No",
            }
            for f in results
        ]
        st.dataframe(table_rows, use_container_width=True, hide_index=True)

with tab_qa:
    st.write("Ask follow-up questions about the patrol:")
    q_cols = st.columns(3)
    preset = None
    if q_cols[0].button("What objects were in the video?"):
        preset = "What objects were in the video?"
    if q_cols[1].button("Show all truck events"):
        preset = "Show all truck events"
    if q_cols[2].button("Were there any alerts?"):
        preset = "Were there any alerts?"

    user_q = st.text_input("Your question", value=preset or "", placeholder="e.g. Did the blue truck come back?")
    if user_q.strip():
        st.markdown(agent.answer_question(user_q.strip()))
