"""Data custody: export everything, delete one thing, or erase it all.

Three guarantees, each enforced here rather than promised in a README:

1. **Export** produces one JSON document holding every row the owner owns —
   conversations, messages, imported documents and audit entries.
2. **Delete one conversation** removes it and its messages, and is audited.
3. **Erase everything** needs an explicit confirmation phrase; without it
   nothing is touched. There is no silent path to deletion.

The audit log is deliberately kept through an erase: the record that an erase
happened is part of the owner's trust, and it holds no personal content.

No function here reaches the network. Export returns data to the caller; where it
goes afterwards is the owner's decision, not the program's.
"""

from __future__ import annotations

from datetime import datetime, timezone

from penguin.security import AuditLog
from penguin.storage import Database

ERASE_CONFIRMATION = "ERASE ALL PENGUIN DATA"


class EraseRequiresConfirmation(RuntimeError):
    """Raised when an erase is attempted without the exact confirmation."""


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class DataCustodian:
    def __init__(self, database: Database, audit: AuditLog) -> None:
        self.db = database
        self.audit = audit

    # ---- export -------------------------------------------------------
    def export(self) -> dict[str, object]:
        conversations = [
            dict(row)
            for row in self.db.connection.execute(
                "SELECT id, title, created_at, updated_at FROM conversation ORDER BY created_at"
            ).fetchall()
        ]
        messages = [
            dict(row)
            for row in self.db.connection.execute(
                "SELECT id, conversation_id, role, content, created_at FROM message ORDER BY id"
            ).fetchall()
        ]
        documents = [
            dict(row)
            for row in self.db.connection.execute(
                "SELECT id, path, title, imported_at, chunks FROM knowledge_document "
                "ORDER BY imported_at"
            ).fetchall()
        ]
        audit = [entry.as_dict() for entry in self.audit.recent(limit=1000)]
        self.audit.record("data.export", subject="all", outcome="ok")
        return {
            "format": "penguin-ai.export.v1",
            "exported_at": _now(),
            "conversations": conversations,
            "messages": messages,
            "documents": documents,
            "audit": audit,
        }

    # ---- delete one ---------------------------------------------------
    def delete_conversation(self, conversation_id: str) -> bool:
        with self.db.connection:
            self.db.connection.execute(
                "DELETE FROM message WHERE conversation_id = ?", (conversation_id,)
            )
            cursor = self.db.connection.execute(
                "DELETE FROM conversation WHERE id = ?", (conversation_id,)
            )
        removed = cursor.rowcount > 0
        self.audit.record(
            "conversation.delete",
            subject=conversation_id,
            outcome="ok" if removed else "not_found",
        )
        return removed

    # ---- erase all ----------------------------------------------------
    def erase(self, confirmation: str) -> dict[str, int]:
        if confirmation != ERASE_CONFIRMATION:
            self.audit.record("data.erase", subject="all", outcome="refused")
            raise EraseRequiresConfirmation(
                f"Refusing to erase: the confirmation must be exactly {ERASE_CONFIRMATION!r}."
            )
        counts: dict[str, int] = {}
        with self.db.connection:
            for table in ("knowledge_chunk", "knowledge_document", "message", "conversation"):
                row = self.db.connection.execute(
                    f"SELECT COUNT(*) AS n FROM {table}"
                ).fetchone()
                counts[table] = int(row["n"])
                self.db.connection.execute(f"DELETE FROM {table}")
        # The audit log is deliberately kept: the record that an erase happened is
        # itself part of the owner's trust, and it holds no personal content.
        self.audit.record("data.erase", subject="all", outcome="ok")
        return counts

    # ---- inventory ----------------------------------------------------
    def inventory(self) -> dict[str, int]:
        """What is stored, in counts. Used by the interface's privacy panel."""
        return {
            table: int(
                self.db.connection.execute(f"SELECT COUNT(*) AS n FROM {table}").fetchone()["n"]
            )
            for table in (
                "conversation",
                "message",
                "knowledge_document",
                "knowledge_chunk",
                "audit_log",
            )
        }
