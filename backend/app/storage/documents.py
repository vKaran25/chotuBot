"""Phase 2 document metadata in SQLite (P2-REQ-7). Additive `rag_*` tables in the same database file.

Phase 1 tables are never altered. Citation rows reference `sessions(id) ON DELETE CASCADE`, so the unchanged
Phase 1 conversation delete also removes them.
"""
from __future__ import annotations

import json
import hashlib
import re
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator

import numpy as np

from app.rag.config import INDEX_VERSION
from app.storage.db import new_id, now_iso

DEFAULT_WORKSPACE = "default"
LEXICAL_TABLE = """
CREATE VIRTUAL TABLE IF NOT EXISTS rag_lexical USING fts5(
    text, context, content='rag_chunks', content_rowid='rowid', tokenize="unicode61 tokenchars '_'")
"""

SCHEMA = """
CREATE TABLE IF NOT EXISTS rag_workspaces (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    name_key TEXT NOT NULL UNIQUE,
    created_at TEXT NOT NULL,
    sharing_allowed INTEGER NOT NULL DEFAULT 1,
    sharing_updated_at TEXT
);
CREATE TABLE IF NOT EXISTS rag_documents (
    id TEXT PRIMARY KEY,
    workspace_id TEXT NOT NULL REFERENCES rag_workspaces(id),
    filename TEXT NOT NULL,
    file_type TEXT NOT NULL CHECK (file_type IN ('pdf','md','txt')),
    size_bytes INTEGER NOT NULL,
    sha256 TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'indexed',
    chunk_count INTEGER NOT NULL,
    page_count INTEGER,
    index_version TEXT NOT NULL,
    embedder TEXT NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    UNIQUE (workspace_id, sha256)
);
CREATE TABLE IF NOT EXISTS rag_chunks (
    id TEXT PRIMARY KEY,
    document_id TEXT NOT NULL REFERENCES rag_documents(id) ON DELETE CASCADE,
    workspace_id TEXT NOT NULL,
    ordinal INTEGER NOT NULL,
    text TEXT NOT NULL,
    location TEXT NOT NULL,
    start_offset INTEGER NOT NULL,
    end_offset INTEGER NOT NULL,
    index_version TEXT NOT NULL,
    embedder TEXT NOT NULL,
    vector BLOB NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_rag_chunks_ws ON rag_chunks(workspace_id, embedder, document_id, ordinal);
CREATE TABLE IF NOT EXISTS rag_citations (
    id TEXT PRIMARY KEY,
    session_id TEXT NOT NULL REFERENCES sessions(id) ON DELETE CASCADE,
    request_id TEXT NOT NULL,
    workspace_id TEXT NOT NULL,
    n INTEGER NOT NULL,
    chunk_id TEXT,
    document_id TEXT,
    filename TEXT,
    location TEXT,
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_rag_citations_session ON rag_citations(session_id, request_id, n);
CREATE INDEX IF NOT EXISTS idx_rag_citations_doc ON rag_citations(document_id);
CREATE TABLE IF NOT EXISTS rag_cleanup (
    id TEXT PRIMARY KEY,
    workspace_id TEXT NOT NULL,
    document_id TEXT,
    file_type TEXT,
    kind TEXT NOT NULL CHECK (kind IN ('original','index')),
    attempts INTEGER NOT NULL DEFAULT 0,
    last_error TEXT,
    created_at TEXT NOT NULL
);
"""

PUBLIC_DOC_FIELDS = ("id", "workspace_id", "filename", "file_type", "size_bytes", "status", "chunk_count",
                     "page_count", "index_version", "created_at", "updated_at")


class WorkspaceNameTaken(Exception):
    pass


class DuplicateDocument(Exception):
    def __init__(self, document_id: str):
        super().__init__(document_id)
        self.document_id = document_id


def _ts() -> str:
    return now_iso(timespec="microseconds")


class DocumentStore:
    def __init__(self, path: Path | str, index_version: str = INDEX_VERSION):
        self.path = Path(path)
        self.index_version = index_version
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self._conn() as c:
            c.executescript(SCHEMA)
            if "owner_session_id" not in {r["name"] for r in c.execute("PRAGMA table_info(rag_workspaces)")}:
                c.execute("ALTER TABLE rag_workspaces ADD COLUMN owner_session_id TEXT REFERENCES sessions(id)")
            if "sharing_origin" not in {r["name"] for r in c.execute("PRAGMA table_info(rag_workspaces)")}:
                c.execute("ALTER TABLE rag_workspaces ADD COLUMN sharing_origin TEXT NOT NULL DEFAULT 'legacy'")
                c.execute("UPDATE rag_workspaces SET sharing_allowed=0,sharing_updated_at=? WHERE sharing_allowed=1",
                          (_ts(),))
            # Apply the approved default only to untouched scopes, never an explicit revocation.
            c.execute("UPDATE rag_workspaces SET sharing_allowed=1,sharing_origin='default_on_v1' "
                      "WHERE sharing_origin='legacy' AND sharing_updated_at IS NULL")
            if "extraction" not in {r["name"] for r in c.execute("PRAGMA table_info(rag_documents)")}:
                c.execute("ALTER TABLE rag_documents ADD COLUMN extraction TEXT")
            if "context" not in {r["name"] for r in c.execute("PRAGMA table_info(rag_chunks)")}:
                c.execute("ALTER TABLE rag_chunks ADD COLUMN context TEXT NOT NULL DEFAULT ''")
            if "excerpt" not in {r["name"] for r in c.execute("PRAGMA table_info(rag_citations)")}:
                c.execute("ALTER TABLE rag_citations ADD COLUMN excerpt TEXT")
            exists = c.execute("SELECT 1 FROM sqlite_master WHERE name='rag_lexical'").fetchone()
            c.execute(LEXICAL_TABLE)
            c.executescript("""
                CREATE TRIGGER IF NOT EXISTS rag_chunks_ai AFTER INSERT ON rag_chunks BEGIN
                    INSERT INTO rag_lexical(rowid,text,context) VALUES(new.rowid,new.text,new.context);
                END;
                CREATE TRIGGER IF NOT EXISTS rag_chunks_ad AFTER DELETE ON rag_chunks BEGIN
                    INSERT INTO rag_lexical(rag_lexical,rowid,text,context)
                        VALUES('delete',old.rowid,old.text,old.context);
                END;
                CREATE TRIGGER IF NOT EXISTS rag_chunks_au AFTER UPDATE ON rag_chunks BEGIN
                    INSERT INTO rag_lexical(rag_lexical,rowid,text,context)
                        VALUES('delete',old.rowid,old.text,old.context);
                    INSERT INTO rag_lexical(rowid,text,context) VALUES(new.rowid,new.text,new.context);
                END;
            """)
            if not exists:
                c.execute("INSERT INTO rag_lexical(rag_lexical) VALUES('rebuild')")
            if sqlite3.sqlite_version_info >= (3, 42, 0):
                c.execute("INSERT INTO rag_lexical(rag_lexical,rank) VALUES('secure-delete',1)")
            c.execute(
                "INSERT OR IGNORE INTO rag_workspaces "
                "(id, name, name_key, created_at, sharing_allowed, sharing_origin) VALUES (?,?,?,?,1,'default_on_v1')",
                (DEFAULT_WORKSPACE, "Default", "default", _ts()),
            )

    @contextmanager
    def _conn(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(self.path, timeout=10)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        conn.execute("PRAGMA secure_delete = ON")  # deleted document text is overwritten, not left in free pages
        try:
            with conn:
                yield conn
        finally:
            conn.close()

    # ---- workspaces -----------------------------------------------------
    @staticmethod
    def _ws(row: sqlite3.Row) -> dict[str, Any]:
        result = {
            "id": row["id"],
            "name": row["name"],
            "created_at": row["created_at"],
            "document_count": row["document_count"],
            "sharing": {"allowed": bool(row["sharing_allowed"]), "updated_at": row["sharing_updated_at"]},
        }
        if row["owner_session_id"] is not None:
            result["owner_session_id"] = row["owner_session_id"]
        return result

    _WS_SELECT = (
        "SELECT w.*, (SELECT COUNT(*) FROM rag_documents d WHERE d.workspace_id = w.id) AS document_count "
        "FROM rag_workspaces w"
    )

    def list_workspaces(self) -> list[dict[str, Any]]:
        with self._conn() as c:
            rows = c.execute(
                f"{self._WS_SELECT} ORDER BY (w.id = 'default') DESC, w.created_at, w.rowid"
            ).fetchall()
        return [self._ws(r) for r in rows]

    def get_workspace(self, ws_id: str) -> dict[str, Any] | None:
        with self._conn() as c:
            row = c.execute(f"{self._WS_SELECT} WHERE w.id = ?", (ws_id,)).fetchone()
        return self._ws(row) if row else None

    def create_workspace(self, name: str, owner_session_id: str | None = None) -> dict[str, Any]:
        ws_id = new_id()
        try:
            with self._conn() as c:
                c.execute(
                    "INSERT INTO rag_workspaces "
                    "(id, name, name_key, created_at, owner_session_id, sharing_allowed, sharing_origin) "
                    "VALUES (?,?,?,?,?,1,'default_on_v1')",
                    (ws_id, name, name.casefold(), _ts(), owner_session_id),
                )
        except sqlite3.IntegrityError:
            raise WorkspaceNameTaken(name) from None
        return self.get_workspace(ws_id)

    def set_consent(self, ws_id: str, allowed: bool) -> dict[str, Any] | None:
        with self._conn() as c:
            cur = c.execute(
                "UPDATE rag_workspaces SET sharing_allowed=?, sharing_updated_at=?,sharing_origin='explicit_v3' WHERE id=?",
                (1 if allowed else 0, _ts(), ws_id),
            )
            if cur.rowcount == 0:
                return None
        return self.get_workspace(ws_id)

    # ---- documents ------------------------------------------------------
    @staticmethod
    def public(doc: dict[str, Any]) -> dict[str, Any]:
        return {**{k: doc[k] for k in PUBLIC_DOC_FIELDS},
                "extraction": json.loads(doc["extraction"]) if doc.get("extraction") else None}

    def _chunk_rows(self, chunks: list[dict[str, Any]], embedder: str) -> list[tuple]:
        return [
            (c["id"], c["document_id"], c["workspace_id"], c["ordinal"], c["text"], json.dumps(c["location"]),
             c["start_offset"], c["end_offset"], self.index_version, embedder,
             np.asarray(c["vector"], dtype=np.float32).tobytes(), c.get("context", ""))
            for c in chunks
        ]

    _CHUNK_INSERT = (
        "INSERT INTO rag_chunks (id, document_id, workspace_id, ordinal, text, location, start_offset, "
        "end_offset, index_version, embedder, vector, context) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)"
    )

    def insert_document(self, doc: dict[str, Any], chunks: list[dict[str, Any]]) -> dict[str, Any]:
        ts = _ts()
        try:
            with self._conn() as c:
                c.execute("BEGIN IMMEDIATE")
                dup = c.execute(
                    "SELECT id FROM rag_documents WHERE workspace_id=? AND sha256=?", (doc["workspace_id"], doc["sha256"])
                ).fetchone()
                if dup:
                    raise DuplicateDocument(dup["id"])
                c.execute(
                    "INSERT INTO rag_documents (id, workspace_id, filename, file_type, size_bytes, sha256, status, "
                    "chunk_count, page_count, index_version, embedder, created_at, updated_at, extraction) "
                    "VALUES (?,?,?,?,?,?,'indexed',?,?,?,?,?,?,?)",
                    (doc["id"], doc["workspace_id"], doc["filename"], doc["file_type"], doc["size_bytes"],
                       doc["sha256"], len(chunks), doc.get("page_count"), self.index_version, doc["embedder"], ts, ts,
                       json.dumps(doc.get("extraction"))),
                )
                c.executemany(self._CHUNK_INSERT, self._chunk_rows(chunks, doc["embedder"]))
        except sqlite3.IntegrityError:
            dup_id = self._find_dup(doc["workspace_id"], doc["sha256"])
            if dup_id:
                raise DuplicateDocument(dup_id) from None
            raise
        return self.get_document(doc["id"])

    def _find_dup(self, ws: str, sha: str) -> str | None:
        with self._conn() as c:
            row = c.execute("SELECT id FROM rag_documents WHERE workspace_id=? AND sha256=?", (ws, sha)).fetchone()
        return row["id"] if row else None

    def find_duplicate(self, ws: str, sha: str) -> str | None:
        return self._find_dup(ws, sha)

    def get_document(self, doc_id: str) -> dict[str, Any] | None:
        with self._conn() as c:
            row = c.execute("SELECT * FROM rag_documents WHERE id=?", (doc_id,)).fetchone()
        return dict(row) if row else None

    def list_documents(self, ws: str) -> list[dict[str, Any]]:
        with self._conn() as c:
            rows = c.execute(
                "SELECT * FROM rag_documents WHERE workspace_id=? ORDER BY created_at DESC, rowid DESC", (ws,)
            ).fetchall()
        return [dict(r) for r in rows]

    def replace_chunks(self, doc_id: str, chunks: list[dict[str, Any]], *, page_count: int | None,
                       embedder: str, extraction: dict[str, Any] | None = None) -> None:
        with self._conn() as c:
            c.execute("BEGIN IMMEDIATE")
            self._snapshot_citations(c, doc_id)
            c.execute("DELETE FROM rag_chunks WHERE document_id=?", (doc_id,))
            c.executemany(self._CHUNK_INSERT, self._chunk_rows(chunks, embedder))
            c.execute(
                "UPDATE rag_documents SET chunk_count=?, page_count=?, index_version=?, embedder=?, updated_at=?, extraction=? "
                "WHERE id=?",
                (len(chunks), page_count, self.index_version, embedder, _ts(), json.dumps(extraction), doc_id),
            )

    @staticmethod
    def _snapshot_citations(c, doc_id):
        c.execute(
            "UPDATE rag_citations SET excerpt=COALESCE(excerpt,"
            "(SELECT text FROM rag_chunks WHERE id=rag_citations.chunk_id "
            "AND workspace_id=rag_citations.workspace_id)) WHERE document_id=?", (doc_id,))

    def replace_workspace(self, ws: str, documents: list[tuple[dict, list[dict]]], embedder: str) -> None:
        """Commit a fully prepared generation together; extraction/embedding failures leave the old one intact."""
        with self._conn() as c:
            c.execute("BEGIN IMMEDIATE")
            current = {r["id"] for r in c.execute("SELECT id FROM rag_documents WHERE workspace_id=?", (ws,))}
            if current != {d["id"] for d, _ in documents}:
                raise ValueError("workspace changed during rebuild")
            for doc, chunks in documents:
                self._snapshot_citations(c, doc["id"])
                c.execute("DELETE FROM rag_chunks WHERE document_id=?", (doc["id"],))
                c.executemany(self._CHUNK_INSERT, self._chunk_rows(chunks, embedder))
                c.execute("UPDATE rag_documents SET chunk_count=?,page_count=?,index_version=?,embedder=?,updated_at=?,extraction=? "
                          "WHERE id=? AND workspace_id=?",
                           (len(chunks), doc.get("page_count"), self.index_version, embedder, _ts(),
                            json.dumps(doc.get("extraction")), doc["id"], ws))

    def delete_document(self, doc_id: str) -> bool:
        """Removes the document row and all its chunks/vectors; clears what old citations pointed at."""
        with self._conn() as c:
            c.execute("BEGIN IMMEDIATE")
            doc = c.execute("SELECT workspace_id,file_type FROM rag_documents WHERE id=?", (doc_id,)).fetchone()
            if doc is None:
                return False
            c.execute("INSERT OR IGNORE INTO rag_cleanup "
                      "(id,workspace_id,document_id,file_type,kind,created_at) VALUES (?,?,?,?,'original',?)",
                      (doc_id, doc["workspace_id"], doc_id, doc["file_type"], _ts()))
            c.execute(
                "UPDATE rag_citations SET chunk_id=NULL, document_id=NULL, filename=NULL, location=NULL, excerpt=NULL "
                "WHERE document_id=?",
                (doc_id,),
            )
            c.execute("DELETE FROM rag_chunks WHERE document_id=?", (doc_id,))
            c.execute("DELETE FROM rag_documents WHERE id=?", (doc_id,))
        return True

    def delete_owned_session(self, sid: str) -> tuple[bool, list[str]]:
        """Revoke searchable sources and queue exact filesystem work in the chat-delete transaction."""
        with self._conn() as c:
            c.execute("BEGIN IMMEDIATE")
            if c.execute("SELECT 1 FROM sessions WHERE id=?", (sid,)).fetchone() is None:
                return False, []
            workspaces = [row["id"] for row in c.execute(
                "SELECT id FROM rag_workspaces WHERE owner_session_id=?", (sid,))]
            for ws in workspaces:
                docs = c.execute("SELECT id,file_type FROM rag_documents WHERE workspace_id=?", (ws,)).fetchall()
                for doc in docs:
                    c.execute("INSERT OR IGNORE INTO rag_cleanup "
                              "(id,workspace_id,document_id,file_type,kind,created_at) VALUES (?,?,?,?,'original',?)",
                              (doc["id"], ws, doc["id"], doc["file_type"], _ts()))
                    c.execute("UPDATE rag_citations SET chunk_id=NULL,document_id=NULL,filename=NULL,"
                              "location=NULL,excerpt=NULL WHERE document_id=?", (doc["id"],))
                c.execute("DELETE FROM rag_chunks WHERE workspace_id=?", (ws,))
                c.execute("DELETE FROM rag_documents WHERE workspace_id=?", (ws,))
                c.execute("INSERT OR IGNORE INTO rag_cleanup (id,workspace_id,kind,created_at) VALUES (?,?,'index',?)",
                          ("index:" + ws, ws, _ts()))
                c.execute("DELETE FROM rag_workspaces WHERE id=?", (ws,))
            c.execute("DELETE FROM messages WHERE session_id=?", (sid,))
            c.execute("UPDATE usage_records SET session_id=NULL WHERE session_id=?", (sid,))
            c.execute("DELETE FROM sessions WHERE id=?", (sid,))
        return True, workspaces

    def pending_cleanup(self, limit: int = 50) -> list[dict[str, Any]]:
        with self._conn() as c:
            rows = c.execute("SELECT * FROM rag_cleanup ORDER BY created_at,id LIMIT ?", (limit,)).fetchall()
        return [dict(row) for row in rows]

    def cleanup_count(self) -> int:
        with self._conn() as c:
            return c.execute("SELECT COUNT(*) FROM rag_cleanup").fetchone()[0]

    def finish_cleanup(self, operation_id: str, *, failed: bool = False) -> None:
        with self._conn() as c:
            if failed:
                c.execute("UPDATE rag_cleanup SET attempts=attempts+1,last_error='file_unavailable' WHERE id=?",
                          (operation_id,))
            else:
                c.execute("DELETE FROM rag_cleanup WHERE id=?", (operation_id,))

    # ---- vectors / chunks -----------------------------------------------
    def workspace_vectors(self, ws: str, embedder: str, dim: int, *,
                          document_ids: frozenset[str] | None = None) -> tuple[list[str], np.ndarray]:
        if document_ids == frozenset():
            return [], np.zeros((0, dim), dtype=np.float32)
        scope = (" AND document_id IN (" + ",".join("?" for _ in document_ids) + ")"
                 if document_ids is not None else "")
        with self._conn() as c:
            rows = c.execute(
                "SELECT id, vector FROM rag_chunks WHERE workspace_id=? AND embedder=? AND index_version=? "
                + scope + " ORDER BY document_id, ordinal",
                (ws, embedder, self.index_version, *sorted(document_ids or ())),
            ).fetchall()
        if not rows:
            return [], np.zeros((0, dim), dtype=np.float32)
        vectors = [np.frombuffer(r["vector"], dtype=np.float32) for r in rows]
        if any(v.shape != (dim,) or not np.isfinite(v).all() for v in vectors):
            raise ValueError("incompatible stored vector dimensions or values")
        return [r["id"] for r in rows], np.stack(vectors)

    def opening_chunks(self, ws: str, embedder: str, limit: int) -> list[dict[str, Any]]:
        """The first chunks of each document, taken in turn (newest document first): chunk 0 of every document,
        then chunk 1, ... Used when no chunk matches a question closely (owner decision 2026-11-19)."""
        with self._conn() as c:
            rows = c.execute(
                "SELECT ch.id, ch.document_id, ch.workspace_id, ch.text, ch.location, ch.context, d.filename "
                "FROM rag_chunks ch JOIN rag_documents d ON d.id = ch.document_id "
                "WHERE ch.workspace_id=? AND ch.embedder=? AND ch.index_version=? "
                "ORDER BY ch.ordinal, d.created_at DESC, d.rowid DESC LIMIT ?",
                (ws, embedder, self.index_version, limit),
            ).fetchall()
        return [{**dict(r), "location": json.loads(r["location"])} for r in rows]

    def source_positions(self, ws: str, document_id: str, embedder: str) -> list[dict[str, Any]]:
        """Only position metadata, in source order; passage text is loaded after allocation."""
        with self._conn() as c:
            rows = c.execute(
                "SELECT id,ordinal,location FROM rag_chunks WHERE workspace_id=? AND document_id=? "
                "AND index_version=? AND embedder=? ORDER BY ordinal",
                (ws, document_id, self.index_version, embedder)).fetchall()
        return [{**dict(row), "location": json.loads(row["location"])} for row in rows]

    def get_chunks(self, ids: list[str]) -> dict[str, dict[str, Any]]:
        if not ids:
            return {}
        q = ",".join("?" * len(ids))
        with self._conn() as c:
            rows = c.execute(
                f"SELECT ch.id, ch.document_id, ch.workspace_id, ch.text, ch.location, ch.context, "
                f"ch.index_version, ch.embedder, d.filename "
                f"FROM rag_chunks ch JOIN rag_documents d ON d.id = ch.document_id WHERE ch.id IN ({q})",
                ids,
            ).fetchall()
        return {r["id"]: {**dict(r), "location": json.loads(r["location"])} for r in rows}

    def generation(self, ws: str, *, connection=None) -> str:
        if connection is None:
            with self._conn() as c:
                return self.generation(ws, connection=c)
        rows = connection.execute("SELECT id,index_version,embedder,updated_at,chunk_count FROM rag_documents "
                                  "WHERE workspace_id=? ORDER BY id", (ws,)).fetchall()
        return hashlib.sha256(json.dumps([tuple(r) for r in rows]).encode()).hexdigest()

    def vectors_compatible(self, ws: str, dim: int) -> bool:
        with self._conn() as c:
            for row in c.execute("SELECT vector FROM rag_chunks WHERE workspace_id=?", (ws,)):
                try:
                    vector = np.frombuffer(row["vector"], dtype=np.float32)
                except (TypeError, ValueError):
                    return False
                if vector.shape != (dim,) or not np.isfinite(vector).all():
                    return False
        return True

    def lexical_search(self, ws: str, query: str, k: int, embedder: str, *,
                       document_ids: frozenset[str] | None = None) -> list[tuple[str, float]]:
        # Quote individual tokens: user input is data, never FTS operators or SQL.
        from app.rag.embeddings import STOPWORDS
        terms = list(dict.fromkeys(t.casefold() for t in re.findall(r"\w+(?:[-.:/]\w+)*", query, re.UNICODE)
                                   if t.casefold() not in STOPWORDS))[:64]
        if not terms or k <= 0 or document_ids == frozenset():
            return []
        scope = (" AND ch.document_id IN (" + ",".join("?" for _ in document_ids) + ")"
                 if document_ids is not None else "")
        expression = " OR ".join('"' + t.replace('"', '""') + '"' for t in terms)
        with self._conn() as c:
            rows = c.execute(
                "SELECT ch.id, bm25(rag_lexical) AS score FROM rag_lexical "
                "JOIN rag_chunks ch ON ch.rowid=rag_lexical.rowid "
                "JOIN rag_documents d ON d.id=ch.document_id "
                "WHERE rag_lexical MATCH ? AND ch.workspace_id=? AND ch.index_version=? AND ch.embedder=? "
                "AND d.workspace_id=?" + scope + " ORDER BY score,ch.id LIMIT ?",
                (expression, ws, self.index_version, embedder, ws, *sorted(document_ids or ()), k)).fetchall()
        return [(r["id"], -float(r["score"])) for r in rows]

    def rebuild_lexical(self) -> None:
        with self._conn() as c:
            c.execute(LEXICAL_TABLE)
            if sqlite3.sqlite_version_info >= (3, 42, 0):
                c.execute("INSERT INTO rag_lexical(rag_lexical,rank) VALUES('secure-delete',1)")
            c.execute("INSERT INTO rag_lexical(rag_lexical) VALUES('rebuild')")

    # ---- citations ------------------------------------------------------
    def history_snapshot(self, sid: str | None, limit: int) -> tuple[list[dict[str, Any]], list[dict[str, str]]]:
        if sid is None:
            return [], []
        result = []
        with self._conn() as c:
            c.execute("BEGIN")
            rows = c.execute("SELECT role,content,request_id,document_provenance,provenance_checked FROM messages "
                             "WHERE session_id=? AND local_only=0 ORDER BY id DESC LIMIT ?", (sid, limit)).fetchall()
            for row in rows:
                if row["provenance_checked"]:
                    try:
                        provenance = json.loads(row["document_provenance"])
                        if not isinstance(provenance, list) or not all(isinstance(item, dict) for item in provenance):
                            raise ValueError
                    except (TypeError, ValueError):
                        provenance = [{"unknown": True}]
                    result.extend(provenance)
                else:
                    citations = c.execute("SELECT workspace_id,document_id FROM rag_citations "
                                          "WHERE session_id=? AND request_id=?", (sid, row["request_id"])).fetchall()
                    if citations:
                        result.extend({"workspace_id": item["workspace_id"], "document_ids": [item["document_id"]]}
                                      for item in citations)
                    else:
                        result.append({"unknown": True})
        history = [{"role": row["role"], "content": row["content"]} for row in reversed(rows)]
        return result, history

    def recent_cited_questions(self, sid: str, ws: str, limit: int, embedder: str) -> list[str]:
        """Only the contiguous suffix of grounded turns with still-current sources."""
        with self._conn() as c:
            rows = c.execute("""
                WITH recent AS (
                    SELECT id, request_id, content FROM messages
                    WHERE session_id=? AND role='user' AND local_only=0 ORDER BY id DESC LIMIT ?
                )
                SELECT m.content, COUNT(r.id) AS cited, COUNT(k.id) AS live
                FROM recent m
                LEFT JOIN rag_citations r ON r.session_id=? AND r.request_id=m.request_id
                LEFT JOIN rag_chunks k ON k.id=r.chunk_id AND k.document_id=r.document_id
                    AND k.workspace_id=r.workspace_id AND k.workspace_id=?
                    AND k.index_version=? AND k.embedder=? AND (r.excerpt IS NULL OR r.excerpt=k.text)
                GROUP BY m.id ORDER BY m.id DESC
            """, (sid, max(0, limit // 2), sid, ws, self.index_version, embedder)).fetchall()
        questions = []
        for row in rows:
            if not row["cited"] or row["cited"] != row["live"]:
                break
            questions.append(row["content"])
        return questions

    @staticmethod
    def _cit(row: sqlite3.Row) -> dict[str, Any]:
        ok = row["document_id"] is not None
        return {
            "id": row["id"],
            "n": row["n"],
            "workspace_id": row["workspace_id"],
            "document_id": row["document_id"],
            "filename": row["filename"],
            "location": json.loads(row["location"]) if row["location"] else None,
            "status": "ok" if ok else "source_deleted",
        }

    def add_citations(self, session_id: str, request_id: str, ws: str, items: list[dict[str, Any]], *,
                      connection=None) -> list[dict[str, Any]]:
        if connection is None:
            with self._conn() as c:
                return self.add_citations(session_id, request_id, ws, items, connection=c)
        ts = _ts()
        rows = [(new_id(), session_id, request_id, ws, it["n"], it["chunk_id"], it["document_id"], it["filename"],
                 json.dumps(it["location"]), ts) for it in items]
        connection.executemany(
            "INSERT INTO rag_citations (id, session_id, request_id, workspace_id, n, chunk_id, document_id, "
            "filename, location, created_at) VALUES (?,?,?,?,?,?,?,?,?,?)",
            rows,
        )
        for it in items:
            self._snapshot_citations(connection, it["document_id"])
        out = connection.execute(
            f"SELECT * FROM rag_citations WHERE id IN ({','.join('?' * len(rows))}) ORDER BY n", [r[0] for r in rows]
        ).fetchall() if rows else []
        return [self._cit(r) for r in out]

    def get_citation(self, cit_id: str) -> dict[str, Any] | None:
        """Citation with its excerpt text; text is read from a chunk of the citation's own workspace only."""
        with self._conn() as c:
            row = c.execute("SELECT * FROM rag_citations WHERE id=?", (cit_id,)).fetchone()
            if row is None:
                return None
            chunk = None
            if row["chunk_id"]:
                chunk = c.execute(
                    "SELECT text FROM rag_chunks WHERE id=? AND workspace_id=?", (row["chunk_id"], row["workspace_id"])
                ).fetchone()
            snapshot = row["excerpt"] if row["document_id"] is not None else None
        out = {**self._cit(row), "request_id": row["request_id"], "session_id": row["session_id"]}
        if snapshot is not None:
            out["text"] = snapshot
        elif chunk is None:  # document deleted (or chunk gone after a content-changing reindex)
            out.update(status="source_deleted", document_id=None, filename=None, location=None, text=None)
        else:
            out["text"] = chunk["text"]
        return out

    def session_citations(self, session_id: str) -> dict[str, list[dict[str, Any]]]:
        with self._conn() as c:
            rows = c.execute(
                "SELECT * FROM rag_citations WHERE session_id=? ORDER BY created_at, request_id, n", (session_id,)
            ).fetchall()
        out: dict[str, list[dict[str, Any]]] = {}
        for r in rows:
            out.setdefault(r["request_id"], []).append(self._cit(r))
        return out
