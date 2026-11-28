"""Tests of the supervisord XML-RPC client in app.services.process_manager."""

import asyncio
import socketserver
import threading
from collections.abc import Iterator
from pathlib import Path
from typing import Any
from xmlrpc.client import Fault
from xmlrpc.server import SimpleXMLRPCDispatcher, SimpleXMLRPCRequestHandler

import pytest

from app.services import process_manager
from app.services.process_manager import get_all_process_statuses, get_supervisor_proxy

# Programs declared in docker/supervisord.conf.tpl
_SUPERVISOR_PROGRAMS = {"registry", "trivy-server", "portalcrane"}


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
        """Return a RUNNING state for a declared program, BAD_NAME otherwise."""
        if name not in _SUPERVISOR_PROGRAMS:
            raise Fault(10, f"BAD_NAME: {name}")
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


def test_monitored_processes_are_supervisord_programs(
    supervisor_socket: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Every monitored name is a supervisord program: none ends in BAD_NAME."""
    monkeypatch.setattr(
        process_manager, "get_supervisor_proxy", lambda: get_supervisor_proxy(supervisor_socket)
    )
    statuses = asyncio.run(get_all_process_statuses())
    assert [s["name"] for s in statuses] == ["registry", "trivy-server", "portalcrane"]
    assert all(s["running"] and "error" not in s for s in statuses)
