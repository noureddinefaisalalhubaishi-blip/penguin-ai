"""Configuration for the bounded listener.

Every value here is checked once, at construction. A configuration that cannot
be honoured is refused with a :class:`ConfigError` before a socket exists, and
the message names the field and the rule, never the offending value.
"""

from __future__ import annotations

import ipaddress
import math
from dataclasses import dataclass

DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 0
DEFAULT_BACKLOG = 64
DEFAULT_MAX_CONNECTIONS = 32
DEFAULT_IDLE_TIMEOUT = 5.0
DEFAULT_READ_TIMEOUT = 15.0
DEFAULT_WRITE_TIMEOUT = 5.0
DEFAULT_MAX_REQUEST_BYTES = 64 * 1024
DEFAULT_MAX_RESPONSE_BYTES = 1024 * 1024
DEFAULT_SHUTDOWN_DEADLINE = 5.0

MAX_CONNECTIONS_LIMIT = 1024
MAX_REQUEST_BYTES_LIMIT = 16 * 1024 * 1024
MAX_RESPONSE_BYTES_LIMIT = 16 * 1024 * 1024
MAX_TIMEOUT = 3600.0

LOOPBACK_HOSTS = ("127.0.0.1", "::1", "localhost")


class ConfigError(ValueError):
    """A configuration value cannot be honoured."""


def is_loopback_host(host: object) -> bool:
    """True for a loopback literal or ``localhost``. Never resolves a name."""
    if not isinstance(host, str):
        return False
    text = host.strip().lower()
    if text == "localhost":
        return True
    try:
        return ipaddress.ip_address(text).is_loopback
    except ValueError:
        return False


def normalise_host(host: object) -> str:
    """Return the address to bind, refusing anything that is not a literal.

    A name other than ``localhost`` is refused instead of resolved: resolving
    would be a network call, and this package makes none.
    """
    if not isinstance(host, str):
        raise ConfigError("host must be text")
    text = host.strip()
    if not text or any(char.isspace() for char in text) or "\x00" in text:
        raise ConfigError("host must be a bind address without spaces")
    if text.lower() == "localhost":
        return DEFAULT_HOST
    try:
        ipaddress.ip_address(text)
    except ValueError:
        raise ConfigError("host must be a literal address or 'localhost'") from None
    return text


def _check_int(name: str, value: object, low: int, high: int) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise ConfigError(f"{name} must be an integer")
    if value < low or value > high:
        raise ConfigError(f"{name} must be between {low} and {high}")
    return value


def _check_seconds(name: str, value: object, *, allow_zero: bool) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ConfigError(f"{name} must be a number of seconds")
    number = float(value)
    if not math.isfinite(number):
        raise ConfigError(f"{name} must be finite")
    if number < 0 or (number == 0 and not allow_zero):
        raise ConfigError(f"{name} must be greater than zero")
    if number > MAX_TIMEOUT:
        raise ConfigError(f"{name} must be at most {MAX_TIMEOUT} seconds")
    return number


@dataclass(frozen=True)
class ServerConfig:
    """The bounds a server is built with.

    The default host is loopback. Binding anywhere else needs
    ``allow_non_loopback=True``, which is a named decision, not a default.
    """

    host: str = DEFAULT_HOST
    port: int = DEFAULT_PORT
    backlog: int = DEFAULT_BACKLOG
    max_connections: int = DEFAULT_MAX_CONNECTIONS
    idle_timeout: float = DEFAULT_IDLE_TIMEOUT
    read_timeout: float = DEFAULT_READ_TIMEOUT
    write_timeout: float = DEFAULT_WRITE_TIMEOUT
    max_request_bytes: int = DEFAULT_MAX_REQUEST_BYTES
    max_response_bytes: int = DEFAULT_MAX_RESPONSE_BYTES
    shutdown_deadline: float = DEFAULT_SHUTDOWN_DEADLINE
    allow_non_loopback: bool = False

    def __post_init__(self) -> None:
        host = normalise_host(self.host)
        if not is_loopback_host(host) and not self.allow_non_loopback:
            raise ConfigError(
                "host is not loopback; set allow_non_loopback to bind it"
            )
        if not isinstance(self.allow_non_loopback, bool):
            raise ConfigError("allow_non_loopback must be a boolean")
        object.__setattr__(self, "host", host)
        _check_int("port", self.port, 0, 65535)
        _check_int("backlog", self.backlog, 1, 65535)
        _check_int("max_connections", self.max_connections, 1, MAX_CONNECTIONS_LIMIT)
        _check_int(
            "max_request_bytes", self.max_request_bytes, 1, MAX_REQUEST_BYTES_LIMIT
        )
        _check_int(
            "max_response_bytes", self.max_response_bytes, 1, MAX_RESPONSE_BYTES_LIMIT
        )
        object.__setattr__(
            self, "idle_timeout", _check_seconds("idle_timeout", self.idle_timeout, allow_zero=False)
        )
        object.__setattr__(
            self, "read_timeout", _check_seconds("read_timeout", self.read_timeout, allow_zero=False)
        )
        object.__setattr__(
            self, "write_timeout", _check_seconds("write_timeout", self.write_timeout, allow_zero=False)
        )
        object.__setattr__(
            self,
            "shutdown_deadline",
            _check_seconds("shutdown_deadline", self.shutdown_deadline, allow_zero=True),
        )
        if self.read_timeout < self.idle_timeout:
            # The total read budget must be able to contain one idle window.
            raise ConfigError("read_timeout must be at least idle_timeout")

    @property
    def is_loopback(self) -> bool:
        return is_loopback_host(self.host)

    @property
    def family(self) -> int:
        """The socket family implied by the bind address."""
        import socket

        return socket.AF_INET6 if ":" in self.host else socket.AF_INET
