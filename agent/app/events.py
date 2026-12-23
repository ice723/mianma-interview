"""运行事件落盘。SSE 队列放 SQLite，刷新页面或进程重启后仍能回放。"""

from __future__ import annotations

import json
import sqlite3
import threading
from pathlib import Path
from typing import Any, Dict, List

from app.config import settings

_lock = threading.Lock()


def _conn() -> sqlite3.Connection:
    path = Path(settings.event_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path, check_same_thread=False)
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS run_event (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            run_id TEXT NOT NULL,
            event TEXT NOT NULL,
            data TEXT NOT NULL
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS run_meta (
            run_id TEXT PRIMARY KEY,
            payload TEXT NOT NULL
        )
        """
    )
    return conn


def save_meta(run_id: str, payload: Dict[str, Any]) -> None:
    with _lock:
        conn = _conn()
        try:
            conn.execute(
                "INSERT OR REPLACE INTO run_meta(run_id, payload) VALUES (?,?)",
                (run_id, json.dumps(payload, ensure_ascii=False)),
            )
            conn.commit()
        finally:
            conn.close()


def load_meta(run_id: str) -> Dict[str, Any] | None:
    with _lock:
        conn = _conn()
        try:
            row = conn.execute("SELECT payload FROM run_meta WHERE run_id=?", (run_id,)).fetchone()
            return json.loads(row[0]) if row else None
        finally:
            conn.close()


def append_event(run_id: str, event: str, data: Dict[str, Any]) -> int:
    with _lock:
        conn = _conn()
        try:
            cur = conn.execute(
                "INSERT INTO run_event(run_id, event, data) VALUES (?,?,?)",
                (run_id, event, json.dumps(data, ensure_ascii=False)),
            )
            conn.commit()
            return int(cur.lastrowid)
        finally:
            conn.close()


def list_events(run_id: str, after_id: int = 0) -> List[Dict[str, Any]]:
    with _lock:
        conn = _conn()
        try:
            rows = conn.execute(
                "SELECT id, event, data FROM run_event WHERE run_id=? AND id>? ORDER BY id",
                (run_id, after_id),
            ).fetchall()
            return [{"id": r[0], "event": r[1], "data": json.loads(r[2])} for r in rows]
        finally:
            conn.close()
