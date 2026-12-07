"""Approvals: one owner yes, for one exact call, once.

An approval is not a permission for a *tool*; it is a permission for a specific
call — the same tool name, the same arguments, the same scope. The approval binds
all three in a fingerprint, so changing an argument, pointing the call at another
scope, or presenting the same approval twice all fail to match.

Approvals expire. The default lifetime is five minutes, and an expired approval is
refused and marked expired, so nothing waits around to be reused later.

Spending one is a single conditional UPDATE whose changed-row count is checked,
so two callers racing for the same approval cannot both succeed — inside one
process or across two.

Nothing here grants anything by itself: a request creates a *pending* record, the
owner's explicit action sets it to granted, and the engine consumes it on the
call. There is no path that approves silently.
"""

from __future__ import annotations

import hashlib
import json
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from penguin.concurrency import write_lock
from penguin.security import AuditLog
from penguin.storage import Database

DEFAULT_TTL_SECONDS = 300
# One owner, one machine: enough room to approve what is in front of them, and
# few enough that a loop cannot fill the table or the thread.
MAX_REQUESTS_PER_MINUTE = 10
MAX_PENDING = 20


class ApprovalRefused(RuntimeError):
    """A request was not accepted, with a reason the owner can read."""


def _now() -> datetime:
    return datetime.now(timezone.utc)


def fingerprint(tool: str, arguments: dict[str, object], scope: str) -> str:
    """A stable digest of exactly what the owner is approving."""
    payload = {
        "tool": tool,
        "scope": scope,
        "arguments": {key: str(value) for key, value in sorted(arguments.items())},
    }
    return hashlib.sha256(
        json.dumps(payload, sort_keys=True, ensure_ascii=False).encode("utf-8")
    ).hexdigest()


@dataclass(frozen=True)
class Approval:
    id: str
    tool: str
    fingerprint: str
    scope: str
    status: str  # "pending" | "granted" | "used" | "expired" | "cancelled"
    created_at: str
    expires_at: str
    used_at: str | None

    @property
    def usable(self) -> bool:
        return self.status == "granted"

    def as_dict(self) -> dict[str, object]:
        return {
            "id": self.id,
            "tool": self.tool,
            "fingerprint": self.fingerprint[:16],
            "scope": self.scope,
            "status": self.status,
            "created_at": self.created_at,
            "expires_at": self.expires_at,
            "used_at": self.used_at,
        }


class ApprovalStore:
    def __init__(
        self,
        database: Database,
        audit: AuditLog,
        ttl_seconds: int = DEFAULT_TTL_SECONDS,
    ) -> None:
        self.db = database
        self.audit = audit
        self.ttl_seconds = ttl_seconds
        # The database connection is shared between FastAPI's worker threads.
        # SQLite is not safe for concurrent use of one connection, so every
        # write in this store passes through this lock; the conditional UPDATE
        # below is what makes a double spend impossible across processes too.
        self._write_lock = write_lock(database)
        self.db.connection.execute("PRAGMA busy_timeout = 5000")
        self._ensure_schema()

    def _ensure_schema(self) -> None:
        """The approval table, created once, idempotently.

        It lives here rather than in a numbered migration so this module owns
        its own storage: creating it never touches an existing table.
        """
        with self._write_lock, self.db.connection:
            self.db.connection.execute(
                """
                CREATE TABLE IF NOT EXISTS tool_approval (
                    id TEXT PRIMARY KEY,
                    tool TEXT NOT NULL,
                    fingerprint TEXT NOT NULL,
                    scope TEXT NOT NULL,
                    status TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    expires_at TEXT NOT NULL,
                    used_at TEXT
                )
                """
            )
            self.db.connection.execute(
                "CREATE INDEX IF NOT EXISTS idx_approval_fingerprint "
                "ON tool_approval(fingerprint, status)"
            )

    # ---- request / grant ----------------------------------------------
    def request(self, tool: str, arguments: dict[str, object], scope: str) -> Approval:
        self._check_request_limits(tool)
        approval_id = uuid.uuid4().hex
        created = _now()
        expires = created + timedelta(seconds=self.ttl_seconds)
        digest = fingerprint(tool, arguments, scope)
        with self._write_lock, self.db.connection:
            self.db.connection.execute(
                "INSERT INTO tool_approval (id, tool, fingerprint, scope, status, "
                "created_at, expires_at, used_at) VALUES (?, ?, ?, ?, 'pending', ?, ?, NULL)",
                (
                    approval_id,
                    tool,
                    digest,
                    scope,
                    created.isoformat(timespec="seconds"),
                    expires.isoformat(timespec="seconds"),
                ),
            )
        self.audit.record("tool.approval.request", subject=tool, detail="status=pending")
        return self.get(approval_id)

    def grant(self, approval_id: str) -> Approval | None:
        """The owner's explicit yes. Only a pending, unexpired approval moves."""
        record = self.get(approval_id)
        if record is None:
            return None
        if record.status != "pending" or self._expired(record):
            self._mark(record.id, "expired" if self._expired(record) else record.status)
            self.audit.record(
                "tool.approval.grant", subject=record.tool, outcome="refused"
            )
            return self.get(approval_id)
        self._mark(record.id, "granted")
        self.audit.record("tool.approval.grant", subject=record.tool, detail="status=granted")
        return self.get(approval_id)

    def cancel(self, approval_id: str) -> bool:
        record = self.get(approval_id)
        if record is None or record.status != "pending":
            return False
        self._mark(record.id, "cancelled")
        self.audit.record("tool.approval.cancel", subject=record.tool, outcome="ok")
        return True

    # ---- consume -------------------------------------------------------
    def consume(
        self, tool: str, arguments: dict[str, object], scope: str
    ) -> tuple[bool, str]:
        """Spend exactly one granted approval for this exact call.

        The spend is a single conditional UPDATE — ``status = 'granted' AND
        used_at IS NULL AND expires_at > now`` — and the number of rows it
        changed is the answer. A row read a moment ago is never enough: if two
        callers race, SQLite serialises the UPDATE and only one of them sees a
        changed row, so the other is refused. No lock is trusted for this.
        """
        digest = fingerprint(tool, arguments, scope)
        rows = self.db.connection.execute(
            "SELECT id, status, fingerprint, expires_at FROM tool_approval WHERE tool = ? "
            "ORDER BY created_at",
            (tool,),
        ).fetchall()
        if not rows:
            return False, f"'{tool}' has no approval for this call"
        candidates = [row for row in rows if row["fingerprint"] == digest]
        if not candidates:
            return False, "the approval does not match these arguments"

        now = _now()
        for row in candidates:
            if self._spend(row["id"], now):
                self.audit.record(
                    "tool.approval.consume", subject=tool, detail="status=used"
                )
                return True, ""

        # Nothing was spent, so say why using what is in the table now.
        statuses = {
            row["status"]
            for row in self.db.connection.execute(
                "SELECT status FROM tool_approval WHERE tool = ? AND fingerprint = ?",
                (tool, digest),
            ).fetchall()
        }
        if "used" in statuses:
            return False, "this approval was already used"
        if "pending" in statuses:
            return False, "the approval was never granted"
        if "cancelled" in statuses:
            return False, "the approval was cancelled"
        return False, "the approval expired"

    def _spend(self, approval_id: str, now: str) -> bool:
        """True only when this call changed a granted, unused, unexpired row."""
        with self._write_lock, self.db.connection:
            cursor = self.db.connection.execute(
                "UPDATE tool_approval SET status = 'used', used_at = ? "
                "WHERE id = ? AND status = 'granted' AND used_at IS NULL "
                "AND expires_at > ?",
                (now, approval_id, now),
            )
            return cursor.rowcount == 1

    def _check_request_limits(self, tool: str) -> None:
        """Few requests per minute, and a bounded pending list."""
        moment = _now()
        now = moment.isoformat(timespec="seconds")
        minute_ago = (moment - timedelta(minutes=1)).isoformat(timespec="seconds")
        recent = self.db.connection.execute(
            "SELECT COUNT(*) AS n FROM tool_approval WHERE created_at > ?", (minute_ago,)
        ).fetchone()["n"]
        if recent >= MAX_REQUESTS_PER_MINUTE:
            self.audit.record("tool.approval.request", subject=tool, outcome="refused")
            raise ApprovalRefused(
                f"{MAX_REQUESTS_PER_MINUTE} approvals were already requested in the last "
                "minute; wait before asking again."
            )
        pending = self.db.connection.execute(
            "SELECT COUNT(*) AS n FROM tool_approval WHERE status = 'pending' AND expires_at > ?",
            (now,),
        ).fetchone()["n"]
        if pending >= MAX_PENDING:
            self.audit.record("tool.approval.request", subject=tool, outcome="refused")
            raise ApprovalRefused(
                f"{pending} approvals are already waiting; grant or cancel one first."
            )

    # ---- read ----------------------------------------------------------
    def get(self, approval_id: str) -> Approval | None:
        row = self.db.connection.execute(
            "SELECT * FROM tool_approval WHERE id = ?", (approval_id,)
        ).fetchone()
        return self._row(row) if row else None

    def recent(self, limit: int = 50) -> list[Approval]:
        rows = self.db.connection.execute(
            "SELECT * FROM tool_approval ORDER BY created_at DESC LIMIT ?", (limit,)
        ).fetchall()
        return [self._row(row) for row in rows]

    def purge_expired(self) -> int:
        cut = _now().isoformat(timespec="seconds")
        with self._write_lock, self.db.connection:
            cursor = self.db.connection.execute(
                "UPDATE tool_approval SET status = 'expired' WHERE status IN ('pending', 'granted') "
                "AND expires_at <= ?",
                (cut,),
            )
        return cursor.rowcount

    # ---- helpers -------------------------------------------------------
    @staticmethod
    def _row(row) -> Approval:
        return Approval(
            id=row["id"],
            tool=row["tool"],
            fingerprint=row["fingerprint"],
            scope=row["scope"],
            status=row["status"],
            created_at=row["created_at"],
            expires_at=row["expires_at"],
            used_at=row["used_at"],
        )

    @staticmethod
    def _expired(record: Approval) -> bool:
        return datetime.fromisoformat(record.expires_at) <= _now()

    def _mark(self, approval_id: str, status: str) -> None:
        with self._write_lock, self.db.connection:
            self.db.connection.execute(
                "UPDATE tool_approval SET status = ? WHERE id = ?", (status, approval_id)
            )
