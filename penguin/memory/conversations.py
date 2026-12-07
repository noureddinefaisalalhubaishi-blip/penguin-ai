"""Conversation memory: the first and simplest memory category.

Stored in the owner's own SQLite file. Every read is scoped to one conversation,
so adding more users later means adding a scope column, not rewriting queries.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import datetime, timezone

from penguin.storage import Database


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


@dataclass(frozen=True)
class StoredMessage:
    role: str
    content: str
    created_at: str


class ConversationRepository:
    def __init__(self, database: Database) -> None:
        self.db = database

    def create(self, title: str = "") -> str:
        conversation_id = str(uuid.uuid4())
        stamp = _now()
        with self.db.connection:
            self.db.connection.execute(
                "INSERT INTO conversation (id, title, created_at, updated_at) VALUES (?, ?, ?, ?)",
                (conversation_id, title, stamp, stamp),
            )
        return conversation_id

    def list(self) -> list[dict[str, object]]:
        rows = self.db.connection.execute(
            "SELECT id, title, created_at, updated_at FROM conversation ORDER BY updated_at DESC"
        ).fetchall()
        return [dict(row) for row in rows]

    def exists(self, conversation_id: str) -> bool:
        row = self.db.connection.execute(
            "SELECT 1 FROM conversation WHERE id = ?", (conversation_id,)
        ).fetchone()
        return row is not None

    def append(self, conversation_id: str, role: str, content: str) -> None:
        stamp = _now()
        with self.db.connection:
            self.db.connection.execute(
                "INSERT INTO message (conversation_id, role, content, created_at) VALUES (?, ?, ?, ?)",
                (conversation_id, role, content, stamp),
            )
            self.db.connection.execute(
                "UPDATE conversation SET updated_at = ? WHERE id = ?",
                (stamp, conversation_id),
            )

    def messages(self, conversation_id: str) -> list[StoredMessage]:
        rows = self.db.connection.execute(
            "SELECT role, content, created_at FROM message WHERE conversation_id = ? ORDER BY id",
            (conversation_id,),
        ).fetchall()
        return [StoredMessage(row["role"], row["content"], row["created_at"]) for row in rows]
