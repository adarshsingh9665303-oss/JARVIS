"""SQLite memory: conversation history + long-term facts."""
from __future__ import annotations

import sqlite3
import threading
import time
import uuid
from pathlib import Path


class Memory:
    def __init__(self, db_path):
        if str(db_path) != ":memory:":
            Path(db_path).parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._conn = sqlite3.connect(str(db_path), check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        with self._lock:
            self._conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS messages(
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    session_id TEXT NOT NULL,
                    role TEXT NOT NULL,
                    content TEXT NOT NULL,
                    ts REAL NOT NULL);
                CREATE INDEX IF NOT EXISTS idx_msg_session ON messages(session_id, id);
                CREATE TABLE IF NOT EXISTS facts(
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    text TEXT NOT NULL UNIQUE,
                    ts REAL NOT NULL);
                """
            )
            self._conn.commit()

    def new_session(self) -> str:
        return uuid.uuid4().hex[:12]

    def add_message(self, session_id: str, role: str, content: str) -> None:
        with self._lock:
            self._conn.execute(
                "INSERT INTO messages(session_id, role, content, ts) VALUES (?,?,?,?)",
                (session_id, role, content, time.time()),
            )
            self._conn.commit()

    def recent_messages(self, session_id: str, limit: int = 20) -> list[dict]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT role, content FROM messages WHERE session_id=? ORDER BY id DESC LIMIT ?",
                (session_id, limit),
            ).fetchall()
        return [{"role": r["role"], "content": r["content"]} for r in reversed(rows)]

    def clear_session(self, session_id: str) -> None:
        with self._lock:
            self._conn.execute("DELETE FROM messages WHERE session_id=?", (session_id,))
            self._conn.commit()

    def add_fact(self, text: str) -> bool:
        """Returns False if the fact already exists."""
        try:
            with self._lock:
                self._conn.execute("INSERT INTO facts(text, ts) VALUES (?,?)", (text.strip(), time.time()))
                self._conn.commit()
            return True
        except sqlite3.IntegrityError:
            return False

    def all_facts(self) -> list[str]:
        with self._lock:
            rows = self._conn.execute("SELECT text FROM facts ORDER BY id").fetchall()
        return [r["text"] for r in rows]

    def forget_all_facts(self) -> None:
        with self._lock:
            self._conn.execute("DELETE FROM facts")
            self._conn.commit()

    def close(self) -> None:
        with self._lock:
            self._conn.close()
