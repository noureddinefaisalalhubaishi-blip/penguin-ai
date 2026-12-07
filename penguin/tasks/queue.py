"""The task queue: durable, restartable, and never silently dropped.

A task is a goal the owner gave, with the steps the planner produced for it. It
lives in the database, so a restart does not lose it, and it moves only through
these states:

    queued → running → done
                     ↘ waiting_approval → running → …
                     ↘ failed
    queued → cancelled

A task that was running when the process stopped is put back in the queue on
startup, not left hanging as "running" forever. A task that has already been
attempted the maximum number of times becomes ``failed`` with the reason kept, so
a crash loop ends in a visible failure rather than an endless retry.

Every write goes through the shared database write lock, because the connection
is shared between FastAPI's threads and ``check_same_thread=False`` does not make
it safe.

Quotas are explicit and refuse at the door: the number of tasks waiting, the
number of steps a task may hold, and the number of attempts per task.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone

from penguin.concurrency import write_lock
from penguin.security import AuditLog
from penguin.storage import Database

QUEUED = "queued"
RUNNING = "running"
WAITING_APPROVAL = "waiting_approval"
DONE = "done"
FAILED = "failed"
CANCELLED = "cancelled"

LIVE = (QUEUED, RUNNING, WAITING_APPROVAL)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class TaskRefused(Exception):
    """A task was not accepted, with a reason the owner can read."""


@dataclass(frozen=True)
class Quotas:
    max_waiting: int = 50
    max_steps: int = 12
    max_attempts: int = 3


@dataclass(frozen=True)
class TaskStep:
    position: int
    title: str
    status: str

    def as_dict(self) -> dict[str, object]:
        return {"position": self.position, "title": self.title, "status": self.status}


@dataclass(frozen=True)
class Task:
    id: str
    goal: str
    status: str
    attempts: int
    note: str
    created_at: str
    updated_at: str
    steps: list[TaskStep] = field(default_factory=list)

    def as_dict(self) -> dict[str, object]:
        return {
            "id": self.id,
            "goal": self.goal,
            "status": self.status,
            "attempts": self.attempts,
            "note": self.note,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
            "steps": [step.as_dict() for step in self.steps],
        }


class TaskQueue:
    def __init__(
        self, database: Database, audit: AuditLog, quotas: Quotas | None = None
    ) -> None:
        self.db = database
        self.audit = audit
        self.quotas = quotas or Quotas()
        self._lock = write_lock(database)
        self.db.connection.execute("PRAGMA busy_timeout = 5000")
        self._ensure_schema()

    def _ensure_schema(self) -> None:
        """The task tables, created once, idempotently; no migration is edited."""
        with self._lock, self.db.connection:
            self.db.connection.execute(
                """
                CREATE TABLE IF NOT EXISTS task (
                    id TEXT PRIMARY KEY,
                    goal TEXT NOT NULL,
                    status TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    attempts INTEGER NOT NULL DEFAULT 0,
                    note TEXT NOT NULL DEFAULT ''
                )
                """
            )
            self.db.connection.execute(
                """
                CREATE TABLE IF NOT EXISTS task_step (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    task_id TEXT NOT NULL REFERENCES task(id) ON DELETE CASCADE,
                    position INTEGER NOT NULL,
                    title TEXT NOT NULL,
                    status TEXT NOT NULL
                )
                """
            )
            self.db.connection.execute(
                "CREATE INDEX IF NOT EXISTS idx_task_step ON task_step(task_id, position)"
            )

    # ---- write ---------------------------------------------------------
    def enqueue(self, goal: str, steps: list[str]) -> Task:
        if not goal.strip():
            raise TaskRefused("The task needs a goal.")
        if len(steps) > self.quotas.max_steps:
            raise TaskRefused(
                f"This task has {len(steps)} steps, more than the limit of "
                f"{self.quotas.max_steps}."
            )
        waiting = self.db.connection.execute(
            "SELECT COUNT(*) AS n FROM task WHERE status IN (?, ?, ?)", LIVE
        ).fetchone()["n"]
        if waiting >= self.quotas.max_waiting:
            raise TaskRefused(
                f"{waiting} tasks are already waiting; finish or cancel one first."
            )
        task_id = uuid.uuid4().hex
        stamp = _now()
        with self._lock, self.db.connection:
            self.db.connection.execute(
                "INSERT INTO task (id, goal, status, created_at, updated_at, attempts, note) "
                "VALUES (?, ?, ?, ?, ?, 0, '')",
                (task_id, goal, QUEUED, stamp, stamp),
            )
            for position, title in enumerate(steps):
                self.db.connection.execute(
                    "INSERT INTO task_step (task_id, position, title, status) "
                    "VALUES (?, ?, ?, 'pending')",
                    (task_id, position, title),
                )
        self.audit.record("task.enqueue", subject=task_id, detail=f"steps={len(steps)}")
        return self.get(task_id)

    def claim(self) -> Task | None:
        """Take the oldest queued task and mark it running."""
        row = self.db.connection.execute(
            "SELECT * FROM task WHERE status = ? ORDER BY created_at LIMIT 1", (QUEUED,)
        ).fetchone()
        if row is None:
            return None
        if row["attempts"] >= self.quotas.max_attempts:
            self._set_status(row["id"], FAILED, "the attempt limit was reached")
            return self.claim()
        with self._lock, self.db.connection:
            self.db.connection.execute(
                "UPDATE task SET status = ?, attempts = attempts + 1, updated_at = ? "
                "WHERE id = ?",
                (RUNNING, _now(), row["id"]),
            )
        self.audit.record("task.claim", subject=row["id"], detail="status=running")
        return self.get(row["id"])

    def wait_for_approval(self, task_id: str, note: str = "") -> Task | None:
        return self._set_status(task_id, WAITING_APPROVAL, note or "an approval is needed")

    def finish(self, task_id: str, status: str = DONE, note: str = "") -> Task | None:
        if status not in {DONE, FAILED, CANCELLED}:
            raise TaskRefused(f"'{status}' is not a final state.")
        return self._set_status(task_id, status, note)

    def resume(self, task_id: str) -> Task | None:
        """Put a parked task back in the queue, keeping its step progress."""
        current = self.get(task_id)
        if current is None or current.status != WAITING_APPROVAL:
            return None
        return self._set_status(task_id, QUEUED, "resumed after an approval")

    def cancel(self, task_id: str) -> Task | None:
        current = self.get(task_id)
        if current is None or current.status in {DONE, FAILED, CANCELLED}:
            return None
        return self._set_status(task_id, CANCELLED, "cancelled by the owner")

    def step(self, task_id: str, position: int, status: str) -> None:
        with self._lock, self.db.connection:
            self.db.connection.execute(
                "UPDATE task_step SET status = ? WHERE task_id = ? AND position = ?",
                (status, task_id, position),
            )

    # ---- recovery ------------------------------------------------------
    def recover(self) -> dict[str, int]:
        """What the last process left behind, put back where it belongs.

        ``running`` becomes ``queued`` again (its attempt is already counted), a
        task that used its last attempt becomes ``failed`` with a reason, and a
        task waiting on an approval keeps waiting — the approval itself expires,
        so nothing is granted by the restart.
        """
        interrupted = self.db.connection.execute(
            "SELECT id, attempts FROM task WHERE status = ?", (RUNNING,)
        ).fetchall()
        requeued = 0
        exhausted = 0
        for row in interrupted:
            if row["attempts"] >= self.quotas.max_attempts:
                self._set_status(row["id"], FAILED, "interrupted, and out of attempts")
                exhausted += 1
            else:
                self._set_status(row["id"], QUEUED, "resumed after a restart")
                requeued += 1
        if requeued or exhausted:
            self.audit.record(
                "task.recover",
                detail=f"requeued={requeued} exhausted={exhausted}",
            )
        return {"requeued": requeued, "exhausted": exhausted}

    # ---- read ----------------------------------------------------------
    def get(self, task_id: str) -> Task | None:
        row = self.db.connection.execute(
            "SELECT * FROM task WHERE id = ?", (task_id,)
        ).fetchone()
        if row is None:
            return None
        steps = self.db.connection.execute(
            "SELECT * FROM task_step WHERE task_id = ? ORDER BY position", (task_id,)
        ).fetchall()
        return Task(
            id=row["id"],
            goal=row["goal"],
            status=row["status"],
            attempts=row["attempts"],
            note=row["note"],
            created_at=row["created_at"],
            updated_at=row["updated_at"],
            steps=[
                TaskStep(position=s["position"], title=s["title"], status=s["status"])
                for s in steps
            ],
        )

    def list(self, status: str | None = None, limit: int = 50) -> list[Task]:
        if status:
            rows = self.db.connection.execute(
                "SELECT id FROM task WHERE status = ? ORDER BY created_at DESC LIMIT ?",
                (status, limit),
            ).fetchall()
        else:
            rows = self.db.connection.execute(
                "SELECT id FROM task ORDER BY created_at DESC LIMIT ?", (limit,)
            ).fetchall()
        return [task for task in (self.get(row["id"]) for row in rows) if task]

    def counts(self) -> dict[str, int]:
        rows = self.db.connection.execute(
            "SELECT status, COUNT(*) AS n FROM task GROUP BY status"
        ).fetchall()
        return {row["status"]: row["n"] for row in rows}

    # ---- helpers -------------------------------------------------------
    def _set_status(self, task_id: str, status: str, note: str) -> Task | None:
        if self.get(task_id) is None:
            return None
        with self._lock, self.db.connection:
            self.db.connection.execute(
                "UPDATE task SET status = ?, note = ?, updated_at = ? WHERE id = ?",
                (status, note, _now(), task_id),
            )
        self.audit.record(f"task.{status}", subject=task_id, outcome="ok")
        return self.get(task_id)
