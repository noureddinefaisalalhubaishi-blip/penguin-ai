"""Knowledge over the owner's own files, with a citation for every answer.

The library only reads inside one folder: the owner's documents directory. A path
outside it is refused, so the knowledge base cannot be used to read the rest of the
machine. Imported text is split into chunks, each chunk is embedded locally (see
``embeddings``) and stored in the database; retrieval returns the exact file and
chunk an answer came from.

When nothing scores above the floor, ``search`` returns an empty list and the
caller must say it found no source. Guessing is not an option here.
"""

from __future__ import annotations

import uuid
from array import array
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from penguin.knowledge.embeddings import DIMENSIONS, cosine, embed
from penguin.knowledge.pdf import UnsupportedPdf, extract_text
from penguin.security import AuditLog
from penguin.storage import Database

TEXT_SUFFIXES = {".md", ".markdown", ".txt", ".rst"}
PDF_SUFFIXES = {".pdf"}
CHUNK_CHARS = 800
MIN_SCORE = 0.06

# Words that carry no signal on their own. Dropped from the query only, so a
# question of nothing but stopwords honestly matches nothing.
_STOPWORDS = {
    "a", "an", "and", "are", "as", "at", "be", "by", "do", "does", "for", "from",
    "how", "i", "in", "is", "it", "me", "my", "of", "on", "or", "that", "the",
    "them", "this", "to", "was", "what", "when", "where", "which", "who", "why",
    "with", "you", "your",
    "في", "من", "على", "عن", "الى", "إلى", "ما", "هل", "هو", "هي", "و", "او", "أو",
}


class OutsideTheLibrary(ValueError):
    """Raised when a path is not inside the owner's documents folder."""


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _pack(vector: list[float]) -> bytes:
    return array("f", vector).tobytes()


def _unpack(blob: bytes) -> list[float]:
    values = array("f")
    values.frombytes(blob)
    return list(values)


@dataclass(frozen=True)
class Source:
    """One retrieved chunk, named exactly as the owner will see it."""

    document_id: str
    path: str
    title: str
    position: int
    text: str
    score: float

    @property
    def citation(self) -> str:
        return f"{self.path}#chunk-{self.position}"

    def as_dict(self) -> dict[str, object]:
        return {
            "document_id": self.document_id,
            "path": self.path,
            "title": self.title,
            "position": self.position,
            "citation": self.citation,
            "score": round(self.score, 4),
            "text": self.text,
        }


@dataclass(frozen=True)
class ImportedDocument:
    id: str
    path: str
    title: str
    chunks: int
    imported_at: str

    def as_dict(self) -> dict[str, object]:
        return {
            "id": self.id,
            "path": self.path,
            "title": self.title,
            "chunks": self.chunks,
            "imported_at": self.imported_at,
        }


def chunk_text(text: str, limit: int = CHUNK_CHARS) -> list[str]:
    """Split prose on blank lines, keeping chunks near ``limit`` characters.

    Paragraphs are never cut mid-way, and one paragraph carries into the next
    chunk so a sentence spanning a boundary is still found. An empty document
    yields no chunks rather than one empty one.
    """
    paragraphs = [block.strip() for block in text.replace("\r\n", "\n").split("\n\n")]
    paragraphs = [block for block in paragraphs if block]
    chunks: list[str] = []
    current: list[str] = []
    size = 0
    for paragraph in paragraphs:
        if current and size + len(paragraph) > limit:
            chunks.append("\n\n".join(current))
            current = [current[-1]] if len(current[-1]) < limit // 2 else []
            size = sum(len(part) for part in current)
        current.append(paragraph)
        size += len(paragraph)
    if current:
        chunks.append("\n\n".join(current))
    return chunks


class KnowledgeLibrary:
    def __init__(self, database: Database, documents_root: Path, audit: AuditLog) -> None:
        self.db = database
        self.root = Path(documents_root).resolve()
        self.audit = audit

    # ---- import --------------------------------------------------------
    def import_file(self, path: str | Path) -> ImportedDocument:
        resolved = Path(path)
        if not resolved.is_absolute():
            resolved = self.root / resolved
        resolved = resolved.resolve()
        if resolved != self.root and self.root not in resolved.parents:
            self.audit.record("knowledge.import", subject=str(path), outcome="refused")
            raise OutsideTheLibrary(
                f"Refusing {path!s}: the library only reads inside {self.root}."
            )
        suffix = resolved.suffix.lower()
        if suffix not in TEXT_SUFFIXES | PDF_SUFFIXES:
            raise OutsideTheLibrary(
                f"Refusing {resolved.name}: only "
                f"{', '.join(sorted(TEXT_SUFFIXES | PDF_SUFFIXES))} are read for now."
            )
        text = self._read(resolved, suffix)
        chunks = chunk_text(text)
        document_id = uuid.uuid4().hex
        title = resolved.stem
        relative = str(resolved.relative_to(self.root))
        imported_at = _now()

        with self.db.connection:
            existing = self.db.connection.execute(
                "SELECT id FROM knowledge_document WHERE path = ?", (relative,)
            ).fetchone()
            if existing is not None:
                self._delete_rows(existing["id"])
            self.db.connection.execute(
                "INSERT INTO knowledge_document (id, path, title, imported_at, chunks) "
                "VALUES (?, ?, ?, ?, ?)",
                (document_id, relative, title, imported_at, len(chunks)),
            )
            self.db.connection.executemany(
                "INSERT INTO knowledge_chunk (document_id, position, text, embedding) "
                "VALUES (?, ?, ?, ?)",
                [
                    (document_id, position, chunk, _pack(embed(chunk)))
                    for position, chunk in enumerate(chunks)
                ],
            )
        self.audit.record(
            "knowledge.import", subject=relative, detail=f"chunks={len(chunks)}"
        )
        return ImportedDocument(document_id, relative, title, len(chunks), imported_at)

    def _read(self, path: Path, suffix: str) -> str:
        if suffix in PDF_SUFFIXES:
            return extract_text(path.read_bytes())
        return path.read_text(encoding="utf-8", errors="replace")

    def ingest_folder(self) -> dict[str, object]:
        """Import every supported file inside the documents folder.

        Nothing outside the folder is touched, and a file that cannot be read is
        reported with its reason rather than silently skipped.
        """
        imported: list[dict[str, object]] = []
        failed: list[dict[str, str]] = []
        for path in sorted(self.root.rglob("*")):
            if not path.is_file() or path.suffix.lower() not in TEXT_SUFFIXES | PDF_SUFFIXES:
                continue
            try:
                imported.append(self.import_file(path).as_dict())
            except (OutsideTheLibrary, UnsupportedPdf, OSError) as error:
                failed.append({"path": str(path.relative_to(self.root)), "reason": str(error)})
        self.audit.record(
            "knowledge.ingest",
            subject="folder",
            detail=f"imported={len(imported)} failed={len(failed)}",
        )
        return {"imported": imported, "failed": failed}

    def reindex(self) -> dict[str, object]:
        """Throw away the index, then read the folder again.

        Used when files were removed or changed outside the platform. The index is
        rebuilt from the files themselves, so the database is never the only copy
        of what a document says.
        """
        with self.db.connection:
            self.db.connection.execute("DELETE FROM knowledge_chunk")
            self.db.connection.execute("DELETE FROM knowledge_document")
        self.audit.record("knowledge.reindex", subject="all")
        return self.ingest_folder()

    # ---- read ----------------------------------------------------------
    def documents(self) -> list[ImportedDocument]:
        rows = self.db.connection.execute(
            "SELECT id, path, title, imported_at, chunks FROM knowledge_document "
            "ORDER BY imported_at"
        ).fetchall()
        return [
            ImportedDocument(
                row["id"], row["path"], row["title"], row["chunks"], row["imported_at"]
            )
            for row in rows
        ]

    def search(self, query: str, limit: int = 5, floor: float = MIN_SCORE) -> list[Source]:
        """The best chunks for ``query``, or none when nothing is close."""
        tokens = [
            token
            for token in query.lower().split()
            if token.strip("?.,!:;\"'()") and token.strip("?.,!:;\"'()") not in _STOPWORDS
        ]
        if not tokens:
            return []
        query_vector = embed(" ".join(tokens))
        if not any(query_vector):
            return []
        rows = self.db.connection.execute(
            "SELECT c.document_id, c.position, c.text, c.embedding, d.path, d.title "
            "FROM knowledge_chunk c JOIN knowledge_document d ON d.id = c.document_id"
        ).fetchall()
        scored = [
            Source(
                document_id=row["document_id"],
                path=row["path"],
                title=row["title"],
                position=row["position"],
                text=row["text"],
                score=cosine(query_vector, _unpack(row["embedding"])),
            )
            for row in rows
        ]
        scored = [source for source in scored if source.score >= floor]
        scored.sort(key=lambda source: source.score, reverse=True)
        return scored[: max(1, min(limit, 20))]

    def context(self, query: str, limit: int = 5) -> dict[str, object]:
        """What the answer may rely on, and where each piece came from."""
        sources = self.search(query, limit)
        return {
            "query": query,
            "found": bool(sources),
            "sources": [source.as_dict() for source in sources],
            "note": (
                ""
                if sources
                else "No source matched, so the answer must say it has no source."
            ),
        }

    # ---- delete --------------------------------------------------------
    def delete(self, document_id: str) -> bool:
        with self.db.connection:
            exists = self.db.connection.execute(
                "SELECT id FROM knowledge_document WHERE id = ?", (document_id,)
            ).fetchone()
            if exists is None:
                return False
            self._delete_rows(document_id)
        self.audit.record("knowledge.delete", subject=document_id)
        return True

    def _delete_rows(self, document_id: str) -> None:
        self.db.connection.execute(
            "DELETE FROM knowledge_chunk WHERE document_id = ?", (document_id,)
        )
        self.db.connection.execute(
            "DELETE FROM knowledge_document WHERE id = ?", (document_id,)
        )

    def dimensions(self) -> int:
        return DIMENSIONS
