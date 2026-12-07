# Plan: Drone Security Analyst Agent

A simple, end-to-end prototype of a **Drone Security Analyst Agent** that processes simulated drone telemetry and video frames, maintains cross-frame context, raises rule-based + AI-assisted security alerts, indexes every frame in a queryable store, and presents everything in a deployable web dashboard.

---

## 1. Feature Spec

- **Value to Property Owner:** Automates 24/7 perimeter monitoring from a docked drone by turning raw video frames and telemetry into searchable activity logs, instant security alerts with recommended actions, and natural-language answers—so owners don't have to scrub through hours of footage.
- **Key Requirements:**
  1. **Telemetry + Frame Ingestion & Context Logging:** Correlate each video frame with drone telemetry (timestamp, zone/location, altitude) and log recognized objects and events with cross-frame memory (e.g., *"Blue Ford F150 spotted at garage, 12:00"* and *"entered twice today"*).
  2. **Real-Time Alerting & Recommendations:** Evaluate security rules (e.g., midnight perimeter activity, loitering across consecutive frames, repeat unknown vehicles) and raise prioritized alerts with actionable recommendations (e.g., *"Person loitering at main gate, 00:01"*).
  3. **Frame-by-Frame Indexing & Q&A:** Store every processed frame in a queryable index (filterable by time, location, or object such as *"show all truck events"*), generate a one-sentence patrol summary, and answer follow-up questions.

---

## 2. Simple Architecture

Keep the stack minimal: **Python + SQLite + Streamlit** (single codebase, easy to test with `pytest`, and 1-click deployable to Streamlit Community Cloud for the required live link).

```
Simulated Input (JSON / UI editor)
  │  Frame description (or image) + Telemetry (time, location, altitude)
  ▼
[1. Frame Analyzer & Context Tracker]
  │  Extracts objects, actions, and maintains running state
  │  (e.g., vehicle appearance counts, consecutive loitering frames)
  │  Uses LLM (optional/configurable) with deterministic fallback
  ▼
[2. Alert Rule Engine]
  │  Evaluates time-of-day, loitering dwell, and repeat-entry rules
  │  Generates alert severity + recommended action
  ▼
[3. SQLite Frame Index]
  │  Stores frame_id, timestamp, location, altitude, description,
  │  objects, event_log, alert_flag, alert_message
  ▼
[4. Streamlit Dashboard]
  ├─ Live / Simulated Patrol Runner (+ custom frame injector for testing)
  ├─ One-Sentence AI Summary & Follow-up Q&A ("What objects were in the video?")
  ├─ Alerts Panel (severity, rule triggered, recommendation)
  ├─ Activity Logs
  └─ Searchable Frame Index (query by object, location, or time range)
```

### Design Choices (Simple & Reliable)
- **Simulated Frames + Optional LLM:** Primary mode uses structured text frame descriptions + telemetry (as suggested in the brief) with a lightweight parser + optional LLM (e.g., Gemini/OpenAI via env var) for rich descriptions, one-sentence summaries, and Q&A. A deterministic fallback ensures the deployed app always works even without API quotas.
- **SQLite for Indexing:** Zero-setup, persistent, and supports exact SQL queries by timestamp, zone, and object tags (`LIKE` / JSON or normalized tags) without needing a heavy vector database.
- **Cross-Frame Context:** A lightweight `PatrolContext` state object tracks object counts (`{"blue Ford F150": 2}`), consecutive presence at a zone (loitering detection), and full timeline history so the agent reasons across the whole patrol rather than single isolated frames.

---

## 3. Project Structure

```text
flytbase_Agentic_AI_Engineer/
├── PLAN.md
├── README.md                  # Setup, usage, and deployment instructions
├── requirements.txt           # streamlit, pytest, python-dotenv, google-genai (optional)
├── data/
│   └── sample_patrol.json     # Realistic 24h simulated patrol (normal + edge/alert cases)
├── src/
│   ├── __init__.py
│   ├── models.py              # Dataclasses: Telemetry, FrameInput, IndexedFrame, Alert
│   ├── analyzer.py            # Object/event extraction + cross-frame PatrolContext
│   ├── rules.py               # Security & safety alert rules + recommendations
│   ├── indexer.py             # SQLite frame-by-frame index (insert, query by time/object)
│   ├── agent.py               # Orchestrator: process_patrol(), summarize(), answer_question()
│   └── llm.py                 # Optional LLM wrapper with deterministic fallback
├── app.py                     # Streamlit dashboard (UI for logs, alerts, index, summary, Q&A)
└── tests/
    └── test_agent.py          # Pytest suite for logging, alerts, context, indexing, and Q&A
```

---

## 4. Implementation Steps

1. **Data & Models (`data/sample_patrol.json`, `src/models.py`)**
   - Define clean data models for `Telemetry`, `FrameInput`, `IndexedFrame`, and `Alert`.
   - Create a realistic sample patrol dataset covering:
     - Daytime deliveries / normal activity (e.g., *"Blue Ford F150 at garage, 12:00"* and a second entry at *15:30*).
     - Nighttime anomaly (e.g., *"Person near main gate, 00:01"* lingering across consecutive frames -> triggers loitering + after-hours alert).
     - Safety/operational check (e.g., low drone battery or restricted zone entry).

2. **Core Agent Pipeline (`src/analyzer.py`, `src/rules.py`, `src/indexer.py`, `src/agent.py`)**
   - **Analyzer:** Extract objects (vehicles, people, packages) and update `PatrolContext` (visit counts, dwell duration per zone).
   - **Rules Engine:** Define clear rules:
     - `after_hours_person`: Person detected between `22:00` and `05:00` at perimeter/gate.
     - `loitering`: Same subject type at the same location for `>= 2` consecutive frames.
     - `repeat_vehicle`: Same vehicle spotted `> 1` time in a patrol window (informational/attention log).
     - `low_battery_safety`: Telemetry battery `< 20%` -> recommend return-to-dock.
   - **SQLite Indexer:** Create `frames` table with indexes on `timestamp` and `location`; implement `query_frames(object_query, start_time, end_time, location)`.
   - **Summary & Q&A (`src/llm.py` + `src/agent.py`):** Generate a one-sentence summary and answer follow-up questions grounded in the indexed frames and context.

3. **Dashboard UI (`app.py`)**
   - Build a clean, readable Streamlit dashboard:
     - **Controls:** Run default patrol, upload/edit custom JSON, or add a single live frame + telemetry event dynamically.
     - **Top Metrics & Summary:** Total frames, alerts raised, unique objects, and the one-sentence AI patrol summary.
     - **Tabs / Sections:**
       1. **Alerts & Recommendations** (highlighted cards with severity, rule, and recommended action).
       2. **Activity Logs** (formatted chronological logs like `"Blue Ford F150 spotted at garage, 12:00."`).
       3. **Frame Index Search** (filter by object keyword e.g. `"truck"`, location, or time range).
       4. **Ask the Agent** (follow-up Q&A chat input).

4. **Testing (`tests/test_agent.py`)**
   - Write focused `pytest` tests verifying:
     - Truck spotted & logged with correct location/timestamp.
     - Repeat vehicle appearance tracked in cross-frame context (*"entered twice"*).
     - Midnight / loitering person triggers expected security alert and recommendation.
     - Frame index queries work by object (`"truck"`) and by time window.
     - One-sentence summary and follow-up Q&A return accurate, grounded answers.

5. **Deployment & Submission Deliverables**
   - **Deploy live app:** Push to GitHub and deploy on Streamlit Community Cloud (or Hugging Face Spaces / Render) to get a public **Deployed link**.
   - **Write Report (`REPORT.md` -> export to PDF / Google Doc):** Cover approach & architecture diagram, assumptions, tool choices, testing (including dynamic inputs & emergency scenarios), sample results, specific AI tool usage, scalability thoughts (e.g., moving from SQLite + text frames to Kafka/Redis + VLM + vector/hybrid DB), and next steps.
   - **Record Video Walkthrough (5–8 min, with voiceover):**
     - ~80% live demo of the deployed app (running patrol, dynamic input, alerts, index search, summary, Q&A, scalability).
     - ~20% engineering process (initial thinking, prompts, IDE/terminal workflow, and testing).
