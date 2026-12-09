"""The listener and one accepted connection.

The listener binds, listens with an explicit backlog, and hands out accepted
sockets without blocking. A connection reads one bounded message with an idle
timeout and a total read timeout, both enforced while reading, and writes one
bounded reply. Nothing here parses a protocol.
"""

from __future__ import annotations

import selectors
import socket
import time
from dataclasses import dataclass
from enum import Enum

from .config import ServerConfig

RECV_CHUNK = 64 * 1024


class ReadOutcome(str, Enum):
    """Why a read stopped."""

    COMPLETE = "complete"
    TOO_LARGE = "too_large"
    IDLE_TIMEOUT = "idle_timeout"
    READ_TIMEOUT = "read_timeout"
    CLOSED = "closed"


@dataclass(frozen=True)
class ReadResult:
    """The bytes read and the reason the read stopped."""

    data: bytes
    outcome: ReadOutcome

    @property
    def ok(self) -> bool:
        return self.outcome is ReadOutcome.COMPLETE


class Connection:
    """One accepted socket, with bounded reads and writes."""

    def __init__(self, sock: socket.socket, peer: tuple[str, int] | None = None):
        self._sock = sock
        self._peer = peer
        self._closed = False

    @property
    def peer(self) -> tuple[str, int] | None:
        return self._peer

    @property
    def closed(self) -> bool:
        return self._closed

    def fileno(self) -> int:
        return self._sock.fileno()

    def read_message(
        self,
        *,
        max_bytes: int,
        idle_timeout: float,
        read_timeout: float,
    ) -> ReadResult:
        """Read until the peer half-closes, the cap is passed, or time runs out.

        The idle timeout is the longest silence allowed between two reads. The
        read timeout bounds the whole read. Both are checked before each wait,
        so a slow sender cannot hold a slot past the budget.
        """
        if isinstance(max_bytes, bool) or not isinstance(max_bytes, int) or max_bytes < 1:
            raise ValueError("max_bytes must be a positive integer")
        if idle_timeout <= 0 or read_timeout <= 0:
            raise ValueError("timeouts must be greater than zero")

        chunks: list[bytes] = []
        total = 0
        deadline = time.monotonic() + read_timeout
        selector = selectors.DefaultSelector()
        try:
            selector.register(self._sock, selectors.EVENT_READ)
            while True:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    return ReadResult(b"".join(chunks), ReadOutcome.READ_TIMEOUT)
                if not selector.select(min(idle_timeout, remaining)):
                    if time.monotonic() >= deadline:
                        return ReadResult(b"".join(chunks), ReadOutcome.READ_TIMEOUT)
                    return ReadResult(b"".join(chunks), ReadOutcome.IDLE_TIMEOUT)
                try:
                    chunk = self._sock.recv(min(RECV_CHUNK, max_bytes - total + 1))
                except (BlockingIOError, InterruptedError):
                    continue
                except OSError:
                    return ReadResult(b"".join(chunks), ReadOutcome.CLOSED)
                if not chunk:
                    return ReadResult(b"".join(chunks), ReadOutcome.COMPLETE)
                total += len(chunk)
                if total > max_bytes:
                    kept = (b"".join(chunks) + chunk)[:max_bytes]
                    return ReadResult(kept, ReadOutcome.TOO_LARGE)
                chunks.append(chunk)
        finally:
            selector.close()

    def send_all(self, data: bytes | bytearray | memoryview, *, timeout: float) -> int:
        """Write every byte or raise. Returns the number of bytes written."""
        if not isinstance(data, (bytes, bytearray, memoryview)):
            raise TypeError("data must be bytes-like")
        payload = memoryview(bytes(data))
        written = 0
        self._sock.settimeout(timeout)
        try:
            while payload:
                sent = self._sock.send(payload)
                if sent == 0:
                    raise ConnectionError("the peer closed the connection")
                written += sent
                payload = payload[sent:]
        finally:
            try:
                self._sock.settimeout(None)
            except OSError:
                pass
        return written

    def close(self) -> None:
        """Close once. A second call does nothing."""
        if self._closed:
            return
        self._closed = True
        try:
            self._sock.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass
        try:
            self._sock.close()
        except OSError:
            pass

    def __enter__(self) -> "Connection":
        return self

    def __exit__(self, *exc_info: object) -> None:
        self.close()


class Listener:
    """A bound, listening socket that never blocks the caller."""

    def __init__(self, sock: socket.socket, address: tuple[str, int]):
        self._sock = sock
        self._address = address
        self._closed = False

    @classmethod
    def open(cls, config: ServerConfig) -> "Listener":
        """Bind and listen. Raises ``OSError`` when the address is not usable."""
        if not isinstance(config, ServerConfig):
            raise TypeError("config must be a ServerConfig")
        sock = socket.socket(config.family, socket.SOCK_STREAM)
        try:
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            if config.family == socket.AF_INET6:
                sock.bind((config.host, config.port, 0, 0))
            else:
                sock.bind((config.host, config.port))
            sock.listen(config.backlog)
            sock.setblocking(False)
        except OSError:
            sock.close()
            raise
        bound = sock.getsockname()
        return cls(sock, (str(bound[0]), int(bound[1])))

    @property
    def address(self) -> tuple[str, int]:
        return self._address

    @property
    def closed(self) -> bool:
        return self._closed

    def fileno(self) -> int:
        return self._sock.fileno()

    def accept(self) -> Connection | None:
        """Accept one pending connection, or return ``None`` when none waits."""
        if self._closed:
            return None
        try:
            sock, peer = self._sock.accept()
        except (BlockingIOError, InterruptedError):
            return None
        except OSError:
            return None
        return Connection(sock, (str(peer[0]), int(peer[1])))

    def close(self) -> None:
        """Stop listening. A second call does nothing."""
        if self._closed:
            return
        self._closed = True
        try:
            self._sock.close()
        except OSError:
            pass

    def __enter__(self) -> "Listener":
        return self

    def __exit__(self, *exc_info: object) -> None:
        self.close()
