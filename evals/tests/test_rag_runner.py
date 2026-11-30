"""Offline runner tests: no server, embeddings, downloads or model calls."""
import copy
import importlib.util
import io
import json
from pathlib import Path
import tempfile
import unittest
import sys
from contextlib import redirect_stdout
from types import SimpleNamespace
from unittest.mock import patch

import httpx

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("run_rag", ROOT / "evals/run_rag.py")
rag = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rag)


class RagRunnerTests(unittest.TestCase):
    def setUp(self):
        self.case = {
            "id": "RAG-071", "question": "One agent or many?", "expected_answer": "One agent.",
            "answerable": True, "atomic_claims": ["One agent."], "evidence": [],
            "source_refs": [{"doc_id": "PUB-11", "pdf_pages": [12, 13]}],
        }
        self.workspace = "a" * 32
        self.document = "b" * 32
        self.citation = "c" * 32

    def test_final_dataset_and_unchanged_baseline(self):
        cases, meta = rag.load_dataset()
        self.assertEqual(len(cases), 100)
        self.assertEqual(sum(c["answerable"] for c in cases), 88)
        self.assertEqual(len(meta["sources"]), 20)
        self.assertTrue(all(c["status"] == "approved" for c in cases))
        self.assertTrue(all(c["difficulty"] is None for c in cases[70:]))

    def test_local_url_rejects_external_redirect_targets_and_credentials(self):
        for url in ("https://localhost", "http://example.com", "http://user@localhost",
                    "http://localhost/path", "http://localhost?x=1", "http://localhost#fragment"):
            with self.subTest(url=url), self.assertRaises(ValueError):
                rag.local_url(url)
        self.assertEqual(rag.local_url("http://127.0.0.1:8765"), "http://127.0.0.1:8765")

    def handler(self, request):
        if request.url.path == "/api/chat":
            body = json.loads(request.content)
            self.assertEqual(body, {
                "message": self.case["question"], "use_documents": True, "workspace_id": self.workspace,
            })
            return httpx.Response(200, json={
                "message": {"content": "One agent."}, "usage": {"model": "test-model"},
                "session_id": "d" * 32, "request_id": "request-1",
                "citations": [{"id": self.citation}],
            })
        return httpx.Response(200, json={
            "id": self.citation, "workspace_id": self.workspace, "document_id": self.document,
            "status": "ok", "text": "A single-agent research system.", "location": {"page": 12},
        })

    def test_collect_sends_only_question_in_fresh_document_session(self):
        with httpx.Client(transport=httpx.MockTransport(self.handler),
                          base_url="http://localhost") as client:
            result = rag.collect_case(client, self.case, self.workspace, "test-model",
                                      {"PUB-11": self.document})
        self.assertEqual(result["answer_grade"], "pending")
        self.assertEqual(result["grounding_grade"], "pending")
        self.assertEqual(result["expected_source_coverage"], 1)
        self.assertEqual(result["citations"][0]["text"], "A single-agent research system.")

    def test_wrong_model_rejected(self):
        with httpx.Client(transport=httpx.MockTransport(self.handler),
                          base_url="http://localhost") as client:
            with self.assertRaisesRegex(ValueError, "Model changed"):
                rag.collect_case(client, self.case, self.workspace, "other-model",
                                 {"PUB-11": self.document})

    def test_live_provider_requires_explicit_live_flag(self):
        real_client = httpx.Client
        calls = []
        def handler(request):
            calls.append(request.url.path)
            return httpx.Response(200, json={
                "provider": "nim", "model": "test-model", "key_configured": True,
            })
        with tempfile.TemporaryDirectory() as folder:
            args = SimpleNamespace(out=Path(folder)/"run.json", live=False, interval=0, ids=None,
                                   base_url="http://localhost", agents_pdf=None, ostep_pdf=None,
                                   timeout=600, retries=3)
            with patch.object(rag, "prepare_sources", return_value=[]), \
                 patch.object(httpx, "Client", side_effect=lambda **kwargs: real_client(
                     transport=httpx.MockTransport(handler), **kwargs)):
                with self.assertRaisesRegex(ValueError, "provider differs"):
                    rag.run(args, [self.case], {"question_file_sha256": "test", "limitations": []})
            self.assertEqual(calls, ["/api/settings"])
            self.assertFalse(args.out.exists())

    def test_foreign_citation_rejected(self):
        def handler(request):
            response = self.handler(request)
            if request.url.path.startswith("/api/citations/"):
                data = response.json()
                data["workspace_id"] = "e" * 32
                return httpx.Response(200, json=data)
            return response
        with httpx.Client(transport=httpx.MockTransport(handler),
                          base_url="http://localhost") as client:
            with self.assertRaisesRegex(ValueError, "outside the run"):
                rag.collect_case(client, self.case, self.workspace, "test-model",
                                 {"PUB-11": self.document})

    def test_no_answer_has_no_positive_source_coverage(self):
        case = copy.deepcopy(self.case)
        case["answerable"] = False
        with httpx.Client(transport=httpx.MockTransport(self.handler),
                          base_url="http://localhost") as client:
            result = rag.collect_case(client, case, self.workspace, "test-model",
                                      {"PUB-11": self.document})
        self.assertIsNone(result["expected_source_coverage"])

    def report(self):
        return {
            "format": "rag-eval-v1", "selected_ids": ["RAG-071"], "mode": "live",
            "state": "completed", "results": [{
                "id": "RAG-071", "status": "completed",
                "answer_grade": "pending", "grounding_grade": "pending", "reviewed_by": None,
            }],
        }

    def test_pending_is_not_success_or_an_accuracy_score(self):
        with redirect_stdout(io.StringIO()) as output:
            code = rag.summary(self.report())
        self.assertEqual(code, 2)
        self.assertIn("No final accuracy score", output.getvalue())
        self.assertNotIn("pass rate", output.getvalue())

    def test_graded_failure_exit_code(self):
        report = self.report()
        report["results"][0].update(answer_grade="pass", grounding_grade="fail", reviewed_by="Owner")
        with redirect_stdout(io.StringIO()) as output:
            self.assertEqual(rag.summary(report), 1)
        self.assertIn("0/1 (0.0%)", output.getvalue())

    def test_demo_never_reports_real_model_accuracy(self):
        report = self.report()
        report["mode"] = "demo-smoke"
        report["results"][0].update(answer_grade="pass", grounding_grade="pass", reviewed_by="Owner")
        with redirect_stdout(io.StringIO()) as output:
            self.assertEqual(rag.summary(report), 0)
        self.assertIn("Demo smoke only", output.getvalue())
        self.assertNotIn("pass rate", output.getvalue())

    def test_error_and_unrun_cases_are_not_dropped(self):
        report = self.report()
        report["selected_ids"].append("RAG-072")
        report["results"] = [{"id": "RAG-071", "status": "error"}]
        with redirect_stdout(io.StringIO()) as output:
            self.assertEqual(rag.summary(report), 2)
        self.assertIn("errors 1; unrun 1", output.getvalue())

    def test_report_redaction_and_no_overwrite(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "report.json"
            report = self.report()
            report["answer"] = "nvapi-SECRET123"
            rag.save_report(path, report, create=True)
            self.assertNotIn("nvapi-", path.read_text(encoding="utf-8"))
            self.assertEqual(rag.load_report(path)["answer"], "[redacted]")
            with self.assertRaises(FileExistsError):
                rag.save_report(path, report, create=True)

    def test_invalid_grade_or_missing_reviewer_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "report.json"
            report = self.report()
            report["results"][0]["answer_grade"] = "perfect"
            rag.save_report(path, report, create=True)
            with self.assertRaisesRegex(ValueError, "Grades must"):
                rag.load_report(path)
            report["results"][0]["answer_grade"] = "pass"
            rag.save_report(path, report)
            with self.assertRaisesRegex(ValueError, "needs a reviewer"):
                rag.load_report(path)

    def test_run_uses_new_workspace_and_saves_incremental_results(self):
        real_client = httpx.Client
        calls = []
        sources = [{
            "doc_id": "PUB-11", "filename": "agents-guide.pdf", "data": b"fake PDF",
            "sha256": rag.digest(b"fake PDF"), "size_bytes": 8,
        }]
        def handler(request):
            calls.append(request.url.path)
            if request.url.path == "/api/settings":
                return httpx.Response(200, json={"provider": "demo", "model": "test-model"})
            if request.url.path == "/api/workspaces":
                return httpx.Response(201, json={"id": self.workspace})
            if request.url.path == "/api/documents":
                return httpx.Response(201, json={"id": self.document, "status": "indexed"})
            return self.handler(request)
        with tempfile.TemporaryDirectory() as folder:
            args = SimpleNamespace(out=Path(folder)/"run.json", live=False, interval=0, ids=None,
                                   base_url="http://localhost", agents_pdf=None, ostep_pdf=None,
                                   timeout=600, retries=3)
            meta = {"question_file_sha256": "test", "limitations": []}
            with patch.object(rag, "prepare_sources", return_value=sources), \
                 patch.object(httpx, "Client", side_effect=lambda **kwargs: real_client(
                     transport=httpx.MockTransport(handler), **kwargs)), redirect_stdout(io.StringIO()):
                self.assertEqual(rag.run(args, [self.case], meta), 2)
            report = rag.load_report(args.out)
            self.assertEqual(report["state"], "completed")
            self.assertEqual(report["document_ids"], {"PUB-11": self.document})
            self.assertEqual(report["results"][0]["answer_grade"], "pending")
            self.assertNotIn("data", report["sources"][0])
            self.assertFalse(any("consent" in path for path in calls))

    def test_transport_failure_is_saved_without_retry(self):
        real_client = httpx.Client
        chats = []
        def handler(request):
            if request.url.path == "/api/settings":
                return httpx.Response(200, json={"provider": "demo", "model": "test-model"})
            if request.url.path == "/api/workspaces":
                return httpx.Response(201, json={"id": self.workspace})
            chats.append(request)
            raise httpx.ReadTimeout("private provider text", request=request)
        with tempfile.TemporaryDirectory() as folder:
            args = SimpleNamespace(out=Path(folder)/"run.json", live=False, interval=0, ids=None,
                                   base_url="http://localhost", agents_pdf=None, ostep_pdf=None,
                                   timeout=600, retries=3)
            with patch.object(rag, "prepare_sources", return_value=[]), \
                 patch.object(httpx, "Client", side_effect=lambda **kwargs: real_client(
                     transport=httpx.MockTransport(handler), **kwargs)):
                with self.assertRaises(httpx.ReadTimeout):
                    rag.run(args, [self.case], {"question_file_sha256": "test", "limitations": []})
            report = rag.load_report(args.out)
            self.assertEqual(len(chats), 1)
            self.assertEqual(report["state"], "error")
            self.assertEqual(report["results"], [
                {"id": "RAG-071", "status": "error", "error": "ReadTimeout"},
            ])
            self.assertNotIn("private provider text", args.out.read_text(encoding="utf-8"))

    def test_check_is_offline(self):
        with patch.object(httpx, "Client", side_effect=AssertionError("Unexpected network")), \
             redirect_stdout(io.StringIO()):
            self.assertEqual(rag.main(["check"]), 0)

    def test_actual_demo_app_document_contract(self):
        """Exercise real routes/storage/retrieval with the offline hash embedder."""
        missing = [name for name in ("fastapi", "langgraph", "faiss", "langchain_core")
                   if importlib.util.find_spec(name) is None]
        if missing:
            self.skipTest("Full app dependencies unavailable: " + ", ".join(missing))
        sys.path.insert(0, str(ROOT / "backend"))
        from app.config import Settings
        from app.main import create_app
        from app.rag.config import RagSettings
        from fastapi.testclient import TestClient

        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            settings = Settings(
                _env_file=None, CHOTU_PROVIDER="demo", NVIDIA_API_KEY=None,
                LANGSMITH_API_KEY=None, CHOTU_LANGSMITH_ENABLED=False,
                CHOTU_DB_PATH=root / "test.sqlite3",
            )
            app = create_app(settings, callbacks=[], rag_settings=RagSettings(
                _env_file=None, CHOTU_EMBEDDER="hash", CHOTU_RAG_DIR=root / "rag",
            ))
            client = TestClient(app, base_url="http://localhost")
            data = b"A single agent can use many tools. This example is a single-agent research system."
            source = {
                "doc_id": "PUB-11", "filename": "research.txt", "data": data,
                "sha256": rag.digest(data), "size_bytes": len(data),
            }
            args = SimpleNamespace(out=root/"run.json", live=False, interval=0, ids=None,
                                   base_url="http://localhost", agents_pdf=None, ostep_pdf=None,
                                   timeout=600, retries=3)
            second = copy.deepcopy(self.case)
            second["id"] = "RAG-072"
            with patch.object(rag, "prepare_sources", return_value=[source]), \
                 patch.object(httpx, "Client", return_value=client), redirect_stdout(io.StringIO()):
                self.assertEqual(rag.run(args, [self.case, second], {
                    "question_file_sha256": "test", "limitations": [],
                }), 2)
            report = rag.load_report(args.out)
            self.assertEqual(report["state"], "completed")
            self.assertEqual(len(report["results"]), 2)
            self.assertNotEqual(report["results"][0]["session_id"], report["results"][1]["session_id"])
            self.assertTrue(all(r["citations"] for r in report["results"]))
            self.assertTrue(all(r["citations"][0]["text"] for r in report["results"]))

    def test_wrong_pdf_page_count_fails_before_network(self):
        with self.assertRaisesRegex(ValueError, "must be the supplied 30-page PDF"):
            rag.prepare_sources({"sources": [{
                "doc_id": "PUB-11", "path": None, "filename": "agents-guide.pdf",
                "sha256": None, "pdf_pages": 30,
            }]}, ROOT / "evals/fixtures/phase2/orion-handbook.pdf", None)

    def test_rate_limit_waits_then_retries(self):
        requests = []
        def handler(request):
            requests.append(request)
            if len(requests) == 1:
                return httpx.Response(429, headers={"Retry-After": "90"})
            return httpx.Response(200, json={"answer": "received"})
        with httpx.Client(transport=httpx.MockTransport(handler), base_url="http://localhost") as client, \
             patch.object(rag, "sleep") as wait, redirect_stdout(io.StringIO()):
            self.assertEqual(rag.send_question(client, {"message": "test"}, retries=3),
                             {"answer": "received"})
        self.assertEqual(len(requests), 2)
        self.assertEqual(requests[0].content, requests[1].content)
        wait.assert_called_once_with(90)

    def test_wrapped_provider_rate_limit_waits_and_retry_budget_is_bounded(self):
        requests = []
        def handler(request):
            requests.append(request)
            return httpx.Response(503, json={"error": {"code": "provider_unavailable"}})
        with httpx.Client(transport=httpx.MockTransport(handler), base_url="http://localhost") as client, \
             patch.object(rag, "sleep") as wait, redirect_stdout(io.StringIO()):
            with self.assertRaisesRegex(ValueError, "HTTP 503"):
                rag.send_question(client, {"message": "test"}, retries=2)
        self.assertEqual(len(requests), 3)
        self.assertEqual([call.args[0] for call in wait.call_args_list], [60, 120])

    def test_unrelated_server_error_does_not_retry(self):
        with httpx.Client(transport=httpx.MockTransport(lambda request: httpx.Response(
                503, json={"error": {"code": "missing_api_key"}})),
                base_url="http://localhost") as client, patch.object(rag, "sleep") as wait:
            with self.assertRaisesRegex(ValueError, "HTTP 503"):
                rag.send_question(client, {"message": "test"}, retries=3)
        wait.assert_not_called()

    def test_malformed_output_is_recorded_and_next_question_runs(self):
        calls = []
        def handler(request):
            if request.url.path == "/api/chat":
                calls.append(request)
                if len(calls) == 1:
                    return httpx.Response(502, json={"error": {"code": "malformed_model_output"}})
            return self.handler(request)
        with tempfile.TemporaryDirectory() as folder:
            args = SimpleNamespace(out=Path(folder)/"run.json", interval=0, retries=3)
            report = {
                "state": "running", "workspace_id": self.workspace, "model": "test-model",
                "document_ids": {"PUB-11": self.document}, "results": [],
                "selected_ids": ["RAG-071", "RAG-072"],
            }
            second = copy.deepcopy(self.case)
            second["id"] = "RAG-072"
            with httpx.Client(transport=httpx.MockTransport(handler), base_url="http://localhost") as client, \
                 redirect_stdout(io.StringIO()):
                rag.run_questions(client, [self.case, second], report, args)
                # A resume must skip both successes and already recorded failed attempts.
                rag.run_questions(client, [self.case, second], report, args)
            self.assertEqual(len(calls), 2)
            self.assertEqual(report["results"][0]["status"], "error")
            self.assertEqual(report["results"][0]["http_status"], 502)
            self.assertEqual(report["results"][0]["error_code"], "malformed_model_output")
            self.assertEqual(report["results"][1]["status"], "completed")

    def test_resume_reuses_workspace_and_preserves_failed_attempt(self):
        source = {"doc_id": "PUB-11", "filename": "guide.pdf", "sha256": "test", "size_bytes": 4}
        report = {
            "format": "rag-eval-v1", "state": "error", "mode": "demo-smoke",
            "provider": "demo", "model": "test-model", "base_url": "http://localhost",
            "workspace_id": self.workspace, "document_ids": {"PUB-11": self.document},
            "dataset_sha256": "test", "metadata_sha256": rag.digest(rag.META.read_bytes()),
            "sources": [source], "selected_ids": ["RAG-071", "RAG-072"],
            "request_policy": {"interval_seconds": 0, "read_timeout_seconds": 600, "retries": 3},
            "results": [{"id": "RAG-071", "status": "error", "error": "ValueError"}],
        }
        paths = []
        real_client = httpx.Client
        def handler(request):
            paths.append(request.url.path)
            if request.url.path == "/api/settings":
                return httpx.Response(200, json={"provider": "demo", "model": "test-model"})
            if request.url.path == "/api/documents":
                return httpx.Response(200, json={"documents": [{
                    "id": self.document, "filename": "guide.pdf", "size_bytes": 4, "status": "indexed",
                }]})
            return self.handler(request)
        with tempfile.TemporaryDirectory() as folder:
            args = SimpleNamespace(report=Path(folder)/"run.json", live=False,
                                   agents_pdf=None, ostep_pdf=None)
            rag.save_report(args.report, report, create=True)
            second = copy.deepcopy(self.case)
            second["id"] = "RAG-072"
            with patch.object(rag, "prepare_sources", return_value=[source]), \
                 patch.object(httpx, "Client", side_effect=lambda **kwargs: real_client(
                     transport=httpx.MockTransport(handler), **kwargs)), redirect_stdout(io.StringIO()):
                self.assertEqual(rag.resume(args, [self.case, second],
                                            {"question_file_sha256": "test"}), 2)
            saved = rag.load_report(args.report)
            self.assertEqual(saved["state"], "completed")
            self.assertEqual(saved["results"][0], report["results"][0])
            self.assertEqual(len(saved["results"]), 2)
            self.assertEqual(len(saved["continuations"]), 1)
            self.assertNotIn("/api/workspaces", paths)
            self.assertEqual(paths.count("/api/chat"), 1)

    def test_malformed_retry_after_uses_safe_backoff(self):
        for value in ("", "bad", "NaN", "inf", "-10"):
            with self.subTest(value=value):
                self.assertEqual(rag.retry_delay(httpx.Response(
                    429, headers={"Retry-After": value}), 0), 60)
        from datetime import datetime, timedelta, timezone
        from email.utils import format_datetime
        future = datetime.now(timezone.utc) + timedelta(seconds=120)
        delay = rag.retry_delay(httpx.Response(
            429, headers={"Retry-After": format_datetime(future)}), 0)
        self.assertGreater(delay, 115)
        self.assertLessEqual(delay, 120)

    def test_pdf_discovery_accepts_original_filenames(self):
        sys.path.insert(0, str(ROOT / "backend"))
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)
            (path/"Anthropic original.PDF").write_bytes(b"guide")
            (path/"My OS chapters.pdf").write_bytes(b"ostep")
            meta = {"sources": [
                {"doc_id": "PUB-11", "path": None, "filename": "agents-guide.pdf",
                 "sha256": None, "pdf_pages": 30},
                {"doc_id": "PUB-12", "path": None, "filename": "ostep-process-scheduling.pdf",
                 "sha256": None, "pdf_pages": 38},
            ]}
            def extract(name, data):
                return SimpleNamespace(page_count=30 if data == b"guide" else 38)
            with patch.object(rag, "SOURCE_DIR", path), \
                 patch("app.rag.extract.validate_and_extract", side_effect=extract):
                sources = rag.prepare_sources(meta, None, None)
            self.assertEqual([s["sha256"] for s in sources],
                             [rag.digest(b"guide"), rag.digest(b"ostep")])
            (path/"Other guide.pdf").write_bytes(b"guide")
            with patch.object(rag, "SOURCE_DIR", path), \
                 patch("app.rag.extract.validate_and_extract", side_effect=extract):
                with self.assertRaisesRegex(ValueError, "exactly one 30-page PDF"):
                    rag.prepare_sources(meta, None, None)


if __name__ == "__main__":
    unittest.main()
