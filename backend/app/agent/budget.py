"""Owner-approved document-turn budgets; one bounded in-flight generation."""
from concurrent.futures import ThreadPoolExecutor, TimeoutError
from contextvars import copy_context
import threading
from time import monotonic

from app.errors import ChatError

DOCUMENT_INPUT_CHARACTERS = 32_000
DOCUMENT_OUTPUT_TOKENS = 2_048
DOCUMENT_CALL_SECONDS = 60


class DocumentCalls:
    def __init__(self, timeout=DOCUMENT_CALL_SECONDS):
        self.timeout = timeout
        self._executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="document-generation")
        self._lock = threading.Lock()
        self._pending = None

    def invoke(self, function):
        deadline = monotonic() + self.timeout
        context = copy_context()

        def run():
            if monotonic() >= deadline:
                raise ChatError(504, "document_generation_timeout", "Document generation exceeded its waiting budget.")
            return context.run(function)

        with self._lock:
            if self._pending is not None and not self._pending.done():
                raise ChatError(503, "document_generation_busy", "A previous document call is still finishing. Please wait.")
            future = self._pending = self._executor.submit(run)
        try:
            return future.result(timeout=max(.001, deadline - monotonic()))
        except TimeoutError:
            future.cancel()  # only cancels work not yet started; never automatically submit another call
            raise ChatError(504, "document_generation_timeout",
                            "Document generation exceeded its waiting budget. No automatic retry was made.") from None

    def close(self):
        self._executor.shutdown(wait=False, cancel_futures=True)
