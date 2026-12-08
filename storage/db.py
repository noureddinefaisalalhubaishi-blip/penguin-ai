"""SQLite storage: one file, WAL, explicit migrations.

Local-first means the database is a file the owner can copy. Repositories sit on
top of this class; SQL never leaks into the rest of the system.
"""

from __future__ import annotations

import sqlite3
from pathlib import Path

SCHEMA_VERSION = 2

_MIGRATIONS: dict[int, list[str]] = {
    1: [
        """
        CREATE TABLE IF NOT EXISTS meta (
            key TEXT PRIMARY KEY,
            value TEXT NOT NULL
        )
        """,
        """
        CREATE TABLE IF NOT EXISTS conversation (
            id TEXT PRIMARY KEY,
            title TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        )
        """,
        """
        CREATE TABLE IF NOT EXISTS message (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            conversation_id TEXT NOT NULL REFERENCES conversation(id) ON DELETE CASCADE,
            role TEXT NOT NULL,
            content TEXT NOT NULL,
            created_at TEXT NOT NULL
        )
        """,
        "CREATE INDEX IF NOT EXISTS idx_message_conversation ON message(conversation_id, id)",
        """
        CREATE TABLE IF NOT EXISTS audit_log (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            created_at TEXT NOT NULL,
            actor TEXT NOT NULL,
            action TEXT NOT NULL,
            subject TEXT NOT NULL DEFAULT '',
            outcome TEXT NOT NULL,
            detail TEXT NOT NULL DEFAULT ''
        )
        """,
    ],
    2: [
        """
        CREATE TABLE IF NOT EXISTS knowledge_document (
            id TEXT PRIMARY KEY,
            path TEXT NOT NULL UNIQUE,
            title TEXT NOT NULL,
            imported_at TEXT NOT NULL,
            chunks INTEGER NOT NULL DEFAULT 0
        )
        """,
        """
        CREATE TABLE IF NOT EXISTS knowledge_chunk (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            document_id TEXT NOT NULL REFERENCES knowledge_document(id) ON DELETE CASCADE,
            position INTEGER NOT NULL,
            text TEXT NOT NULL,
            embedding BLOB NOT NULL
        )
        """,
        "CREATE INDEX IF NOT EXISTS idx_chunk_document ON knowledge_chunk(document_id, position)",
    ],
}


class Database:
    """A thin owned connection with migrations and health reporting."""

    def __init__(self, path: Path | str) -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(str(self.path), check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._conn.execute("PRAGMA journal_mode=WAL")
        self._conn.execute("PRAGMA foreign_keys=ON")
        self.migrate()

    @property
    def connection(self) -> sqlite3.Connection:
        return self._conn

    def migrate(self) -> None:
        self._conn.execute(
            "CREATE TABLE IF NOT EXISTS schema_version (version INTEGER NOT NULL)"
        )
        row = self._conn.execute("SELECT version FROM schema_version LIMIT 1").fetchone()
        current = int(row["version"]) if row else 0
        if current == 0:
            self._conn.execute("INSERT INTO schema_version (version) VALUES (0)")
        for version in range(current + 1, SCHEMA_VERSION + 1):
            with self._conn:
                for statement in _MIGRATIONS[version]:
                    self._conn.execute(statement)
                self._conn.execute("UPDATE schema_version SET version = ?", (version,))

    def version(self) -> int:
        row = self._conn.execute("SELECT version FROM schema_version LIMIT 1").fetchone()
        return int(row["version"]) if row else 0

    def table_names(self) -> list[str]:
        rows = self._conn.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table' ORDER BY name"
        ).fetchall()
        return [row["name"] for row in rows]

    def health(self) -> dict[str, object]:
        return {
            "path": str(self.path),
            "schema_version": self.version(),
            "tables": len(self.table_names()),
            "writable": self._probe_write(),
        }

    def _probe_write(self) -> bool:
        try:
            with self._conn:
                self._conn.execute(
                    "INSERT INTO meta (key, value) VALUES ('health_probe', 'ok') "
                    "ON CONFLICT(key) DO UPDATE SET value = excluded.value"
                )
            return True
        except sqlite3.Error:
            return False

    def close(self) -> None:
        self._conn.close()
