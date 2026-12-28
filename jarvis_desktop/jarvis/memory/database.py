"""Thread-safe SQLite database for conversations, memories, preferences, plans, and audit logs."""

from __future__ import annotations

import json
import sqlite3
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class JarvisDatabase:
    """SQLite persistence layer using WAL mode and strictly parameterized queries."""

    def __init__(self, db_path: Path) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._conn = sqlite3.connect(
            str(self.db_path),
            check_same_thread=False,
            timeout=15.0,
        )
        self._conn.row_factory = sqlite3.Row
        self._initialize_schema()

    def _initialize_schema(self) -> None:
        with self._lock:
            cur = self._conn.cursor()
            cur.execute("PRAGMA journal_mode=WAL;")
            cur.execute("PRAGMA foreign_keys=ON;")
            cur.executescript(
                """
                CREATE TABLE IF NOT EXISTS conversations (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    title TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS messages (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    conversation_id INTEGER NOT NULL,
                    role TEXT NOT NULL,
                    content TEXT NOT NULL,
                    metadata_json TEXT NOT NULL DEFAULT '{}',
                    created_at TEXT NOT NULL,
                    FOREIGN KEY (conversation_id) REFERENCES conversations(id) ON DELETE CASCADE
                );

                CREATE TABLE IF NOT EXISTS memories (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    category TEXT NOT NULL DEFAULT 'general',
                    content TEXT NOT NULL,
                    tags TEXT NOT NULL DEFAULT '',
                    importance INTEGER NOT NULL DEFAULT 1,
                    pinned INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS preferences (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS task_plans (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    conversation_id INTEGER,
                    goal TEXT NOT NULL,
                    steps_json TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'pending',
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    FOREIGN KEY (conversation_id) REFERENCES conversations(id) ON DELETE SET NULL
                );

                CREATE TABLE IF NOT EXISTS automation_logs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    tool_name TEXT NOT NULL,
                    risk_level TEXT NOT NULL,
                    status TEXT NOT NULL,
                    arguments_json TEXT NOT NULL DEFAULT '{}',
                    output_preview TEXT NOT NULL DEFAULT '',
                    duration_ms INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL
                );

                CREATE INDEX IF NOT EXISTS idx_messages_conversation ON messages(conversation_id, id);
                CREATE INDEX IF NOT EXISTS idx_memories_category ON memories(category);
                CREATE INDEX IF NOT EXISTS idx_logs_created ON automation_logs(created_at DESC);
                """
            )
            self._conn.commit()

    def close(self) -> None:
        with self._lock:
            self._conn.close()

    # Conversations & Messages
    def create_conversation(self, title: str = "New Conversation") -> int:
        now = utc_now_iso()
        with self._lock:
            cur = self._conn.execute(
                "INSERT INTO conversations (title, created_at, updated_at) VALUES (?, ?, ?)",
                (title.strip() or "New Conversation", now, now),
            )
            self._conn.commit()
            return int(cur.lastrowid)

    def rename_conversation(self, conversation_id: int, title: str) -> None:
        with self._lock:
            self._conn.execute(
                "UPDATE conversations SET title = ?, updated_at = ? WHERE id = ?",
                (title.strip() or "Untitled", utc_now_iso(), conversation_id),
            )
            self._conn.commit()

    def delete_conversation(self, conversation_id: int) -> None:
        with self._lock:
            self._conn.execute("DELETE FROM conversations WHERE id = ?", (conversation_id,))
            self._conn.commit()

    def list_conversations(self, search: str = "", limit: int = 100) -> list[dict[str, Any]]:
        with self._lock:
            if search.strip():
                like = f"%{search.strip()}%"
                rows = self._conn.execute(
                    """
                    SELECT DISTINCT c.id, c.title, c.created_at, c.updated_at,
                           (SELECT COUNT(*) FROM messages m WHERE m.conversation_id = c.id) AS message_count
                    FROM conversations c
                    LEFT JOIN messages m ON m.conversation_id = c.id
                    WHERE c.title LIKE ? OR m.content LIKE ?
                    ORDER BY c.updated_at DESC
                    LIMIT ?
                    """,
                    (like, like, limit),
                ).fetchall()
            else:
                rows = self._conn.execute(
                    """
                    SELECT c.id, c.title, c.created_at, c.updated_at,
                           (SELECT COUNT(*) FROM messages m WHERE m.conversation_id = c.id) AS message_count
                    FROM conversations c
                    ORDER BY c.updated_at DESC
                    LIMIT ?
                    """,
                    (limit,),
                ).fetchall()
            return [dict(row) for row in rows]

    def add_message(
        self,
        conversation_id: int,
        role: str,
        content: str,
        metadata: dict[str, Any] | None = None,
    ) -> int:
        now = utc_now_iso()
        meta_json = json.dumps(metadata or {}, ensure_ascii=False)
        with self._lock:
            cur = self._conn.execute(
                "INSERT INTO messages (conversation_id, role, content, metadata_json, created_at) "
                "VALUES (?, ?, ?, ?, ?)",
                (conversation_id, role, content, meta_json, now),
            )
            self._conn.execute(
                "UPDATE conversations SET updated_at = ? WHERE id = ?",
                (now, conversation_id),
            )
            self._conn.commit()
            return int(cur.lastrowid)

    def get_messages(self, conversation_id: int, limit: int = 200) -> list[dict[str, Any]]:
        with self._lock:
            rows = self._conn.execute(
                """
                SELECT id, conversation_id, role, content, metadata_json, created_at
                FROM messages
                WHERE conversation_id = ?
                ORDER BY id ASC
                LIMIT ?
                """,
                (conversation_id, limit),
            ).fetchall()
            result = []
            for row in rows:
                item = dict(row)
                try:
                    item["metadata"] = json.loads(item.pop("metadata_json") or "{}")
                except json.JSONDecodeError:
                    item["metadata"] = {}
                result.append(item)
            return result

    def search_messages(self, query: str, limit: int = 20) -> list[dict[str, Any]]:
        if not query.strip():
            return []
        like = f"%{query.strip()}%"
        with self._lock:
            rows = self._conn.execute(
                """
                SELECT m.id, m.conversation_id, c.title AS conversation_title, m.role, m.content, m.created_at
                FROM messages m
                JOIN conversations c ON c.id = m.conversation_id
                WHERE m.content LIKE ?
                ORDER BY m.id DESC
                LIMIT ?
                """,
                (like, limit),
            ).fetchall()
            return [dict(row) for row in rows]

    # Long-Term Memories
    def add_memory(
        self,
        content: str,
        category: str = "general",
        tags: str = "",
        importance: int = 2,
        pinned: bool = False,
    ) -> int:
        now = utc_now_iso()
        with self._lock:
            cur = self._conn.execute(
                """
                INSERT INTO memories (category, content, tags, importance, pinned, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (category.strip() or "general", content.strip(), tags.strip(), max(1, min(5, importance)), int(pinned), now, now),
            )
            self._conn.commit()
            return int(cur.lastrowid)

    def update_memory(
        self,
        memory_id: int,
        content: str | None = None,
        category: str | None = None,
        tags: str | None = None,
        importance: int | None = None,
        pinned: bool | None = None,
    ) -> None:
        fields: list[str] = []
        values: list[Any] = []
        if content is not None:
            fields.append("content = ?")
            values.append(content.strip())
        if category is not None:
            fields.append("category = ?")
            values.append(category.strip() or "general")
        if tags is not None:
            fields.append("tags = ?")
            values.append(tags.strip())
        if importance is not None:
            fields.append("importance = ?")
            values.append(max(1, min(5, importance)))
        if pinned is not None:
            fields.append("pinned = ?")
            values.append(int(pinned))
        if not fields:
            return
        fields.append("updated_at = ?")
        values.append(utc_now_iso())
        values.append(memory_id)
        with self._lock:
            self._conn.execute(f"UPDATE memories SET {', '.join(fields)} WHERE id = ?", tuple(values))
            self._conn.commit()

    def delete_memory(self, memory_id: int) -> None:
        with self._lock:
            self._conn.execute("DELETE FROM memories WHERE id = ?", (memory_id,))
            self._conn.commit()

    def list_memories(self, search: str = "", category: str = "", limit: int = 200) -> list[dict[str, Any]]:
        clauses: list[str] = []
        params: list[Any] = []
        if search.strip():
            clauses.append("(content LIKE ? OR tags LIKE ?)")
            like = f"%{search.strip()}%"
            params.extend([like, like])
        if category.strip() and category.strip().lower() != "all":
            clauses.append("category = ?")
            params.append(category.strip())
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        params.append(limit)
        with self._lock:
            rows = self._conn.execute(
                f"""
                SELECT id, category, content, tags, importance, pinned, created_at, updated_at
                FROM memories
                {where}
                ORDER BY pinned DESC, importance DESC, updated_at DESC
                LIMIT ?
                """,
                tuple(params),
            ).fetchall()
            return [dict(row) for row in rows]

    # Preferences
    def set_preference(self, key: str, value: str) -> None:
        with self._lock:
            self._conn.execute(
                """
                INSERT INTO preferences (key, value, updated_at)
                VALUES (?, ?, ?)
                ON CONFLICT(key) DO UPDATE SET value = excluded.value, updated_at = excluded.updated_at
                """,
                (key.strip(), str(value), utc_now_iso()),
            )
            self._conn.commit()

    def get_preference(self, key: str, default: str = "") -> str:
        with self._lock:
            row = self._conn.execute("SELECT value FROM preferences WHERE key = ?", (key,)).fetchone()
            return str(row["value"]) if row else default

    def list_preferences(self) -> dict[str, str]:
        with self._lock:
            rows = self._conn.execute("SELECT key, value FROM preferences ORDER BY key ASC").fetchall()
            return {str(row["key"]): str(row["value"]) for row in rows}

    def delete_preference(self, key: str) -> None:
        with self._lock:
            self._conn.execute("DELETE FROM preferences WHERE key = ?", (key,))
            self._conn.commit()

    # Task Plans
    def save_task_plan(
        self,
        goal: str,
        steps: list[dict[str, Any]],
        conversation_id: int | None = None,
        status: str = "active",
    ) -> int:
        now = utc_now_iso()
        with self._lock:
            cur = self._conn.execute(
                """
                INSERT INTO task_plans (conversation_id, goal, steps_json, status, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (conversation_id, goal, json.dumps(steps, ensure_ascii=False), status, now, now),
            )
            self._conn.commit()
            return int(cur.lastrowid)

    def update_task_plan(self, plan_id: int, steps: list[dict[str, Any]], status: str) -> None:
        with self._lock:
            self._conn.execute(
                "UPDATE task_plans SET steps_json = ?, status = ?, updated_at = ? WHERE id = ?",
                (json.dumps(steps, ensure_ascii=False), status, utc_now_iso(), plan_id),
            )
            self._conn.commit()

    def list_task_plans(self, limit: int = 25) -> list[dict[str, Any]]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT id, conversation_id, goal, steps_json, status, created_at, updated_at "
                "FROM task_plans ORDER BY updated_at DESC LIMIT ?",
                (limit,),
            ).fetchall()
            plans = []
            for row in rows:
                item = dict(row)
                try:
                    item["steps"] = json.loads(item.pop("steps_json") or "[]")
                except json.JSONDecodeError:
                    item["steps"] = []
                plans.append(item)
            return plans

    # Automation Audit Logs
    def log_automation(
        self,
        tool_name: str,
        risk_level: str,
        status: str,
        arguments: dict[str, Any],
        output_preview: str,
        duration_ms: int,
    ) -> int:
        with self._lock:
            cur = self._conn.execute(
                """
                INSERT INTO automation_logs
                (tool_name, risk_level, status, arguments_json, output_preview, duration_ms, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    tool_name,
                    risk_level,
                    status,
                    json.dumps(arguments, ensure_ascii=False)[:2000],
                    (output_preview or "")[:4000],
                    max(0, int(duration_ms)),
                    utc_now_iso(),
                ),
            )
            self._conn.commit()
            return int(cur.lastrowid)

    def list_automation_logs(self, status: str = "", search: str = "", limit: int = 250) -> list[dict[str, Any]]:
        clauses: list[str] = []
        params: list[Any] = []
        if status.strip() and status.strip().lower() != "all":
            clauses.append("status = ?")
            params.append(status.strip().lower())
        if search.strip():
            like = f"%{search.strip()}%"
            clauses.append("(tool_name LIKE ? OR output_preview LIKE ? OR arguments_json LIKE ?)")
            params.extend([like, like, like])
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        params.append(limit)
        with self._lock:
            rows = self._conn.execute(
                f"""
                SELECT id, tool_name, risk_level, status, arguments_json, output_preview, duration_ms, created_at
                FROM automation_logs
                {where}
                ORDER BY id DESC
                LIMIT ?
                """,
                tuple(params),
            ).fetchall()
            result = []
            for row in rows:
                item = dict(row)
                try:
                    item["arguments"] = json.loads(item.pop("arguments_json") or "{}")
                except json.JSONDecodeError:
                    item["arguments"] = {}
                result.append(item)
            return result
