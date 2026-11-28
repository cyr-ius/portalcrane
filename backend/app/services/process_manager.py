"""Access to supervisord through its XML-RPC API on a unix socket."""

import http.client
import socket
import xmlrpc.client
from typing import Any, cast

from ..config import DEFAULT_TIMEOUT, SUPERVISOR_SOCKET

# Names of the programs in docker/supervisord.conf.tpl
MONITORED_PROCESSES = ["registry", "trivy-server", "portalcrane"]


class _UnixHTTPConnection(http.client.HTTPConnection):
    """HTTP connection over a unix domain socket."""

    def __init__(self, socket_path: str, timeout: float) -> None:
        """Remember the socket path; the host name is only used in headers."""
        super().__init__("localhost", timeout=timeout)
        self.socket_path = socket_path

    def connect(self) -> None:
        """Connect to the unix socket instead of a TCP address."""
        sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        sock.settimeout(self.timeout)
        sock.connect(self.socket_path)
        self.sock = sock


class _UnixSocketTransport(xmlrpc.client.Transport):
    """XML-RPC transport that talks to a unix socket."""

    def __init__(self, socket_path: str, timeout: float) -> None:
        """Store the socket path and the timeout of each call."""
        super().__init__()
        self.socket_path = socket_path
        self.timeout = timeout

    def make_connection(self, host: Any) -> http.client.HTTPConnection:
        """Return a connection to the unix socket, whatever *host* is."""
        return _UnixHTTPConnection(self.socket_path, self.timeout)


def get_supervisor_proxy(
    socket_path: str = SUPERVISOR_SOCKET,
) -> xmlrpc.client.ServerProxy:
    """Return a synchronous XML-RPC proxy to supervisord on its unix socket."""
    return xmlrpc.client.ServerProxy(
        "http://localhost/RPC2",
        transport=_UnixSocketTransport(socket_path, DEFAULT_TIMEOUT),
    )


async def get_all_process_statuses() -> list[dict[str, Any]]:
    """Returns the status of all monitored supervised processes."""
    proxy = get_supervisor_proxy()
    statuses: list[dict[str, Any]] = []
    for name in MONITORED_PROCESSES:
        try:
            info = cast(dict[str, Any], proxy.supervisor.getProcessInfo(name))
            statuses.append(
                {
                    "name": info["name"],
                    "running": info["statename"] == "RUNNING",
                    "state": info["statename"],
                    "pid": info.get("pid"),
                    "uptime_seconds": info.get("now", 0) - info.get("start", 0)
                    if info.get("start")
                    else 0,
                }
            )
        except Exception as e:
            statuses.append({"name": name, "running": False, "error": str(e)})
    return statuses
