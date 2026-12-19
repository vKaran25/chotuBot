"""Document management and document chat orchestration (P2-REQ-2..13)."""
from __future__ import annotations

import hashlib
import logging
import os
import threading
import re
from time import perf_counter
from importlib.metadata import version as package_version
from pathlib import Path
from typing import Any, Iterator
import numpy as np

from app.agent.graph import ChatError
from app.config import Settings
from app.observability.diagnostics import current_chat, ingestion_stage
from app.rag.answer import DocumentTurn, LocalReplyModel
from app.rag.chunking import chunk_document
from app.rag.config import TOP_K, RagSettings
from app.rag.embeddings import Embedder, build_embedder
from app.rag.errors import DocumentError, not_found
from app.rag.extract import EXTENSIONS, clean_filename, file_type_for, validate_and_extract
from app.rag.followup import followup_detail, resolve_search
from app.rag.index import IndexManager
from app.rag.retriever import FaissRetriever, Hit, Retriever
from app.rag.hybrid import HybridRetriever, LexicalRetriever
from app.rag.rerank import LocalReranker
from app.rag.structured import structured_chunks
from app.security.documents import require_sharing_consent
from app.storage.db import new_id
from app.storage.documents import DocumentStore, DuplicateDocument, WorkspaceNameTaken

log = logging.getLogger(__name__)


_FILES = (r"(?:(?:my|the|this|these|any|a|an|your|our) )?(?:uploaded |attached )?"
          r"(?:docs?|documents?|files?|pdfs?|attachments?)")
_INVENTORY = re.compile(
    rf"(?:(?:what|which|how many|list|show(?: me)?|do (?:you|i) have|can you see|is there|are there) "
    rf"{_FILES}(?: (?:are attached|are uploaded|are available|are indexed|did i upload|have i uploaded|"
    rf"do (?:i|you) have|can you see|(?:are )?in memory|(?:are )?in this chat|attached|available))?"
    rf"|what (?:did i|have i) upload(?:ed)?"
    rf"|how many pages(?: (?:does (?:{_FILES}|it) have|are there|(?:are (?:there )?)?in (?:{_FILES}|it)))?"
    rf"|(?:has|have) {_FILES} (?:finished indexing|been indexed)"
    rf"|(?:is|has) indexing (?:finished|complete|done|completed)"
    rf"|(?:is|are) {_FILES} (?:indexed|ready|uploaded|available|attached)"
    rf"|(?:indexing status|page count)(?: (?:of|for) {_FILES})?)"
)


def _route(message: str) -> tuple[str, str | None]:
    """Only bypass grounding for clear standalone intents."""
    text = " ".join(message.casefold().split()).strip(" .!?,")
    if re.fullmatch(r"(?:(?:hi|hey|hello)(?: there)?|good (?:morning|afternoon|evening))", text):
        return "social", "Hi! How can I help?"
    if re.fullmatch(r"(?:thanks|thank you)(?: so much| a lot)?|thx", text):
        return "social", "You're welcome!"
    if _INVENTORY.fullmatch(text.removeprefix("please ")):
        return "inventory", None
    if re.search(r"\b(?:docs?|documents?|files?|pdfs?|attachments?|uploaded|pages?|excerpts?|"
                 r"chapters?|sections?|passages?|this|these|above|it|there)\b", text):
        return "documents", None
    project = r"(?:atlas|beacon|cedar)"
    if re.fullmatch(r"(?:please )?(?:what is |what's |show |check |get )?(?:the )?"
                    rf"(?:status of (?:project )?{project}|{project}(?:'s)? (?:project )?status|"
                    r"sample project status)", text):
        return "sample_tool", None
    if re.fullmatch(r"(?:please )?search (?:my )?(?:sample )?notes(?: for .+)?", text):
        return "sample_tool", None
    if re.search(r"\b(?:notes?|sources?|syllabus|according to)\b", text):
        return "documents", None
    if (re.fullmatch(r"(?:(?:what is|what's|calculate) )?\d+(?:\.\d+)? *[+*/-] *\d+(?:\.\d+)?", text)
            or re.fullmatch(r"(?:tell me a joke|who are you|how are you|what can you do)", text)
            or text.startswith(("general question:", "from general knowledge,", "in general, "))):
        return "general", None
    return "documents", None


class GeneralTurn(DocumentTurn):
    """Use the ordinary assistant without attaching document excerpts."""

    def model(self, settings, model_id):
        if self.provider == "demo":
            from app.models.fakes import DemoChatModel
            return DemoChatModel()
        return None


class LocalTurn(DocumentTurn):
    local_only = True

    def __init__(self, message, reply):
        super().__init__([], "demo", message)
        self.reply = reply

    def model(self, settings, model_id):
        return LocalReplyModel(reply=self.reply)


class DocumentService:
    def __init__(self, settings: Settings, rag: RagSettings, storage, chat, embedder: Embedder | None = None):
        self.settings, self.rag = settings, rag
        self.storage, self.chat_service = storage, chat
        self.root = rag.root(settings)
        self.files_dir = self.root / "files"
        self.embedder = embedder or build_embedder(rag.embedder, rag.models_dir(settings), rag.bge_query_instruction)
        tokenizer_id = f"{self.embedder.name}:fastembed-{package_version('fastembed')}:tokenizers-{package_version('tokenizers')}"
        self.index_version = rag.index_version(tokenizer_id)
        self.store = DocumentStore(settings.resolve(settings.db_path), self.index_version)
        self.indexes = IndexManager(self.root / "indexes", self.embedder.dim, self.embedder.name, self.index_version)
        dense = FaissRetriever(self.store, self.indexes, self.embedder, self.rebuild_index)
        lexical = LexicalRetriever(self.store, self.embedder.name)
        self.reranker = (LocalReranker(rag.models_dir(settings), rag.reranker_model, rag.rerank_timeout)
                         if rag.retrieval_strategy == "hybrid_rerank" else None)
        self.retriever: Retriever = (
            dense if rag.retrieval_strategy == "dense" else lexical if rag.retrieval_strategy == "lexical"
            else HybridRetriever(dense, lexical, rag, self.reranker))
        self._tokenizer = None
        self._mutate = threading.RLock()  # staging/reindex and retrieval see a consistent generation

    def close(self) -> None:
        if self.reranker is not None:
            self.reranker.close()

    # ---- workspaces -----------------------------------------------------
    def workspace(self, ws_id: str) -> dict[str, Any]:
        ws = self.store.get_workspace(ws_id)
        if ws is None:
            raise not_found("workspace")
        return ws

    def list_workspaces(self) -> list[dict[str, Any]]:
        return self.store.list_workspaces()

    def create_workspace(self, name: str) -> dict[str, Any]:
        try:
            return self.store.create_workspace(name)
        except WorkspaceNameTaken:
            raise DocumentError(409, "workspace_name_taken", "A workspace with this name already exists.") from None

    def set_consent(self, ws_id: str, allowed: bool) -> dict[str, Any]:
        ws = self.store.set_consent(ws_id, allowed)
        if ws is None:
            raise not_found("workspace")
        return ws

    # ---- documents ------------------------------------------------------
    def _path(self, ws: str, doc_id: str, file_type: str) -> Path:
        return self.files_dir / ws / f"{doc_id}{EXTENSIONS[file_type]}"

    def _embed_chunks(self, doc_id: str, ws: str, extracted) -> list[dict[str, Any]]:
        with ingestion_stage("chunking"):
            if self.rag.chunker == "legacy":
                chunks = chunk_document(doc_id, extracted)
            else:
                if self._tokenizer is None:
                    self._tokenizer = self.embedder.tokenizer()
                chunks = structured_chunks(doc_id, extracted, self._tokenizer, self.index_version,
                                           self.rag.chunk_tokens, self.rag.overlap_tokens)
        if stats := current_chat.get():
            stats.ingestion["counts"]["chunks"] = len(chunks)
        with ingestion_stage("embedding"):
            vectors = self.embedder.embed_documents([c.embedding_text for c in chunks])
        if np.asarray(vectors).shape != (len(chunks), self.embedder.dim) or not np.isfinite(vectors).all():
            raise DocumentError(503, "embedding_unavailable", "The local embedding model returned incomplete data.")
        return [{"id": c.id, "document_id": doc_id, "workspace_id": ws, "ordinal": c.ordinal, "text": c.text,
                 "location": c.location, "context": c.context,
                 "start_offset": c.start, "end_offset": c.end, "vector": v}
                for c, v in zip(chunks, vectors)]

    def rebuild_index(self, ws: str) -> None:
        ids, vecs = self.store.workspace_vectors(ws, self.embedder.name, self.embedder.dim)
        self.indexes.rebuild(ws, ids, vecs, self.store.generation(ws))

    def _ensure_workspace(self, ws: str) -> None:
        documents = self.store.list_documents(ws)
        if (not any(d["index_version"] != self.index_version or d["embedder"] != self.embedder.name
                    for d in documents) and self.store.vectors_compatible(ws, self.embedder.dim)):
            return
        prepared = []
        for doc in documents:
            try:
                data = self._path(ws, doc["id"], doc["file_type"]).read_bytes()
            except OSError:
                raise DocumentError(409, "source_file_missing",
                                    "A stored original is missing; restore it or delete and upload the document.") from None
            if hashlib.sha256(data).hexdigest() != doc["sha256"]:
                raise DocumentError(409, "source_file_changed", "A stored original no longer matches its document.")
            extracted = validate_and_extract(doc["filename"], data, structure_aware=self.rag.chunker == "structured")
            prepared.append(({**doc, "page_count": extracted.page_count}, self._embed_chunks(doc["id"], ws, extracted)))
        self.store.replace_workspace(ws, prepared, self.embedder.name)
        self._safe_rebuild(ws)

    def _safe_rebuild(self, ws: str) -> None:
        try:
            self.rebuild_index(ws)
        except Exception:  # the FAISS file is a cache; the next search rebuilds it from SQLite
            if stats := current_chat.get():
                stats.ingestion["index_rebuild"] = "deferred"
            log.warning("index rebuild failed; cache will be rebuilt on next search")
            self.indexes.drop(ws)

    def upload(self, ws_id: str, raw_name: str | None, data: bytes) -> dict[str, Any]:
        self.workspace(ws_id)
        filename = clean_filename(raw_name)
        file_type_for(filename)
        with ingestion_stage("extraction"):
            extracted = validate_and_extract(filename, data, structure_aware=self.rag.chunker == "structured")
        if stats := current_chat.get():
            stats.ingestion["counts"].update(
                bytes=len(data), total_pages=extracted.page_count,
                text_pages=len(extracted.sections) if extracted.file_type == "pdf" else None,
                no_text_pages=extracted.page_count - len(extracted.sections) if extracted.file_type == "pdf" else None,
                sections=len(extracted.sections), characters=sum(len(s.text) for s in extracted.sections))
        sha = hashlib.sha256(data).hexdigest()
        waiting = perf_counter()
        with self._mutate:
            if stats is not None:
                stats.ingestion["stages_ms"]["lock_wait"] = (perf_counter() - waiting) * 1000
            dup = self.store.find_duplicate(ws_id, sha)
            if dup:
                raise self._dup(dup)
            doc_id = new_id()
            chunks = self._embed_chunks(doc_id, ws_id, extracted)
            path = self._path(ws_id, doc_id, extracted.file_type)
            path.parent.mkdir(parents=True, exist_ok=True)
            tmp = path.with_name(path.name + ".tmp")
            with ingestion_stage("file_write"):
                tmp.write_bytes(data)
                os.replace(tmp, path)
            try:
                with ingestion_stage("storage"):
                    doc = self.store.insert_document(
                        {"id": doc_id, "workspace_id": ws_id, "filename": filename, "file_type": extracted.file_type,
                         "size_bytes": len(data), "sha256": sha, "page_count": extracted.page_count,
                         "embedder": self.embedder.name},
                        chunks,
                    )
            except DuplicateDocument as e:
                path.unlink(missing_ok=True)
                raise self._dup(e.document_id) from None
            except Exception:
                path.unlink(missing_ok=True)
                raise
            with ingestion_stage("index_rebuild"):
                self._safe_rebuild(ws_id)
        return DocumentStore.public(doc)

    @staticmethod
    def _dup(doc_id: str) -> DocumentError:
        return DocumentError(409, "duplicate_document", "This file is already in the workspace.", document_id=doc_id)

    def _owned(self, ws_id: str, doc_id: str) -> dict[str, Any]:
        doc = self.store.get_document(doc_id)
        if doc is None or doc["workspace_id"] != ws_id:  # never reveal another workspace's documents
            raise not_found("document")
        return doc

    def list_documents(self, ws_id: str) -> list[dict[str, Any]]:
        self.workspace(ws_id)
        return [DocumentStore.public(d) for d in self.store.list_documents(ws_id)]

    def reindex(self, ws_id: str, doc_id: str) -> dict[str, Any]:
        self.workspace(ws_id)
        with self._mutate:
            doc = self._owned(ws_id, doc_id)
            path = self._path(ws_id, doc_id, doc["file_type"])
            try:
                data = path.read_bytes()
            except OSError:
                raise DocumentError(409, "source_file_missing",
                                    "The stored original is missing; delete and upload the document again.") from None
            if hashlib.sha256(data).hexdigest() != doc["sha256"]:
                raise DocumentError(409, "source_file_changed", "A stored original no longer matches its document.")
            extracted = validate_and_extract(doc["filename"], data, structure_aware=self.rag.chunker == "structured")
            chunks = self._embed_chunks(doc_id, ws_id, extracted)
            self.store.replace_chunks(doc_id, chunks, page_count=extracted.page_count, embedder=self.embedder.name)
            self._safe_rebuild(ws_id)
            return DocumentStore.public(self.store.get_document(doc_id))

    def delete(self, ws_id: str, doc_id: str) -> None:
        self.workspace(ws_id)
        with self._mutate:
            doc = self._owned(ws_id, doc_id)
            self.store.delete_document(doc_id)
            self._path(ws_id, doc_id, doc["file_type"]).unlink(missing_ok=True)
            self._safe_rebuild(ws_id)

    # ---- citations ------------------------------------------------------
    def citation(self, cit_id: str) -> dict[str, Any]:
        c = self.store.get_citation(cit_id)
        if c is None:
            raise not_found("citation")
        return c

    def session_citations(self, session_id: str) -> dict[str, Any]:
        if not self.storage.session_exists(session_id):
            raise ChatError(404, "session_not_found", "No such conversation.")
        return {"citations": self.store.session_citations(session_id)}

    # ---- document chat --------------------------------------------------
    def _inventory(self, ws_id: str) -> str:
        documents = self.store.list_documents(ws_id)
        if not documents:
            return "No files are listed in this workspace yet."
        lines = [f"Local files: {len(documents)}"]
        for doc in documents[:50]:
            status = doc["status"]
            if status == "indexed" and (doc["index_version"] != self.index_version
                                        or doc["embedder"] != self.embedder.name or not doc["chunk_count"]):
                status = "needs reindexing"
            pages = doc["page_count"]
            length = ("no fixed page count" if pages is None else
                      f"{pages} page{'s' if pages != 1 else ''}")
            name = doc["filename"]
            fence = "`" * (1 + max(map(len, re.findall(r"`+", name)), default=0))
            lines.append(f"- {fence} {name} {fence} — {length}, {status}")
        if len(documents) > 50:
            lines.append("Showing the 50 most recent files.")
        if any(doc["file_type"] == "pdf" for doc in documents):
            lines.append("\nPDF page counts don’t confirm full text coverage.")
        return "\n".join(lines)

    def _turn(self, message: str, session_id: str | None, ws_id: str) -> DocumentTurn:
        ws = self.workspace(ws_id)
        if session_id is not None and not self.storage.session_exists(session_id):
            raise ChatError(404, "session_not_found", "No such conversation.")
        # Reject a conflicting UI chat scope before any route can search or disclose files.
        name = ws["name"].casefold()
        if re.fullmatch(r"chat:[0-9a-f]{32}", name) and name != f"chat:{session_id}":
            raise not_found("workspace")
        baseline = self.rag.retrieval_strategy == "dense" and self.rag.chunker == "legacy"
        route, reply = ("documents", None) if baseline else _route(message)
        if stats := current_chat.get():
            stats.route = route
        if route == "inventory":
            return LocalTurn(message, self._inventory(ws_id))
        if reply is not None:
            return LocalTurn(message, reply)
        require_sharing_consent(self.settings, ws)
        if route in {"general", "sample_tool"}:
            return GeneralTurn([], self.settings.provider, message)
        with self._mutate:
            self._ensure_workspace(ws_id)
            query = message
            detail = None if baseline else followup_detail(message)
            if detail is not None:
                history = self.store.recent_cited_questions(
                    session_id, ws_id, self.settings.history_message_limit, self.embedder.name
                ) if session_id else []
                query = resolve_search(detail, history)
                if not query:
                    if stats := current_chat.get():
                        stats.route = "clarify"
                    return LocalTurn(message, "Which topic in your documents should I use for that question?")
            retrieved = self.retriever.retrieve(ws_id, query, TOP_K)
            hits = [h for h in retrieved if h.score >= self.retriever.min_score]
            if (stats := current_chat.get()) and hasattr(self.retriever, "diagnostics"):
                diagnostic = self.retriever.diagnostics()
                losses = {}
                for rejected in diagnostic.get("rejected", []):
                    reason = rejected["reason"]
                    losses[reason] = losses.get(reason, 0) + 1
                stats.retrieval = {"followup": detail is not None,
                                   "counts": diagnostic.get("counts", {}),
                                   "losses": losses, "stages": diagnostic.get("stages", {}),
                                   "channels": {name: channel.get("counts", {})
                                                for name, channel in diagnostic.get("channels", {}).items()},
                                   "fallback": diagnostic.get("fallback"),
                                   "service_cutoff_losses": len(retrieved) - len(hits),
                                   "selected": len(hits)}
            if hits:
                return DocumentTurn(hits, self.settings.provider, message)
            # Dense+legacy is the frozen Phase 2 behavior, deliberately retained for comparison/rollback.
            overview = detail is None and self._overview_request(message)
            if baseline or overview:
                opening = [Hit(r["id"], r["document_id"], r["filename"], r["text"], r["location"], 0.0,
                               r.get("context", ""))
                           for r in self.store.opening_chunks(ws_id, self.embedder.name, TOP_K)]
                return DocumentTurn(opening, self.settings.provider, message, overview=True)
            return DocumentTurn([], self.settings.provider, message)

    @staticmethod
    def _overview_request(message: str) -> bool:
        question = " ".join(message.casefold().split()).strip(" .?!")
        if re.search(r"\b(?:summari[sz]e|summary|overview)\b", question):
            return True
        return bool(re.fullmatch(
            r"(?:please )?(?:what (?:is|are) (?:in |inside )?(?:this |these |the |my )?"
            r"(?:files?|documents?|pdfs?)(?: about)?|"
            r"what do you see (?:in|inside) (?:this|these|the|my) (?:files?|documents?|pdfs?)|"
            r"what (?:does|do) (?:this|these|the|my) (?:files?|documents?|pdfs?) (?:contain|cover|describe))",
            question))

    def _citations(self, result: dict[str, Any], ws_id: str, turn: DocumentTurn) -> list[dict[str, Any]]:
        items = turn.citation_items()
        return self.store.add_citations(result["session_id"], result["request_id"], ws_id, items) if items else []

    def chat(self, message: str, session_id: str | None, ws_id: str) -> dict[str, Any]:
        turn = self._turn(message, session_id, ws_id)
        result = self.chat_service.chat(message, session_id, context=turn)
        result["citations"] = self._citations(result, ws_id, turn)
        return result

    def chat_stream(self, message: str, session_id: str | None, ws_id: str) -> Iterator[dict[str, Any]]:
        """Same checks as `chat`, raised eagerly; then the streamed events with citations added to `done`."""
        turn = self._turn(message, session_id, ws_id)
        events = self.chat_service.chat_stream(message, session_id, context=turn)

        def with_citations() -> Iterator[dict[str, Any]]:
            for ev in events:
                if ev["type"] == "done":
                    ev["response"]["citations"] = self._citations(ev["response"], ws_id, turn)
                yield ev

        return with_citations()
