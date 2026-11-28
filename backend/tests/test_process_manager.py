"""Tests of the supervisord XML-RPC client in app.services.process_manager."""

import socketserver
import threading
from collections.abc import Iterator
from pathlib import Path
from typing import Any
from xmlrpc.server import SimpleXMLRPCDispatcher, SimpleXMLRPCRequestHandler

import pytest

from app.services.process_manager import get_supervisor_proxy


class _UnixRequestHandler(SimpleXMLRPCRequestHandler):
    """Request handler without TCP_NODELAY, which a unix socket does not support."""

    disable_nagle_algorithm = False


class _UnixXMLRPCServer(socketserver.UnixStreamServer, SimpleXMLRPCDispatcher):
    """Minimal XML-RPC server on a unix socket, standing in for supervisord."""

    def __init__(self, path: str) -> None:
        """Bind to *path* and register the supervisor methods used by the app."""
        SimpleXMLRPCDispatcher.__init__(self, allow_none=True)
        socketserver.UnixStreamServer.__init__(self, path, _UnixRequestHandler)
        self.register_function(self._process_info, "supervisor.getProcessInfo")

    @staticmethod
    def _process_info(name: str) -> dict[str, Any]:
        """Return a RUNNING state for *name*."""
        return {"name": name, "statename": "RUNNING", "pid": 42}


@pytest.fixture
def supervisor_socket(tmp_path: Path) -> Iterator[str]:
    """Serve the fake supervisord on a unix socket for the test."""
    path = str(tmp_path / "supervisor.sock")
    server = _UnixXMLRPCServer(path)
    server.logRequests = False
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield path
    server.shutdown()
    server.server_close()


def test_proxy_calls_supervisord_on_the_unix_socket(supervisor_socket: str) -> None:
    """The proxy reaches supervisord through the unix socket, not a TCP port."""
    info = get_supervisor_proxy(supervisor_socket).supervisor.getProcessInfo("registry")
    assert info == {"name": "registry", "statename": "RUNNING", "pid": 42}
