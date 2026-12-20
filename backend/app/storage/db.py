"""SQLite persistence (stdlib sqlite3). One short-lived connection per operation."""
from __future__ import annotations

import json
import sqlite3
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Iterator

SCHEMA = """
CREATE TABLE IF NOT EXISTS sessions (
    id TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS messages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id TEXT NOT NULL REFERENCES sessions(id),
    role TEXT NOT NULL CHECK (role IN ('user','assistant')),
    content TEXT NOT NULL,
    tool_activity TEXT NOT NULL DEFAULT '[]',
    request_id TEXT,
    local_only INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_messages_session ON messages(session_id, id);
CREATE TABLE IF NOT EXISTS usage_records (
    request_id TEXT PRIMARY KEY,
    session_id TEXT,
    model TEXT NOT NULL,
    input_tokens INTEGER,
    output_tokens INTEGER,
    total_tokens INTEGER,
    latency_ms INTEGER NOT NULL,
    status TEXT NOT NULL,
    error_code TEXT,
    tool_call_count INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS app_settings (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
"""


def now_iso(*, timespec: str = "seconds") -> str:
    return datetime.now(timezone.utc).isoformat(timespec=timespec)


def new_id() -> str:
    return uuid.uuid4().hex


def _title_from(text: str) -> str:
    return " ".join(text.split())[:60] or "New conversation"


class Storage:
    def __init__(self, path: Path | str):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self._conn() as c:
            c.executescript(SCHEMA)
            if "local_only" not in {r["name"] for r in c.execute("PRAGMA table_info(messages)")}:
                c.execute("ALTER TABLE messages ADD COLUMN local_only INTEGER NOT NULL DEFAULT 0")
            columns = {r["name"] for r in c.execute("PRAGMA table_info(messages)")}
            if "document_provenance" not in columns:
                c.execute("ALTER TABLE messages ADD COLUMN document_provenance TEXT NOT NULL DEFAULT '[]'")
            if "provenance_checked" not in columns:
                c.execute("ALTER TABLE messages ADD COLUMN provenance_checked INTEGER NOT NULL DEFAULT 0")
            self._drop_legacy_cost_columns(c)

    @staticmethod
    def _drop_legacy_cost_columns(c: sqlite3.Connection) -> None:
        """Databases created by earlier versions have cost/budget columns; remove them in place."""
        cols = {r["name"] for r in c.execute("PRAGMA table_info(usage_records)")}
        if "month_key" in cols:
            c.execute("DROP INDEX IF EXISTS idx_usage_month")
        for col in ("cost_usd", "cost_inr", "cost_source", "month_key"):
            if col in cols:
                c.execute(f"ALTER TABLE usage_records DROP COLUMN {col}")
        c.execute("DELETE FROM app_settings WHERE key='monthly_budget_inr'")

    @contextmanager
    def _conn(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(self.path, timeout=10)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        try:
            with conn:  # commit on success, rollback on error
                yield conn
        finally:
            conn.close()

    # ---- sessions -------------------------------------------------------
    def create_session(self, title: str = "New conversation") -> dict[str, Any]:
        sid = new_id()
        with self._conn() as c:
            c.execute("BEGIN IMMEDIATE")
            ts = now_iso(timespec="microseconds")
            c.execute("INSERT INTO sessions VALUES (?,?,?,?)", (sid, title, ts, ts))
        return {"id": sid, "title": title, "created_at": ts, "updated_at": ts, "message_count": 0}

    def session_exists(self, sid: str) -> bool:
        with self._conn() as c:
            return c.execute("SELECT 1 FROM sessions WHERE id=?", (sid,)).fetchone() is not None

    def list_sessions(self) -> list[dict[str, Any]]:
        with self._conn() as c:
            rows = c.execute(
                """SELECT s.id, s.title, s.created_at, s.updated_at,
                          (SELECT COUNT(*) FROM messages m WHERE m.session_id = s.id) AS message_count
                   FROM sessions s ORDER BY s.updated_at DESC, s.rowid DESC"""
            ).fetchall()
        return [dict(r) for r in rows]

    def get_session(self, sid: str) -> dict[str, Any] | None:
        with self._conn() as c:
            s = c.execute("SELECT * FROM sessions WHERE id=?", (sid,)).fetchone()
            if s is None:
                return None
            msgs = c.execute("SELECT * FROM messages WHERE session_id=? ORDER BY id", (sid,)).fetchall()
        out = dict(s)
        out["messages"] = [
            {
                "id": m["id"],
                "role": m["role"],
                "content": m["content"],
                "tool_activity": json.loads(m["tool_activity"]),
                "request_id": m["request_id"],
                "created_at": m["created_at"],
            }
            for m in msgs
        ]
        out["message_count"] = len(msgs)
        return out

    def delete_session(self, sid: str) -> bool:
        """Permanently remove a conversation and everything the agent could recall from it.

        The agent's context is rebuilt from the `messages` table on every request, so deleting the messages
        (user text, assistant text and stored tool activity) removes it from memory. Usage records hold only
        counters, no content; they are kept for the totals but unlinked from the deleted conversation.
        All of it happens in one transaction.
        """
        with self._conn() as c:
            if c.execute("SELECT 1 FROM sessions WHERE id=?", (sid,)).fetchone() is None:
                return False
            c.execute("DELETE FROM messages WHERE session_id=?", (sid,))
            c.execute("UPDATE usage_records SET session_id=NULL WHERE session_id=?", (sid,))
            c.execute("DELETE FROM sessions WHERE id=?", (sid,))
        return True

    def recent_messages(self, sid: str, limit: int) -> list[dict[str, str]]:
        with self._conn() as c:
            rows = c.execute(
                "SELECT role, content FROM (SELECT id, role, content FROM messages WHERE session_id=? AND local_only=0 "
                "ORDER BY id DESC LIMIT ?) ORDER BY id",
                (sid, limit),
            ).fetchall()
        return [dict(r) for r in rows]

    def save_exchange(
        self,
        sid: str | None,
        user_text: str,
        assistant_text: str,
        tool_activity: list[dict[str, Any]],
        request_id: str,
        *, local_only: bool = False,
        extra_writes: Callable[[sqlite3.Connection, str, str], None] | None = None,
        document_provenance: list[dict[str, Any]] | None = None,
    ) -> str:
        """Persist a user+assistant exchange atomically; creates the session when sid is None."""
        with self._conn() as c:
            c.execute("BEGIN IMMEDIATE")
            ts = now_iso(timespec="microseconds")
            if sid is None:
                sid = new_id()
                c.execute("INSERT INTO sessions VALUES (?,?,?,?)", (sid, _title_from(user_text), ts, ts))
            else:
                row = c.execute("SELECT title FROM sessions WHERE id=?", (sid,)).fetchone()
                if row is None:
                    raise KeyError(sid)
                if row["title"] == "New conversation":
                    c.execute("UPDATE sessions SET title=? WHERE id=?", (_title_from(user_text), sid))
            c.execute(
                "INSERT INTO messages (session_id, role, content, tool_activity, request_id, created_at, local_only,"
                "document_provenance,provenance_checked) VALUES (?,?,?,?,?,?,?,?,1)",
                (sid, "user", user_text, "[]", request_id, ts, local_only, json.dumps(document_provenance or [])),
            )
            c.execute(
                "INSERT INTO messages (session_id, role, content, tool_activity, request_id, created_at, local_only,"
                "document_provenance,provenance_checked) VALUES (?,?,?,?,?,?,?,?,1)",
                (sid, "assistant", assistant_text, json.dumps(tool_activity), request_id, ts, local_only,
                 json.dumps(document_provenance or [])),
            )
            c.execute("UPDATE sessions SET updated_at=? WHERE id=?", (ts, sid))
            if extra_writes is not None:
                extra_writes(c, sid, request_id)
        return sid

    def saved_request(self, request_id: str) -> dict[str, Any] | None:
        with self._conn() as c:
            answer = c.execute("SELECT session_id,content,tool_activity FROM messages "
                               "WHERE request_id=? AND role='assistant' ORDER BY id DESC LIMIT ?",
                               (request_id, 1)).fetchone()
            if answer is None:
                return None
            usage = c.execute("SELECT * FROM usage_records WHERE request_id=?", (request_id,)).fetchone()
        fields = ("model", "input_tokens", "output_tokens", "total_tokens", "latency_ms", "tool_call_count")
        return {"session_id": answer["session_id"], "request_id": request_id,
                "message": {"role": "assistant", "content": answer["content"]},
                "tool_activity": json.loads(answer["tool_activity"]),
                "usage": {field: usage[field] for field in fields} if usage else None}

    # ---- usage ----------------------------------------------------------
    USAGE_COLS = (
        "request_id session_id model input_tokens output_tokens total_tokens "
        "latency_ms status error_code tool_call_count created_at"
    ).split()

    def add_usage(self, rec: dict[str, Any]) -> None:
        cols = self.USAGE_COLS
        with self._conn() as c:
            c.execute(
                f"INSERT INTO usage_records ({','.join(cols)}) VALUES ({','.join('?' * len(cols))})",
                [rec.get(k) for k in cols],
            )

    def list_usage(self, limit: int = 50) -> list[dict[str, Any]]:
        with self._conn() as c:
            rows = c.execute(
                "SELECT * FROM usage_records ORDER BY created_at DESC, rowid DESC LIMIT ?", (limit,)
            ).fetchall()
        return [dict(r) for r in rows]

    def usage_overview(self, limit: int = 50) -> dict[str, Any]:
        with self._conn() as c:
            t = c.execute(
                "SELECT COUNT(*) AS n, COALESCE(SUM(total_tokens),0) AS tok, COALESCE(AVG(latency_ms),0) AS lat "
                "FROM usage_records"
            ).fetchone()
        return {"totals": {"requests": t["n"], "total_tokens": t["tok"], "avg_latency_ms": round(t["lat"])},
                "records": self.list_usage(limit)}

    # ---- settings -------------------------------------------------------
    def get_setting(self, key: str) -> str | None:
        with self._conn() as c:
            row = c.execute("SELECT value FROM app_settings WHERE key=?", (key,)).fetchone()
        return row["value"] if row else None

    def set_setting(self, key: str, value: str) -> None:
        with self._conn() as c:
            c.execute(
                "INSERT INTO app_settings (key, value) VALUES (?,?) "
                "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                (key, value),
            )
