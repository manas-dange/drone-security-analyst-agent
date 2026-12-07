# Drone Security Analyst Agent

A lightweight prototype of an autonomous **Drone Security Analyst Agent** that processes simulated drone telemetry and video frame descriptions, tracks cross-frame context, raises rule-based security and safety alerts, indexes every frame in SQLite, and exposes an interactive Streamlit dashboard.

## Features
- **Simulated Telemetry & Frame Ingestion:** Processes time-ordered frame descriptions paired with drone telemetry (timestamp, zone, altitude, battery) and supports live frame injection in the UI.
- **Cross-Frame Context Tracking:** Recognizes repeat appearances (e.g., *"Blue Ford F150 entered twice today"*) and consecutive-frame loitering at a zone.
- **Rule-Based Alerting & Recommendations:** Flags after-hours perimeter activity, loitering, repeat vehicles, and low drone battery with actionable recommendations.
- **Frame-by-Frame SQLite Index:** Queryable by object keyword (e.g. `"truck"`), location, time window (including overnight windows), and alert status.
- **One-Sentence Summary & Follow-Up Q&A:** Works out-of-the-box with a deterministic engine and upgrades automatically when `GEMINI_API_KEY` is configured.

## Quick Start

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

# Run tests
pytest

# Launch dashboard
streamlit run app.py
```

Optional: set `GEMINI_API_KEY` in `.env` or environment variables to enable Gemini-powered summaries and Q&A.
