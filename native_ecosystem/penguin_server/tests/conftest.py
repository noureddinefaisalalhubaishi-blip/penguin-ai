"""Test setup: import ``src/`` and provide a server that always stops."""

import sys
from pathlib import Path

import pytest

_SRC = Path(__file__).resolve().parents[1] / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from penguin_server import Server, ServerConfig  # noqa: E402


@pytest.fixture
def server_factory():
    """Build started servers on port 0 and stop every one of them."""
    created = []

    def make(handler, **overrides):
        settings = {
            "port": 0,
            "idle_timeout": 0.5,
            "read_timeout": 2.0,
            "write_timeout": 2.0,
            "shutdown_deadline": 2.0,
        }
        settings.update(overrides)
        server = Server(handler, ServerConfig(**settings))
        server.start()
        created.append(server)
        return server

    yield make

    for server in created:
        server.stop(deadline=2.0)
