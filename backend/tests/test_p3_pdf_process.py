"""Real resource enforcement plus private-worker protocol/recovery tests."""
from concurrent.futures import ThreadPoolExecutor
import json
import threading
from time import perf_counter

import pytest

from app.rag.errors import DocumentError
from app.rag import pdf_process
from tests.test_p3_conversation import revision_notes


def test_real_isolated_parser_keeps_page_coverage_and_no_credentials(monkeypatch):
    monkeypatch.setenv("NVIDIA_API_KEY", "PRIVATE_TEST_SENTINEL")
    output = pdf_process.run_bounded(b"", code="""
import json, os, sys
sys.stdin.buffer.read()
print(json.dumps({"key": os.getenv("NVIDIA_API_KEY"), "isolated": sys.flags.isolated,
                  "no_site": sys.flags.no_site}))
""")
    assert json.loads(output) == {"key": None, "isolated": 1, "no_site": 1}
    doc = pdf_process.extract_pdf(revision_notes())
    assert doc.page_count == 40 and len(doc.sections) == 38
    assert doc.no_text_pages == (9, 24)


def test_real_child_memory_limit_is_enforced_and_parent_recovers():
    output = pdf_process.run_bounded(b"", memory_bytes=128 * 1024 * 1024, code="""
import sys
sys.stdin.buffer.read()
try:
    allocation = bytearray(256 * 1024 * 1024)
except MemoryError:
    print('memory-limited')
else:
    raise AssertionError('memory limit was not applied')
""")
    assert output.strip() == b"memory-limited"
    assert pdf_process.run_bounded(b"", code="print(1)").strip() == b"1"


def test_real_timeout_terminates_worker_and_next_request_succeeds():
    started = perf_counter()
    with pytest.raises(DocumentError) as caught:
        pdf_process.run_bounded(b"", code="import time; time.sleep(10)", timeout=.1)
    assert caught.value.code == "pdf_parser_timeout" and perf_counter() - started < 5
    assert pdf_process.run_bounded(b"", code="print(1)").strip() == b"1"


def test_real_excess_output_is_bounded_before_parent_accumulates_it(monkeypatch):
    monkeypatch.setattr(pdf_process, "MAX_OUTPUT_BYTES", 1024)
    with pytest.raises(DocumentError) as caught:
        pdf_process.run_bounded(b"", code="import sys; sys.stdout.buffer.write(b'x' * 1000000)")
    assert caught.value.code == "pdf_resource_limit"
    assert pdf_process.run_bounded(b"", code="print(1)").strip() == b"1"


def test_busy_parser_does_not_create_a_second_process(monkeypatch):
    entered, release = threading.Event(), threading.Event()
    original = pdf_process.subprocess.Popen
    calls = []

    def delayed(*args, **kwargs):
        calls.append(True)
        entered.set()
        assert release.wait(5)
        return original(*args, **kwargs)

    monkeypatch.setattr(pdf_process.subprocess, "Popen", delayed)
    with ThreadPoolExecutor(max_workers=1) as pool:
        future = pool.submit(pdf_process.run_bounded, b"", code="print(1)")
        assert entered.wait(5)
        try:
            with pytest.raises(DocumentError) as caught:
                pdf_process.run_bounded(b"", code="print(2)")
            assert caught.value.code == "pdf_parser_busy" and len(calls) == 1
        finally:
            release.set()
        assert future.result(timeout=5).strip() == b"1"


def test_enforcement_failure_is_closed_and_does_not_poison_gate(monkeypatch):
    attach = pdf_process._attach_job

    def failed(*args):
        raise OSError("PRIVATE isolation detail")

    monkeypatch.setattr(pdf_process, "_attach_job", failed)
    with pytest.raises(DocumentError) as caught:
        pdf_process.run_bounded(b"never parsed")
    assert caught.value.code == "pdf_parser_unavailable" and "PRIVATE" not in str(caught.value)
    monkeypatch.setattr(pdf_process, "_attach_job", attach)
    assert pdf_process.run_bounded(b"", code="print(1)").strip() == b"1"


@pytest.mark.parametrize("payload", [
    b"invalid", b"\xff", b"[]", b"{}",
    json.dumps({"error": {"code": "unknown", "status": 422, "message": "PRIVATE"}}).encode(),
    json.dumps({"extracted": {"file_type": "pdf", "page_count": 1, "sections": [], "no_text_pages": [], "failed_pages": []}}).encode(),
])
def test_malformed_worker_responses_fail_safely(monkeypatch, payload):
    monkeypatch.setattr(pdf_process, "run_bounded", lambda *a: payload)
    with pytest.raises(DocumentError) as caught:
        pdf_process.extract_pdf(b"unused")
    assert caught.value.code == "pdf_parser_unavailable" and "PRIVATE" not in str(caught.value)


def test_child_exception_messages_are_not_returned(monkeypatch):
    payload = {"error": {"status": 422, "code": "unreadable_pdf", "message": "PRIVATE parser content"}}
    monkeypatch.setattr(pdf_process, "run_bounded", lambda *a: json.dumps(payload).encode())
    with pytest.raises(DocumentError) as caught:
        pdf_process.extract_pdf(b"unused")
    assert caught.value.code == "unreadable_pdf" and "PRIVATE" not in str(caught.value)
