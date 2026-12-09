"""The bounded server: accept, refuse, bound, close.

One accept thread takes connections. Each accepted connection gets a worker
thread, but only while a slot is free: the slot count is ``max_connections``.
When every slot is busy, the new connection is accepted and closed at once, and
counted as refused. Nothing is queued without a bound.

The handler is a plain callable. It receives the bytes read from one connection
and returns the bytes to write back. The server never parses them and never
looks inside them.
"""

from __future__ import annotations

import selectors
import threading
import time
from dataclasses import dataclass
from typing import Callable, Protocol, runtime_checkable

from .config import ServerConfig
from .listener import Connection, Listener, ReadOutcome
from .shutdown import ShutdownController, install_signal_handlers
from .state import Lifecycle, ServerState

ACCEPT_POLL = 0.05


@runtime_checkable
class Handler(Protocol):
    """The seam: bytes in, bytes out. No protocol knowledge."""

    def __call__(self, data: bytes) -> bytes: ...


@dataclass(frozen=True)
class Stats:
    """A snapshot of what the server has done."""

    state: ServerState
    accepted: int
    refused: int
    completed: int
    failed: int
    active: int


class Server:
    """A bounded loopback server around a caller-supplied handler."""

    def __init__(self, handler: Callable[[bytes], bytes], config: ServerConfig | None = None):
        if not callable(handler):
            raise TypeError("handler must be callable")
        if config is None:
            config = ServerConfig()
        if not isinstance(config, ServerConfig):
            raise TypeError("config must be a ServerConfig")
        self._handler = handler
        self._config = config
        self._lifecycle = Lifecycle()
        self._shutdown = ShutdownController()
        self._listener: Listener | None = None
        self._accept_thread: threading.Thread | None = None
        self._threads: set[threading.Thread] = set()
        self._connections: set[Connection] = set()
        self._slots = threading.BoundedSemaphore(config.max_connections)
        self._lock = threading.Lock()
        self._stop_lock = threading.Lock()
        self._start_lock = threading.Lock()
        self._accepted = 0
        self._refused = 0
        self._completed = 0
        self._failed = 0

    # ------------------------------------------------------------ properties

    @property
    def config(self) -> ServerConfig:
        return self._config

    @property
    def state(self) -> ServerState:
        return self._lifecycle.state

    @property
    def address(self) -> tuple[str, int] | None:
        """The bound address, or ``None`` before the server starts."""
        listener = self._listener
        return None if listener is None else listener.address

    def stats(self) -> Stats:
        with self._lock:
            return Stats(
                state=self._lifecycle.state,
                accepted=self._accepted,
                refused=self._refused,
                completed=self._completed,
                failed=self._failed,
                active=len(self._connections),
            )

    # --------------------------------------------------------------- control

    def start(self) -> tuple[str, int]:
        """Bind, listen and start accepting. Returns the bound address."""
        with self._start_lock:
            self._lifecycle.require(ServerState.CREATED, "start")
            listener = Listener.open(self._config)
            self._listener = listener
            self._lifecycle.transition(ServerState.RUNNING)
            thread = threading.Thread(
                target=self._accept_loop,
                name="penguin-server-accept",
                daemon=True,
            )
            self._accept_thread = thread
            thread.start()
            return listener.address

    def request_shutdown(self) -> bool:
        """Ask the server to stop. Safe from a signal handler."""
        return self._shutdown.request()

    def wait(self, timeout: float | None = None) -> bool:
        """Block until shutdown is requested. True when it was."""
        return self._shutdown.wait(timeout)

    def install_signal_handlers(self, signals: object = None) -> dict[int, object]:
        """Route SIGINT and SIGTERM to :meth:`request_shutdown`."""
        return install_signal_handlers(self._shutdown, signals)  # type: ignore[arg-type]

    def stop(self, deadline: float | None = None) -> None:
        """Stop accepting, drain in-flight work, close everything.

        Safe to call twice, and safe to call on a server that never started.
        Not safe to call from a signal handler: use :meth:`request_shutdown`
        there, then call this from the thread that owns the server.
        """
        wait_for = self._config.shutdown_deadline if deadline is None else deadline
        if isinstance(wait_for, bool) or not isinstance(wait_for, (int, float)):
            raise ValueError("deadline must be a number of seconds")
        if wait_for < 0:
            raise ValueError("deadline must not be negative")

        with self._stop_lock:
            state = self._lifecycle.state
            if state is ServerState.STOPPED:
                return
            self._shutdown.request()
            if state is ServerState.CREATED:
                self._lifecycle.transition(ServerState.STOPPED)
                return
            if state is ServerState.RUNNING:
                self._lifecycle.transition(ServerState.STOPPING)

            listener = self._listener
            if listener is not None:
                listener.close()
            thread = self._accept_thread
            if thread is not None and thread is not threading.current_thread():
                thread.join(timeout=wait_for)

            limit = time.monotonic() + wait_for
            while True:
                with self._lock:
                    alive = [item for item in self._threads if item.is_alive()]
                if not alive:
                    break
                remaining = limit - time.monotonic()
                if remaining <= 0:
                    self._close_active()
                    break
                alive[0].join(timeout=min(remaining, 0.05))

            self._close_active()
            self._lifecycle.transition(ServerState.STOPPED)

    # ---------------------------------------------------------------- worker

    def _accept_loop(self) -> None:
        listener = self._listener
        if listener is None:  # pragma: no cover - start sets it first
            return
        selector = selectors.DefaultSelector()
        try:
            selector.register(listener.fileno(), selectors.EVENT_READ)
        except (OSError, ValueError):  # pragma: no cover - closed at once
            selector.close()
            return
        try:
            while not self._shutdown.requested:
                try:
                    ready = selector.select(ACCEPT_POLL)
                except (OSError, ValueError):
                    break
                if not ready:
                    continue
                connection = listener.accept()
                if connection is None:
                    if listener.closed:
                        break
                    continue
                self._dispatch(connection)
        finally:
            selector.close()

    def _dispatch(self, connection: Connection) -> None:
        if not self._slots.acquire(blocking=False):
            with self._lock:
                self._refused += 1
            connection.close()
            return
        with self._lock:
            self._accepted += 1
            self._connections.add(connection)
        thread = threading.Thread(
            target=self._serve,
            args=(connection,),
            name="penguin-server-connection",
            daemon=True,
        )
        with self._lock:
            self._threads.add(thread)
        thread.start()

    def _serve(self, connection: Connection) -> None:
        try:
            result = connection.read_message(
                max_bytes=self._config.max_request_bytes,
                idle_timeout=self._config.idle_timeout,
                read_timeout=self._config.read_timeout,
            )
            if result.outcome is not ReadOutcome.COMPLETE:
                self._count_failure()
                return
            try:
                output = self._handler(result.data)
            except Exception:
                # A handler bug closes this connection. The payload is not
                # logged, echoed or kept.
                self._count_failure()
                return
            if not isinstance(output, (bytes, bytearray, memoryview)):
                self._count_failure()
                return
            payload = bytes(output)
            if len(payload) > self._config.max_response_bytes:
                self._count_failure()
                return
            try:
                connection.send_all(payload, timeout=self._config.write_timeout)
            except (OSError, ConnectionError):
                self._count_failure()
                return
            with self._lock:
                self._completed += 1
        finally:
            connection.close()
            with self._lock:
                self._connections.discard(connection)
                self._threads.discard(threading.current_thread())
            self._slots.release()

    def _count_failure(self) -> None:
        with self._lock:
            self._failed += 1

    def _close_active(self) -> None:
        with self._lock:
            active = tuple(self._connections)
        for connection in active:
            connection.close()
