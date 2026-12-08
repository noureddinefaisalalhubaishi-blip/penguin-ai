"""Running a handler in a process that can actually be stopped.

A thread cannot be killed. ``ThreadPoolExecutor.result(timeout=…)`` gives up
waiting, but the handler keeps running: it still writes the file, still spends
the CPU, and may finish long after the caller was told the call timed out. That
is not a timeout, it is a lie with a timer on it.

So a handler runs in a child process. The parent waits for its answer with a
deadline; if the deadline passes, the child is killed with SIGKILL and reaped.
Whatever the handler was doing stops, because the process that ran it no longer
exists.

What this does not do: it does not sandbox the handler. The child runs with the
owner's own permissions on the owner's own machine — the engine's scope checks
are still what keeps it inside a folder. Isolation here is about stopping work,
not about containing damage.

On a platform without ``fork`` the engine is told isolation is unavailable and
refuses a call rather than pretending a thread timeout is a stop.
"""

from __future__ import annotations

import json
import os
import select
import signal
import time
from collections.abc import Callable


class IsolationUnavailable(RuntimeError):
    """This platform cannot stop a running handler."""


class ToolTimeout(RuntimeError):
    """The handler was killed because it passed its deadline."""


class HandlerFailed(RuntimeError):
    """The handler raised; the child reports the class, never a traceback."""

    def __init__(self, kind: str, message: str) -> None:
        super().__init__(f"{kind}: {message}")
        self.kind = kind
        self.message = message


def available() -> bool:
    return hasattr(os, "fork") and hasattr(os, "waitpid") and hasattr(signal, "SIGKILL")


def run_isolated(
    handler: Callable[[dict[str, object]], str],
    arguments: dict[str, object],
    timeout: float,
) -> str:
    """Run the handler in a child, and kill the child if it overruns."""
    if not available():
        raise IsolationUnavailable(
            "This platform has no fork(), so a running tool cannot be stopped; "
            "the call was refused instead of being waited on."
        )
    read_fd, write_fd = os.pipe()
    pid = os.fork()
    if pid == 0:  # child
        code = 0
        try:
            os.close(read_fd)
            payload = json.dumps(
                {"ok": True, "output": handler(arguments)}, ensure_ascii=False
            ).encode("utf-8")
        except BaseException as error:  # noqa: BLE001 - reported to the parent
            message = (error.strerror or str(error)) if isinstance(error, OSError) else str(error)
            payload = json.dumps(
                {"ok": False, "kind": type(error).__name__, "message": message[:300]},
                ensure_ascii=False,
            ).encode("utf-8")
            code = 1
        try:
            os.write(write_fd, payload)
        finally:
            os._exit(code)

    # parent
    os.close(write_fd)
    chunks: list[bytes] = []
    deadline = time.monotonic() + timeout
    timed_out = False
    try:
        while True:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                timed_out = True
                break
            ready, _, _ = select.select([read_fd], [], [], remaining)
            if not ready:
                timed_out = True
                break
            piece = os.read(read_fd, 65536)
            if not piece:
                break
            chunks.append(piece)
    finally:
        os.close(read_fd)

    if timed_out:
        _kill(pid)
        raise ToolTimeout(f"the call passed its {timeout:.2f}s deadline and was stopped")

    _, status = os.waitpid(pid, 0)
    raw = b"".join(chunks)
    if not raw:
        raise HandlerFailed("EmptyResult", f"the handler exited with status {status}")
    try:
        message = json.loads(raw.decode("utf-8", "replace"))
    except json.JSONDecodeError:
        raise HandlerFailed("InvalidResult", "the handler sent something unreadable") from None
    if not message.get("ok"):
        raise HandlerFailed(str(message.get("kind")), str(message.get("message", "")))
    return str(message.get("output", ""))


def _kill(pid: int) -> None:
    """SIGKILL, then reap — the only way to be sure it stopped."""
    try:
        os.kill(pid, signal.SIGKILL)
    except ProcessLookupError:
        pass
    try:
        os.waitpid(pid, 0)
    except ChildProcessError:
        pass
