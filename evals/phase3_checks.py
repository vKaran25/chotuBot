"""Ordinary application + synthetic P3 checks only; deliberately excludes golden evaluation tests."""
from __future__ import annotations

import os
from pathlib import Path
import socket
import tempfile
from unittest.mock import patch


def main():
    root = Path(__file__).resolve().parents[1]
    work = root / ".p3-work"
    work.mkdir(exist_ok=True)
    os.environ.update({
        "CHOTU_DISABLE_DOTENV": "1", "CHOTU_PROVIDER": "demo", "CHOTU_EMBEDDER": "hash",
        "CHOTU_CHUNKER": "legacy", "CHOTU_RETRIEVAL_STRATEGY": "dense",
        "CHOTU_DB_PATH": str(work / "unused-default.sqlite3"),
        "CHOTU_LANGSMITH_ENABLED": "false", "LANGSMITH_API_KEY": "",
        "NVIDIA_API_KEY": "nvapi-DUMMY-TEST-KEY-0000000000", "CHOTU_TEST_REAL_EMBEDDER": "0",
        "CHOTU_P3_LOCAL_MODELS": "0",
        "PYTEST_DISABLE_PLUGIN_AUTOLOAD": "1", "DEEPEVAL_DISABLE_DOTENV": "1",
        "DEEPEVAL_TELEMETRY_OPT_OUT": "1", "DEEPEVAL_FILE_SYSTEM": "READ_ONLY", "HF_HUB_OFFLINE": "1",
    })
    from evals.ci import local_only
    import pytest
    temporary = tempfile.mkdtemp(prefix="checks-", dir=work)
    with patch.object(socket.socket, "connect", local_only(socket.socket.connect)), \
         patch.object(socket.socket, "connect_ex", local_only(socket.socket.connect_ex)):
        return pytest.main([str(root / "backend/tests"), str(root / "evals/tests/test_phase3_smoke.py"),
                            "--ignore=" + str(root / "backend/tests/test_evals.py"),
                            "--basetemp=" + temporary, "-q", "-o", "addopts=", "-p", "no:cacheprovider",
                            "--junitxml=" + str(work / "checks.xml")])


if __name__ == "__main__":
    raise SystemExit(main())
