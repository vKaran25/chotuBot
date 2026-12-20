"""Request-local chat measurements. Never retain prompts, bodies or exception messages."""
from contextvars import ContextVar
from contextlib import contextmanager
from dataclasses import dataclass, field
from time import perf_counter

from app.storage import new_id


@dataclass
class ChatRequestStats:
    request_id: str = field(default_factory=new_id)
    started: float = field(default_factory=perf_counter)
    route: str = "unresolved"
    source: str = "none"
    provider_calls: int = 0
    tokens: int | None = None
    error_code: str | None = None
    first_delta_ms: int | None = None
    retrieval: dict | None = None
    ingestion: dict = field(default_factory=lambda: {"stages_ms": {}, "counts": {}})

    def elapsed_ms(self):
        return int((perf_counter() - self.started) * 1000)


# A shared per-request object crosses sync route, graph and stream worker boundaries.
current_chat: ContextVar[ChatRequestStats | None] = ContextVar("current_chat", default=None)


@contextmanager
def ingestion_stage(name):
    stats = current_chat.get()
    started = perf_counter()
    try:
        yield
    finally:
        if stats is not None:
            stages = stats.ingestion["stages_ms"]
            stages[name] = stages.get(name, 0) + (perf_counter() - started) * 1000


class ChatDiagnostics:
    def __init__(self, app, records, upload_records=None):
        self.app = app
        self.records = records
        self.upload_records = upload_records

    async def __call__(self, scope, receive, send):
        upload = scope.get("path") == "/api/documents" and self.upload_records is not None
        if scope["type"] != "http" or scope["method"] != "POST" or (scope["path"] != "/api/chat" and not upload):
            return await self.app(scope, receive, send)

        stats = ChatRequestStats()
        if upload:
            stats.route = "upload"
        token = current_chat.set(stats)
        status = 500
        disconnected = completed = False

        async def read():
            nonlocal disconnected
            event = await receive()
            if event["type"] == "http.disconnect" and not completed:
                disconnected = True
            return event

        async def write(event):
            nonlocal status, disconnected, completed
            if event["type"] == "http.response.start":
                status = event["status"]
                event.setdefault("headers", []).append((b"x-request-id", stats.request_id.encode("ascii")))
            try:
                await send(event)
            except OSError:
                disconnected = True
                raise
            if event["type"] == "http.response.body" and not event.get("more_body", False):
                completed = True

        try:
            await self.app(scope, read, write)
        finally:
            current_chat.reset(token)
            error = stats.error_code
            if disconnected:
                error = "client_disconnected"
            elif not completed:
                error = "internal_error"
            elif status >= 400 and not error:
                error = f"http_{status}"
            record = {
                "request_id": stats.request_id, "route": stats.route, "source": stats.source,
                "provider_calls": stats.provider_calls, "tokens": stats.tokens,
                "http_status": status, "error_code": error, "outcome": "error" if error else "ok",
                "first_delta_ms": stats.first_delta_ms, "total_ms": stats.elapsed_ms(),
                "retrieval": stats.retrieval,
                "ingestion": stats.ingestion if upload else None,
            }
            try:
                (self.upload_records if upload else self.records).append(record)
            except Exception:
                # Diagnostics must never replace a response or mask the original failure.
                pass
