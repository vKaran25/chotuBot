"""Bounded PDF parser process. No models, credentials or original-file writes in the child."""
from __future__ import annotations

import os
from pathlib import Path
import sys
import sysconfig
import json
import signal
import subprocess
import threading
from time import monotonic

from app.rag.config import MAX_EXTRACTED_CHARACTERS, MAX_FILE_BYTES, MAX_PDF_PAGES, PDF_PARSER_MEMORY_BYTES, PDF_PARSER_SECONDS
from app.rag.errors import DocumentError

_PARSER = threading.BoundedSemaphore(1)
_ENTRY = "import runpy; runpy.run_module('app.rag.pdf_worker', run_name='__main__')"
MAX_OUTPUT_BYTES = MAX_EXTRACTED_CHARACTERS * 6 + 512 * 1024  # JSON control-character escaping


def _attach_job(pid, memory_bytes):
    if os.name == "nt":
        from app.rag.process_limits import WindowsParserJob
        return WindowsParserJob(pid, memory_bytes)
    return None


def python_command(code: str) -> list[str]:
    # Windows venv python.exe can be a redirector. Launch the real interpreter so
    # the process receiving the memory limit is the process that parses the PDF.
    executable = getattr(sys, "_base_executable", None) or sys.executable
    paths = list(dict.fromkeys([
        str(Path(__file__).resolve().parents[2]),
        sysconfig.get_path("purelib"), sysconfig.get_path("platlib"),
    ]))
    bootstrap = f"import sys; sys.path[:0] = {paths!r};\n" + code
    return [executable, "-I", "-S", "-c", bootstrap]


def run_bounded(data: bytes, *, code: str | None = None, timeout: float = PDF_PARSER_SECONDS,
                memory_bytes: int = PDF_PARSER_MEMORY_BYTES) -> bytes:
    if len(data) > MAX_FILE_BYTES:
        raise DocumentError(413, "file_too_large", "The file is larger than 10 MB.")
    if not _PARSER.acquire(blocking=False):
        raise DocumentError(503, "pdf_parser_busy", "The local PDF parser is busy. Please retry this file.")
    process = job = None
    threads = []
    try:
        code = _ENTRY if code is None else code
        if os.name not in {"nt", "posix"}:
            raise OSError("resource enforcement unsupported")
        if os.name == "posix":
            code = f"import resource; resource.setrlimit(resource.RLIMIT_AS, ({memory_bytes}, {memory_bytes}));\n" + code
        env = {name: os.environ[name] for name in ("SYSTEMROOT", "WINDIR", "TEMP", "TMP", "PATH") if name in os.environ}
        env.update(CHOTU_DISABLE_DOTENV="1", HF_HUB_OFFLINE="1", LANGSMITH_TRACING="false", LANGCHAIN_TRACING_V2="false")
        deadline = monotonic() + timeout
        process = subprocess.Popen(python_command(code), stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                   stderr=subprocess.DEVNULL, env=env,
                                   **({"start_new_session": True} if os.name == "posix" else {}))
        job = _attach_job(process.pid, memory_bytes)
        output = []
        pipe_errors = []

        def write_input():
            try:
                process.stdin.write(data)
                process.stdin.close()
            except (OSError, ValueError):
                pass  # an early child exit is classified below

        def read_output():
            try:
                output.append(process.stdout.read(MAX_OUTPUT_BYTES + 1))
                if len(output[0]) > MAX_OUTPUT_BYTES:
                    process.kill()
            except (OSError, ValueError):
                pipe_errors.append(True)

        for function in (write_input, read_output):
            thread = threading.Thread(target=function, daemon=True)
            threads.append(thread)
            thread.start()
        process.wait(timeout=max(.001, deadline - monotonic()))
        for thread in threads:
            thread.join(timeout=max(.001, deadline - monotonic()))
            if thread.is_alive():
                raise subprocess.TimeoutExpired(process.args, timeout)
        if output and len(output[0]) > MAX_OUTPUT_BYTES:
            raise DocumentError(413, "pdf_resource_limit", "The PDF parser output exceeded its budget.")
        if pipe_errors or not output:
            raise OSError("parser pipe failed")
        if process.returncode != 0:
            raise DocumentError(503, "pdf_parser_unavailable", "The isolated PDF parser stopped unexpectedly.")
        return output[0]
    except subprocess.TimeoutExpired:
        raise DocumentError(503, "pdf_parser_timeout", "The PDF parser exceeded its time budget. Please try a smaller file.") from None
    except OSError:
        raise DocumentError(503, "pdf_parser_unavailable", "PDF resource isolation could not be established.") from None
    finally:
        if job is not None:
            job.close()  # also kills descendants before waiting on inherited pipe handles
        if process is not None and process.poll() is None:
            if os.name == "posix":
                try:
                    os.killpg(process.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
            else:
                process.kill()
            process.wait()
        for thread in threads:
            thread.join(timeout=1)
        if process is not None:
            for pipe in (process.stdin, process.stdout):
                if pipe is not None:
                    pipe.close()
        _PARSER.release()


def extract_pdf(data: bytes):
    from app.rag.extract import Extracted, Section

    try:
        payload = json.loads(run_bounded(data))
        if "error" in payload:
            error = payload["error"]
            allowed = {"unreadable_pdf": 422, "no_extractable_text": 422, "document_limit_exceeded": 413,
                       "file_too_large": 413, "pdf_resource_limit": 413, "pdf_parser_unavailable": 503}
            if error.get("code") not in allowed or error.get("status") != allowed[error["code"]]:
                raise ValueError
            messages = {
                "unreadable_pdf": "The PDF could not be read or is password-protected.",
                "no_extractable_text": "The PDF has no text layer (scanned PDFs are not supported).",
                "document_limit_exceeded": "The PDF exceeded an approved extraction limit.",
                "file_too_large": "The file is larger than 10 MB.",
                "pdf_resource_limit": "The PDF parser exceeded its memory budget.",
                "pdf_parser_unavailable": "The isolated PDF parser failed.",
            }
            raise DocumentError(error["status"], error["code"], messages[error["code"]])
        doc = payload["extracted"]
        total = doc["page_count"]
        if isinstance(total, bool) or not isinstance(total, int) or not 1 <= total <= MAX_PDF_PAGES or doc["file_type"] != "pdf":
            raise ValueError
        sections = []
        seen = set()
        characters = 0
        for row in doc["sections"]:
            page = row["location"]["page"]
            if (isinstance(page, bool) or not isinstance(page, int) or page not in range(1, total + 1)
                    or page in seen or row["location"] != {"page": page} or row["key"] != f"p{page}"
                    or row["base_line"] != 0 or not isinstance(row["text"], str) or not row["text"].strip()):
                raise ValueError
            seen.add(page)
            characters += len(row["text"])
            if characters > MAX_EXTRACTED_CHARACTERS:
                raise ValueError
            sections.append(Section(row["key"], row["text"], 0, {"page": page}))
        for field in ("no_text_pages", "failed_pages"):
            values = doc[field]
            if (not isinstance(values, list) or any(isinstance(page, bool) or not isinstance(page, int)
                                                   or page not in range(1, total + 1) or page in seen for page in values)
                    or values != sorted(set(values))):
                raise ValueError
            seen.update(values)
        if (not sections or seen != set(range(1, total + 1))
                or [s.location["page"] for s in sections] != sorted(s.location["page"] for s in sections)):
            raise ValueError
        return Extracted("pdf", sections, total, tuple(doc["no_text_pages"]), tuple(doc["failed_pages"]))
    except DocumentError:
        raise
    except (ValueError, TypeError, KeyError, AttributeError, RecursionError):
        raise DocumentError(503, "pdf_parser_unavailable", "The isolated PDF parser returned invalid metadata.") from None
