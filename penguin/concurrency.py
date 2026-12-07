"""One lock per database file, shared by every module that writes.

The database is opened once and shared between FastAPI's worker threads, and
``sqlite3`` is not safe for concurrent use of one connection: two threads
entering ``with connection`` interleave their transactions and one of them ends
up committing nothing. ``check_same_thread=False`` only silences the guard; it
does not make the connection thread-safe.

So every write in PENGUIN goes through the lock this module hands out, and the
lock is attached to the existing ``Database`` object instead of changing its
class — no edit to ``penguin/storage/db.py`` and no schema change.

The lock serialises writers inside one process. It is not the only line of
defence: an approval is spent by a conditional UPDATE whose changed-row count is
checked, which holds across processes too.
"""

from __future__ import annotations

import threading

_CREATION = threading.Lock()


def write_lock(database: object) -> threading.RLock:
    """The process-wide write lock for this database object."""
    lock = getattr(database, "_penguin_write_lock", None)
    if lock is None:
        with _CREATION:
            lock = getattr(database, "_penguin_write_lock", None)
            if lock is None:
                lock = threading.RLock()
                setattr(database, "_penguin_write_lock", lock)
    return lock
