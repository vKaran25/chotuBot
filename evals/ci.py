"""Run deterministic checks with external sockets blocked, including background telemetry."""
from __future__ import annotations

import os
import ipaddress
import socket
from unittest.mock import patch

os.environ["PYTEST_DISABLE_PLUGIN_AUTOLOAD"] = "1"
os.environ["DEEPEVAL_TELEMETRY_OPT_OUT"] = "1"
os.environ["DEEPEVAL_DISABLE_DOTENV"] = "1"
os.environ["DEEPEVAL_FILE_SYSTEM"] = "READ_ONLY"
os.environ["HF_HUB_OFFLINE"] = "1"


def local_only(original):
    def connect(sock, address):
        # Windows implements asyncio's internal socketpair with loopback TCP.
        if sock.family == getattr(socket, "AF_UNIX", None):
            return original(sock, address)
        try:
            if ipaddress.ip_address(address[0]).is_loopback:
                return original(sock, address)
        except (ValueError, TypeError, IndexError):
            pass
        raise RuntimeError("External network disabled during deterministic evaluation checks.")
    return connect


def main():
    import pytest

    with patch.object(socket.socket, "connect", local_only(socket.socket.connect)), \
         patch.object(socket.socket, "connect_ex", local_only(socket.socket.connect_ex)):
        return pytest.main(["backend/tests", "evals/tests", "-q", "-o", "addopts="])


if __name__ == "__main__":
    raise SystemExit(main())
