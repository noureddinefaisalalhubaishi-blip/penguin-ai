"""PENGUIN SERVER — the native bounded connection server.

It owns the process lifecycle and the connection handling: accept, refuse,
bound, close. It decides how many connections may be open at once and what
happens to the ones that may not. It does not decide what a request means and
it does not validate a payload: it hands raw bytes to a caller-supplied handler
and writes back what the handler returns.

Standard library only. No socket is opened until ``Server.start`` is called, and
the default bind address is loopback.
"""

from .config import (
    DEFAULT_BACKLOG,
    DEFAULT_HOST,
    DEFAULT_IDLE_TIMEOUT,
    DEFAULT_MAX_CONNECTIONS,
    DEFAULT_MAX_REQUEST_BYTES,
    DEFAULT_MAX_RESPONSE_BYTES,
    DEFAULT_PORT,
    DEFAULT_READ_TIMEOUT,
    DEFAULT_SHUTDOWN_DEADLINE,
    DEFAULT_WRITE_TIMEOUT,
    LOOPBACK_HOSTS,
    MAX_CONNECTIONS_LIMIT,
    MAX_REQUEST_BYTES_LIMIT,
    MAX_RESPONSE_BYTES_LIMIT,
    MAX_TIMEOUT,
    ConfigError,
    ServerConfig,
    is_loopback_host,
    normalise_host,
)
from .listener import Connection, Listener, ReadOutcome, ReadResult
from .server import Handler, Server, Stats
from .shutdown import (
    ShutdownController,
    install_signal_handlers,
    restore_signal_handlers,
)
from .state import ALLOWED_TRANSITIONS, Lifecycle, ServerState, StateError

__version__ = "0.1.0"

__all__ = [
    "Server",
    "ServerConfig",
    "ServerState",
    "StateError",
    "Lifecycle",
    "ALLOWED_TRANSITIONS",
    "Handler",
    "Stats",
    "Listener",
    "Connection",
    "ReadOutcome",
    "ReadResult",
    "ShutdownController",
    "install_signal_handlers",
    "restore_signal_handlers",
    "ConfigError",
    "is_loopback_host",
    "normalise_host",
    "DEFAULT_HOST",
    "DEFAULT_PORT",
    "DEFAULT_BACKLOG",
    "DEFAULT_MAX_CONNECTIONS",
    "DEFAULT_IDLE_TIMEOUT",
    "DEFAULT_READ_TIMEOUT",
    "DEFAULT_WRITE_TIMEOUT",
    "DEFAULT_MAX_REQUEST_BYTES",
    "DEFAULT_MAX_RESPONSE_BYTES",
    "DEFAULT_SHUTDOWN_DEADLINE",
    "MAX_CONNECTIONS_LIMIT",
    "MAX_REQUEST_BYTES_LIMIT",
    "MAX_RESPONSE_BYTES_LIMIT",
    "MAX_TIMEOUT",
    "LOOPBACK_HOSTS",
]
