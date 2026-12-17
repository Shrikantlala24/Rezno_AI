"""Artifacts: full tool results (paper tables, graphs) kept server-side by thread.

The model only ever sees short rows and an artifact id. The full data lives here, in a
small SQLite file, and is streamed to the browser so the UI can open it in the drawer.
"""

import json
import os
import sqlite3
import threading
import time
import uuid
from typing import Any

DATA_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")
DB_PATH = os.environ.get("REZNO_DB", os.path.join(DATA_DIR, "rezno.db"))

_lock = threading.Lock()
_conn: sqlite3.Connection | None = None


def connection() -> sqlite3.Connection:
    """One shared connection (also used by the LangGraph checkpointer)."""
    global _conn
    if _conn is None:
        os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
        _conn = sqlite3.connect(DB_PATH, check_same_thread=False)
        _conn.execute(
            "CREATE TABLE IF NOT EXISTS artifacts ("
            "id TEXT PRIMARY KEY, thread_id TEXT NOT NULL, kind TEXT NOT NULL, "
            "data TEXT NOT NULL, created REAL NOT NULL)"
        )
        _conn.execute("CREATE INDEX IF NOT EXISTS artifacts_thread ON artifacts(thread_id)")
        _conn.commit()
    return _conn


def new_id(kind: str = "art") -> str:
    return f"{kind}_{uuid.uuid4().hex[:8]}"


def save(thread_id: str, artifact: dict[str, Any]) -> None:
    with _lock:
        connection().execute(
            "INSERT INTO artifacts (id, thread_id, kind, data, created) VALUES (?,?,?,?,?) "
            "ON CONFLICT(id) DO UPDATE SET data=excluded.data",
            (artifact["id"], thread_id, artifact["kind"], json.dumps(artifact), time.time()),
        )
        connection().commit()


def get(artifact_id: str) -> dict[str, Any] | None:
    with _lock:
        row = connection().execute("SELECT data FROM artifacts WHERE id=?", (artifact_id,)).fetchone()
    return json.loads(row[0]) if row else None


def for_thread(thread_id: str) -> list[dict[str, Any]]:
    with _lock:
        rows = connection().execute(
            "SELECT data FROM artifacts WHERE thread_id=? ORDER BY created", (thread_id,)
        ).fetchall()
    return [json.loads(r[0]) for r in rows]


def latest_table(thread_id: str) -> dict[str, Any] | None:
    tables = [a for a in for_thread(thread_id) if a["kind"] == "paper_table"]
    return tables[-1] if tables else None
