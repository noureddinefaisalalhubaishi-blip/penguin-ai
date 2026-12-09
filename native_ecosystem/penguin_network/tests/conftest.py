"""Test setup: a real loopback HTTP server, and a client allowed to reach it.

The server is a plain socket server, not a framework. It answers a small set of
paths with the shapes the tests need: a normal body, duplicate headers, a large
body, a slow body, redirects, a bad status line and a truncated body. It binds
port 0 on 127.0.0.1 and is always shut down by the fixture.
"""

import socket
import socketserver
import sys
import threading
import time
from pathlib import Path

import pytest

_SRC = Path(__file__).resolve().parents[1] / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from penguin_network import Client, ClientConfig, DestinationPolicy  # noqa: E402


class _Handler(socketserver.StreamRequestHandler):
    def handle(self):
        line = self.rfile.readline(65536)
        if not line:
            return
        parts = line.decode("latin-1").strip().split(" ")
        method = parts[0] if parts else ""
        target = parts[1] if len(parts) > 1 else "/"
        headers = {}
        while True:
            raw = self.rfile.readline(65536)
            if raw in (b"\r\n", b"\n", b""):
                break
            name, _, value = raw.decode("latin-1").partition(":")
            headers[name.strip().lower()] = value.strip()
        try:
            length = int(headers.get("content-length", "0") or 0)
        except ValueError:
            length = 0
        body = self.rfile.read(length) if length > 0 else b""
        self.server.seen.append(
            {"method": method, "target": target, "headers": headers, "body": body}
        )
        path, _, query = target.partition("?")
        self._route(path, query, method, headers, body)

    # ------------------------------------------------------------- responses

    def _send(self, status, body, headers=(), reason="OK"):
        head = [f"HTTP/1.1 {status} {reason}\r\n"]
        for name, value in headers:
            head.append(f"{name}: {value}\r\n")
        head.append("\r\n")
        self.wfile.write("".join(head).encode("latin-1") + body)
        self.wfile.flush()

    def _route(self, path, query, method, headers, body):
        if path == "/text":
            self._send(200, b"hello world", [("Content-Type", "text/plain")])
        elif path == "/echo":
            self._send(
                200,
                body,
                [
                    ("Content-Type", "application/octet-stream"),
                    ("X-Method", method),
                    ("X-Target", path),
                ],
            )
        elif path == "/dup":
            self._send(
                200,
                b"dup",
                [("X-Tag", "one"), ("X-Tag", "two"), ("Content-Type", "text/plain")],
            )
        elif path == "/latin1":
            self._send(
                200,
                b"caf\xe9",
                [("Content-Type", "text/plain; charset=iso-8859-1")],
            )
        elif path == "/nonutf8":
            self._send(200, b"\xff\xfe\x00abc", [("Content-Type", "text/plain")])
        elif path == "/big":
            size = int(query.split("=")[1]) if "=" in query else 100
            self._send(
                200,
                b"x" * size,
                [("Content-Type", "application/octet-stream")],
            )
        elif path == "/big-nolength":
            size = int(query.split("=")[1]) if "=" in query else 100
            self.wfile.write(b"HTTP/1.1 200 OK\r\nConnection: close\r\n\r\n")
            self.wfile.write(b"x" * size)
            self.wfile.flush()
        elif path == "/slow":
            delay = float(query.split("=")[1]) if "=" in query else 1.0
            time.sleep(delay)
            self._send(200, b"late", [("Content-Type", "text/plain")])
        elif path == "/redirect":
            location = query.split("=", 1)[1] if "=" in query else "/text"
            self._send(302, b"", [("Location", location)], reason="Found")
        elif path == "/redirect303":
            location = query.split("=", 1)[1] if "=" in query else "/text"
            self._send(303, b"", [("Location", location)], reason="See Other")
        elif path == "/loop":
            self._send(302, b"", [("Location", "/loop")], reason="Found")
        elif path == "/nolocation":
            self._send(302, b"", [], reason="Found")
        elif path == "/badstatus":
            self.wfile.write(b"BOGUS\r\n\r\n")
            self.wfile.flush()
        elif path == "/truncated":
            self.wfile.write(
                b"HTTP/1.1 200 OK\r\nContent-Length: 100\r\n\r\nshort"
            )
            self.wfile.flush()
        else:
            self._send(404, b"not found", [("Content-Type", "text/plain")], reason="Not Found")


class _Server(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True

    def __init__(self, address):
        super().__init__(address, _Handler)
        self.seen = []


@pytest.fixture
def http_server():
    server = _Server(("127.0.0.1", 0))
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield server
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2.0)


@pytest.fixture
def base_url(http_server):
    host, port = http_server.server_address[:2]
    return f"http://{host}:{port}"


def loopback_policy(**overrides):
    settings = {
        "schemes": ("http",),
        "allow_loopback": True,
        "allow_ip_literals": True,
    }
    settings.update(overrides)
    return DestinationPolicy(**settings)


@pytest.fixture
def client():
    config = ClientConfig(
        policy=loopback_policy(),
        connect_timeout=2.0,
        read_timeout=2.0,
        total_timeout=5.0,
    )
    return Client(config)


def free_port():
    """A port that nothing listens on, for the connect-failure test."""
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]
