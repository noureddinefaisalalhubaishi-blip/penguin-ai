"""Audit log: who did what, to what, and how it ended.

Every decision that matters is written here — a model invocation, a tool call, a
permission refusal, a data export, an erase. The log never contains message
bodies, keys or tokens: only the action, the subject and the outcome, so the
record itself is not a second copy of private data.

The log is append-only through this repository; nothing here exposes an update
or a delete. An owner who wants it gone uses the erase route, which is audited
as an erase.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone

from penguin.concurrency import write_lock
from penguin.storage import Database


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


@dataclass(frozen=True)
class AuditEntry:
    created_at: str
    actor: str
    action: str
    subject: str
    outcome: str
    detail: str

    def as_dict(self) -> dict[str, str]:
        return {
            "created_at": self.created_at,
            "actor": self.actor,
            "action": self.action,
            "subject": self.subject,
            "outcome": self.outcome,
            "detail": self.detail,
        }


class AuditLog:
    def __init__(self, database: Database) -> None:
        self.db = database

    def record(
        self,
        action: str,
        *,
        actor: str = "owner",
        subject: str = "",
        outcome: str = "ok",
        detail: str = "",
    ) -> None:
        with write_lock(self.db), self.db.connection:
            self.db.connection.execute(
                "INSERT INTO audit_log (created_at, actor, action, subject, outcome, detail) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                (_now(), actor, action, subject, outcome, detail[:500]),
            )

    def recent(self, limit: int = 100) -> list[AuditEntry]:
        rows = self.db.connection.execute(
            "SELECT created_at, actor, action, subject, outcome, detail "
            "FROM audit_log ORDER BY id DESC LIMIT ?",
            (max(1, min(limit, 1000)),),
        ).fetchall()
        return [
            AuditEntry(
                row["created_at"],
                row["actor"],
                row["action"],
                row["subject"],
                row["outcome"],
                row["detail"],
            )
            for row in rows
        ]

    def count(self) -> int:
        row = self.db.connection.execute("SELECT COUNT(*) AS n FROM audit_log").fetchone()
        return int(row["n"])
