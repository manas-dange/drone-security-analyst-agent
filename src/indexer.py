from __future__ import annotations

import json
import sqlite3
from typing import List, Optional

from src.models import IndexedFrame


class FrameIndexer:
    """SQLite-backed frame-by-frame index queryable by object, location, and time."""

    def __init__(self, db_path: str = ":memory:") -> None:
        self.db_path = db_path
        self.conn = sqlite3.connect(db_path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self._init_schema()

    def _init_schema(self) -> None:
        with self.conn:
            self.conn.execute(
                """
                CREATE TABLE IF NOT EXISTS frames (
                    frame_id INTEGER PRIMARY KEY,
                    timestamp TEXT NOT NULL,
                    location TEXT NOT NULL,
                    altitude_m REAL NOT NULL,
                    battery_pct INTEGER NOT NULL,
                    description TEXT NOT NULL,
                    objects_json TEXT NOT NULL,
                    event_log TEXT NOT NULL,
                    alert_flag INTEGER NOT NULL,
                    alert_messages_json TEXT NOT NULL
                )
                """
            )
            self.conn.execute("CREATE INDEX IF NOT EXISTS idx_frames_ts ON frames(timestamp)")
            self.conn.execute("CREATE INDEX IF NOT EXISTS idx_frames_loc ON frames(location)")

    def clear(self) -> None:
        with self.conn:
            self.conn.execute("DELETE FROM frames")

    def add_frame(self, frame: IndexedFrame) -> None:
        with self.conn:
            self.conn.execute(
                """
                INSERT OR REPLACE INTO frames (
                    frame_id, timestamp, location, altitude_m, battery_pct,
                    description, objects_json, event_log, alert_flag, alert_messages_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    frame.frame_id,
                    frame.timestamp,
                    frame.location,
                    frame.altitude_m,
                    frame.battery_pct,
                    frame.description,
                    json.dumps(frame.objects),
                    frame.event_log,
                    1 if frame.alert_flag else 0,
                    json.dumps(frame.alert_messages),
                ),
            )

    def query_frames(
        self,
        object_query: Optional[str] = None,
        location: Optional[str] = None,
        start_time: Optional[str] = None,
        end_time: Optional[str] = None,
        alerts_only: bool = False,
    ) -> List[IndexedFrame]:
        clauses: List[str] = []
        params: List[object] = []

        if object_query and object_query.strip():
            q = f"%{object_query.strip().lower()}%"
            clauses.append("(LOWER(objects_json) LIKE ? OR LOWER(description) LIKE ?)")
            params.extend([q, q])

        if location and location.strip() and location.strip().lower() != "all":
            clauses.append("LOWER(location) LIKE ?")
            params.append(f"%{location.strip().lower()}%")

        if start_time and end_time:
            s, e = start_time.strip(), end_time.strip()
            if s <= e:
                clauses.append("timestamp >= ? AND timestamp <= ?")
                params.extend([s, e])
            else:
                # Overnight window e.g. 22:00 to 05:00
                clauses.append("(timestamp >= ? OR timestamp <= ?)")
                params.extend([s, e])
        elif start_time:
            clauses.append("timestamp >= ?")
            params.append(start_time.strip())
        elif end_time:
            clauses.append("timestamp <= ?")
            params.append(end_time.strip())

        if alerts_only:
            clauses.append("alert_flag = 1")

        where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        sql = f"SELECT * FROM frames {where_sql} ORDER BY frame_id ASC"
        rows = self.conn.execute(sql, params).fetchall()
        return [self._row_to_frame(r) for r in rows]

    @staticmethod
    def _row_to_frame(row: sqlite3.Row) -> IndexedFrame:
        return IndexedFrame(
            frame_id=row["frame_id"],
            timestamp=row["timestamp"],
            location=row["location"],
            altitude_m=row["altitude_m"],
            battery_pct=row["battery_pct"],
            description=row["description"],
            objects=json.loads(row["objects_json"]),
            event_log=row["event_log"],
            alert_flag=bool(row["alert_flag"]),
            alert_messages=json.loads(row["alert_messages_json"]),
        )

    def close(self) -> None:
        self.conn.close()
