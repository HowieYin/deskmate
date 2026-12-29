"""Thread-safe SQLite storage for DeskMate events, todos, and semantic metrics."""

from __future__ import annotations

import json
import os
import sqlite3
import threading
import time
from typing import Any


METRIC_KEYS = (
    "focus_checks",
    "false_alarms_avoided",
    "hydration_count",
    "posture_fixes",
    "distractions_caught",
    "ocr_todos_added",
)


class DeskMateStore:
    def __init__(self, db_path: str) -> None:
        self.db_path = db_path
        if db_path != ":memory:":
            parent = os.path.dirname(os.path.abspath(db_path))
            if parent:
                os.makedirs(parent, exist_ok=True)
        self._lock = threading.Lock()
        self._conn = sqlite3.connect(db_path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._init_schema()

    def _init_schema(self) -> None:
        with self._lock:
            cur = self._conn.cursor()
            cur.executescript(
                """
                CREATE TABLE IF NOT EXISTS events (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    timestamp REAL NOT NULL,
                    source TEXT NOT NULL,
                    event_type TEXT NOT NULL,
                    model_used TEXT NOT NULL DEFAULT '',
                    payload_json TEXT NOT NULL DEFAULT '{}',
                    action_taken TEXT NOT NULL DEFAULT ''
                );

                CREATE TABLE IF NOT EXISTS todos (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    content TEXT NOT NULL,
                    source TEXT NOT NULL DEFAULT 'ocr',
                    status TEXT NOT NULL DEFAULT 'pending',
                    created_at REAL NOT NULL
                );

                CREATE TABLE IF NOT EXISTS metrics (
                    key TEXT PRIMARY KEY,
                    value INTEGER NOT NULL DEFAULT 0
                );
                """
            )
            for key in METRIC_KEYS:
                cur.execute("INSERT OR IGNORE INTO metrics (key, value) VALUES (?, 0)", (key,))
            self._conn.commit()

    def log_event(
        self,
        source: str,
        event_type: str,
        model_used: str = "",
        payload: dict[str, Any] | None = None,
        action_taken: str = "",
    ) -> int:
        with self._lock:
            cur = self._conn.cursor()
            cur.execute(
                """
                INSERT INTO events (timestamp, source, event_type, model_used, payload_json, action_taken)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    time.time(),
                    source,
                    event_type,
                    model_used,
                    json.dumps(payload or {}, ensure_ascii=False),
                    action_taken,
                ),
            )
            self._conn.commit()
            return int(cur.lastrowid)

    def get_recent_events(self, limit: int = 20) -> list[dict[str, Any]]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM events ORDER BY id DESC LIMIT ?", (limit,)
            ).fetchall()
        result: list[dict[str, Any]] = []
        for row in rows:
            try:
                payload = json.loads(row["payload_json"])
            except Exception:
                payload = {}
            result.append(
                {
                    "id": row["id"],
                    "timestamp": row["timestamp"],
                    "source": row["source"],
                    "event_type": row["event_type"],
                    "model_used": row["model_used"],
                    "payload": payload,
                    "action_taken": row["action_taken"],
                }
            )
        return result

    def add_todo(self, content: str, source: str = "ocr") -> dict[str, Any]:
        cleaned = content.strip()
        if not cleaned:
            raise ValueError("Todo content cannot be empty")
        now = time.time()
        with self._lock:
            cur = self._conn.cursor()
            cur.execute(
                "INSERT INTO todos (content, source, status, created_at) VALUES (?, ?, 'pending', ?)",
                (cleaned, source, now),
            )
            self._conn.commit()
            todo_id = int(cur.lastrowid)
        return {
            "id": todo_id,
            "content": cleaned,
            "source": source,
            "status": "pending",
            "created_at": now,
        }

    def list_todos(self) -> list[dict[str, Any]]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM todos ORDER BY CASE status WHEN 'pending' THEN 0 ELSE 1 END, id DESC"
            ).fetchall()
        return [dict(row) for row in rows]

    def toggle_todo(self, todo_id: int) -> dict[str, Any] | None:
        with self._lock:
            row = self._conn.execute("SELECT * FROM todos WHERE id = ?", (todo_id,)).fetchone()
            if not row:
                return None
            new_status = "done" if row["status"] == "pending" else "pending"
            self._conn.execute("UPDATE todos SET status = ? WHERE id = ?", (new_status, todo_id))
            self._conn.commit()
            updated = dict(row)
            updated["status"] = new_status
            return updated

    def increment_metric(self, key: str, delta: int = 1) -> int:
        if key not in METRIC_KEYS:
            raise ValueError(f"Unknown metric key: {key}")
        with self._lock:
            self._conn.execute(
                "INSERT INTO metrics (key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value = value + ?",
                (key, delta, delta),
            )
            self._conn.commit()
            row = self._conn.execute("SELECT value FROM metrics WHERE key = ?", (key,)).fetchone()
            return int(row["value"]) if row else 0

    def get_metrics(self) -> dict[str, int]:
        with self._lock:
            rows = self._conn.execute("SELECT key, value FROM metrics").fetchall()
        metrics = {k: 0 for k in METRIC_KEYS}
        for row in rows:
            metrics[row["key"]] = int(row["value"])
        return metrics

    def reset_all(self) -> None:
        with self._lock:
            cur = self._conn.cursor()
            cur.execute("DELETE FROM events")
            cur.execute("DELETE FROM todos")
            for key in METRIC_KEYS:
                cur.execute("INSERT OR REPLACE INTO metrics (key, value) VALUES (?, 0)", (key,))
            self._conn.commit()

    def close(self) -> None:
        with self._lock:
            self._conn.close()
