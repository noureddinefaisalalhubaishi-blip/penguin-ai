"""Approvals: one owner yes, for one exact call, once.

An approval is not a permission for a *tool*; it is a permission for a specific
call — the same tool name, the same arguments, the same scope. The approval binds
all three in a fingerprint, so changing an argument, pointing the call at another
scope, or presenting the same approval twice all fail to match.

Approvals expire. The default lifetime is five minutes, and an expired approval is
refused and marked expired, so nothing waits around to be reused later.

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

from penguin.security import AuditLog
from penguin.storage import Database

DEFAULT_TTL_SECONDS = 300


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
        self._ensure_schema()

    def _ensure_schema(self) -> None:
        """The approval table, created once, idempotently.

        It lives here rather than in a numbered migration so this module owns
        its own storage: creating it never touches an existing table.
        """
        with self.db.connection:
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
        approval_id = uuid.uuid4().hex
        created = _now()
        expires = created + timedelta(seconds=self.ttl_seconds)
        digest = fingerprint(tool, arguments, scope)
        with self.db.connection:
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
        """Mark the matching granted approval used, or say why not.

        A different argument, a different scope or a second call with the same
        approval returns ``(False, reason)`` — never a silent success.
        """
        digest = fingerprint(tool, arguments, scope)
        rows = self.db.connection.execute(
            "SELECT * FROM tool_approval WHERE tool = ? ORDER BY created_at DESC",
            (tool,),
        ).fetchall()
        if not rows:
            return False, f"'{tool}' has no approval for this call"
        expired: set[str] = set()
        for row in rows:
            if self._expired(self._row(row)) and row["status"] in {"granted", "pending"}:
                self._mark(row["id"], "expired")
                expired.add(row["id"])
        # The rows above were read before the expiry sweep, so they are checked
        # again here: an expired approval is never a candidate.
        candidates = [
            row
            for row in rows
            if row["status"] == "granted"
            and row["id"] not in expired
            and row["fingerprint"] == digest
        ]
        if not candidates:
            used = [row for row in rows if row["status"] == "used" and row["fingerprint"] == digest]
            if used:
                return False, "this approval was already used"
            return False, "the approval does not match these arguments"
        chosen = candidates[0]
        with self.db.connection:
            self.db.connection.execute(
                "UPDATE tool_approval SET status = 'used', used_at = ? WHERE id = ?",
                (_now().isoformat(timespec="seconds"), chosen["id"]),
            )
        self.audit.record("tool.approval.consume", subject=tool, detail="status=used")
        return True, ""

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
        with self.db.connection:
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
        with self.db.connection:
            self.db.connection.execute(
                "UPDATE tool_approval SET status = ? WHERE id = ?", (status, approval_id)
            )
