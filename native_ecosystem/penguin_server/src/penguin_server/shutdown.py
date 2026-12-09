"""Shutdown requests that are safe to make from a signal handler.

A signal handler may only do something small and re-entrant: setting an event
is such a thing, taking a lock is not. So the handler sets the event, and the
thread that owns the server calls :meth:`Server.stop` when it sees the event.
"""

from __future__ import annotations

import signal
import threading
from typing import Any, Iterable


class ShutdownController:
    """A one-way flag that any thread, or a signal handler, may set."""

    def __init__(self) -> None:
        self._event = threading.Event()
        self._requests = 0

    def request(self) -> bool:
        """Ask for shutdown. Safe from a signal handler. True on the first ask."""
        first = not self._event.is_set()
        self._event.set()
        if first:
            self._requests += 1
        return first

    @property
    def requested(self) -> bool:
        return self._event.is_set()

    @property
    def requests(self) -> int:
        return self._requests

    def wait(self, timeout: float | None = None) -> bool:
        """Block until a request arrives or the timeout passes."""
        if timeout is not None and timeout < 0:
            raise ValueError("timeout must not be negative")
        return self._event.wait(timeout)

    def reset(self) -> None:
        """Clear the flag. Only for a server that has not started yet."""
        self._event.clear()
        self._requests = 0


def install_signal_handlers(
    controller: ShutdownController,
    signals: Iterable[int] | None = None,
) -> dict[int, Any]:
    """Route the given signals to ``controller.request``.

    Returns the handlers that were replaced, so a caller can restore them with
    :func:`restore_signal_handlers`. Only the main thread may install handlers.
    """
    if not isinstance(controller, ShutdownController):
        raise TypeError("controller must be a ShutdownController")
    if threading.current_thread() is not threading.main_thread():
        raise RuntimeError("signal handlers can only be installed in the main thread")
    chosen = tuple(signals) if signals is not None else (signal.SIGINT, signal.SIGTERM)
    if not chosen:
        raise ValueError("at least one signal is required")

    def _handler(signum: int, frame: object) -> None:
        controller.request()

    previous: dict[int, Any] = {}
    for number in chosen:
        previous[number] = signal.getsignal(number)
        signal.signal(number, _handler)
    return previous


def restore_signal_handlers(previous: dict[int, Any]) -> None:
    """Put back the handlers returned by :func:`install_signal_handlers`."""
    if not isinstance(previous, dict):
        raise TypeError("previous must be a mapping of signal to handler")
    for number, handler in previous.items():
        signal.signal(number, handler)
