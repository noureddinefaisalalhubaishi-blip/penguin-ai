"""One archive, one pass, one digest per file, and refusals that hold.

The design constraints, and what each one costs:

- **memory does not grow with the data.** Every file is read and written in
  chunks; the digest is computed from the bytes as they pass, so a 2 GB folder and
  a 2 KB folder use the same working set. ``tracemalloc`` in the tests proves it.
- **one pass per file.** Hashing, compression and archiving happen together; a
  second read of every file would double the I/O on a phone, where I/O is the
  expensive part.
- **deterministic order.** Files are walked sorted, with fixed ownership and a
  normalised member name, so two backups of unchanged data produce the same
  member list. The archive is not byte-identical (gzip stores a timestamp), and
  this file does not claim otherwise.

What a backup excludes, and why: SQLite's ``-wal`` and ``-shm`` sidecars are not
copied on their own (a database is copied consistently only through its own file
or its own backup API, and half a database restored over a good one is a
corruption), and build caches are noise. Everything else in the folder is copied,
and the count of skipped entries is reported rather than hidden.

A restore never writes over what is already there: the destination must not exist
or must be empty, files are verified against the manifest as they are written, and
a mismatch is reported with the file names after the whole archive has been read,
so one bad file does not hide the others.
"""

from __future__ import annotations

import hashlib
import json
import os
import stat as stat_module
import tarfile
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import BinaryIO

MANIFEST_NAME = "penguin-manifest.json"
MANIFEST_FORMAT = 1
READ_CHUNK = 1024 * 1024
EXCLUDED_DIRECTORIES = frozenset(
    {"__pycache__", ".git", ".pytest_cache", ".mypy_cache", ".ruff_cache"}
)
EXCLUDED_SUFFIXES = ("-wal", "-shm", ".wal", ".shm", ".tmp", ".pid", ".lock")


class BackupError(RuntimeError):
    """Anything this module refuses or cannot finish."""


class BackupRefused(BackupError):
    """The request was refused before anything was written."""


class BackupCorrupt(BackupError):
    """The archive does not match its manifest, or is not shaped like a backup."""

    def __init__(self, message: str, failures: tuple[str, ...] = ()) -> None:
        super().__init__(message)
        self.failures = failures


@dataclass(frozen=True)
class BackupSummary:
    path: Path
    files: int
    skipped: int
    bytes: int
    manifest_digest: str
    duration_ms: int

    def as_dict(self) -> dict[str, object]:
        return {
            "path": str(self.path),
            "files": self.files,
            "skipped": self.skipped,
            "bytes": self.bytes,
            "manifest_digest": self.manifest_digest,
            "duration_ms": self.duration_ms,
        }


@dataclass(frozen=True)
class RestoreSummary:
    path: Path
    files: int
    bytes: int
    verified: int
    duration_ms: int

    def as_dict(self) -> dict[str, object]:
        return {
            "path": str(self.path),
            "files": self.files,
            "bytes": self.bytes,
            "verified": self.verified,
            "duration_ms": self.duration_ms,
        }


class _HashingReader:
    """A file object that digests the bytes it hands to ``tarfile``.

    ``tarfile`` copies a member with ``copyfileobj``, in small blocks: wrapping the
    handle is what makes hashing free of a second pass and keeps the working set
    flat.
    """

    def __init__(self, handle: BinaryIO, digest: "hashlib._Hash") -> None:
        self._handle = handle
        self._digest = digest
        self.count = 0

    def read(self, size: int = READ_CHUNK) -> bytes:
        chunk = self._handle.read(size)
        if chunk:
            self._digest.update(chunk)
            self.count += len(chunk)
        return chunk


def _excluded(path: Path) -> bool:
    return path.name.endswith(EXCLUDED_SUFFIXES)


def _walk(root: Path) -> tuple[list[tuple[Path, str]], int]:
    """Regular files in a stable order, as ``(path, member name)``, plus skips.

    Symlinks and special files are skipped rather than followed: a link can point
    outside the folder, and a backup that silently copies something else is not a
    backup of what the owner thinks it is.

    A pruned directory counts as one skipped entry, not as its contents: the walk
    never looks inside it, so it cannot report what it did not see.
    """
    found: list[tuple[Path, str]] = []
    skipped = 0
    for current, directories, filenames in os.walk(root, followlinks=False):
        kept = sorted(name for name in directories if name not in EXCLUDED_DIRECTORIES)
        skipped += len(directories) - len(kept)
        directories[:] = kept
        for name in sorted(filenames):
            path = Path(current) / name
            if _excluded(path):
                skipped += 1
                continue
            try:
                info = path.lstat()
            except OSError:
                skipped += 1
                continue
            if not stat_module.S_ISREG(info.st_mode):
                skipped += 1
                continue
            found.append((path, path.relative_to(root).as_posix()))
    return found, skipped


def _manifest_bytes(entries: list[dict[str, object]], total: int) -> bytes:
    return json.dumps(
        {
            "format": MANIFEST_FORMAT,
            "created": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "engine": "penguin.backup/1",
            "total_bytes": total,
            "files": entries,
        },
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    ).encode("utf-8")


def create_backup(
    data_root: str | Path,
    destination: str | Path,
    *,
    compression: int = 6,
) -> BackupSummary:
    """Write one ``.tar.gz`` of ``data_root`` to ``destination``.

    Refuses: a missing root, an existing destination, and a destination inside the
    root (a backup that copies itself grows until the disk is full).
    """
    root = Path(data_root).expanduser()
    target = Path(destination).expanduser()
    if not root.is_dir():
        raise BackupRefused(f"'{root}' is not a folder, so there is nothing to back up")
    if target.exists():
        raise BackupRefused(f"'{target}' already exists; a backup never overwrites one")
    resolved_root = root.resolve()
    resolved_target = target.resolve()
    if resolved_target == resolved_root or resolved_root in resolved_target.parents:
        raise BackupRefused(
            f"'{target}' is inside '{root}'; the archive would be copied into itself"
        )

    started = time.monotonic()
    target.parent.mkdir(parents=True, exist_ok=True)
    files, skipped = _walk(root)
    entries: list[dict[str, object]] = []
    total = 0

    with tarfile.open(target, "w:gz", compresslevel=compression) as archive:
        for path, name in files:
            digest = hashlib.sha256()
            info = path.stat()
            member = tarfile.TarInfo(name)
            member.size = info.st_size
            member.mtime = int(info.st_mtime)
            member.mode = stat_module.S_IMODE(info.st_mode)
            member.uid = member.gid = 0
            member.uname = member.gname = ""
            with path.open("rb") as handle:
                reader = _HashingReader(handle, digest)
                archive.addfile(member, reader)
            if reader.count != info.st_size:
                raise BackupRefused(
                    f"'{name}' changed while it was being read "
                    f"({reader.count} bytes read, {info.st_size} expected); "
                    "stop the writer and back up again"
                )
            entries.append(
                {"path": name, "size": reader.count, "sha256": digest.hexdigest(), "mode": member.mode}
            )
            total += reader.count

        manifest = _manifest_bytes(entries, total)
        manifest_member = tarfile.TarInfo(MANIFEST_NAME)
        manifest_member.size = len(manifest)
        manifest_member.mtime = 0
        manifest_member.mode = 0o600
        manifest_member.uid = manifest_member.gid = 0
        manifest_member.uname = manifest_member.gname = ""
        archive.addfile(manifest_member, _BytesReader(manifest))

    return BackupSummary(
        path=target,
        files=len(entries),
        skipped=skipped,
        bytes=total,
        manifest_digest=hashlib.sha256(manifest).hexdigest(),
        duration_ms=int((time.monotonic() - started) * 1000),
    )


class _BytesReader:
    """A minimal readable object over bytes already in memory (the manifest)."""

    def __init__(self, payload: bytes) -> None:
        self._payload = payload
        self._offset = 0

    def read(self, size: int = -1) -> bytes:
        if size is None or size < 0:
            size = len(self._payload) - self._offset
        chunk = self._payload[self._offset : self._offset + size]
        self._offset += len(chunk)
        return chunk


def _resolve_inside(target: Path, name: str) -> Path:
    """A member name resolved inside ``target``, or ``BackupCorrupt``.

    ``tarfile`` extracts whatever a member calls itself. A name with an absolute
    path or a ``..`` part would write outside the folder the owner chose, so it is
    refused before anything is written.
    """
    candidate = Path(name)
    if candidate.is_absolute():
        raise BackupCorrupt(f"'{name}' is an absolute path; refusing to restore it")
    resolved = (target / candidate).resolve()
    if resolved != target.resolve() and target.resolve() not in resolved.parents:
        raise BackupCorrupt(f"'{name}' escapes the destination; refusing to restore it")
    return resolved


def restore_backup(
    archive_path: str | Path,
    destination: str | Path,
    *,
    verify: bool = True,
) -> RestoreSummary:
    """Extract a backup into an empty destination, verifying every file.

    Refuses a destination that exists and holds anything. With ``verify`` on — the
    default, and the only mode the shipped code uses — each file must match the
    size and SHA-256 the manifest recorded, and the call raises ``BackupCorrupt``
    naming every file that did not.
    """
    source = Path(archive_path).expanduser()
    target = Path(destination).expanduser()
    if not source.is_file():
        raise BackupRefused(f"'{source}' is not a file")
    if target.exists():
        if not target.is_dir():
            raise BackupRefused(f"'{target}' exists and is not a folder")
        if any(target.iterdir()):
            raise BackupRefused(
                f"'{target}' is not empty; a restore never writes over existing data"
            )

    started = time.monotonic()
    failures: list[str] = []
    restored = 0
    total = 0

    with tarfile.open(source, "r:gz") as archive:
        members = archive.getmembers()
        manifest_member = next((item for item in members if item.name == MANIFEST_NAME), None)
        if manifest_member is None:
            raise BackupCorrupt(f"'{source}' has no {MANIFEST_NAME}; it is not a PENGUIN backup")
        handle = archive.extractfile(manifest_member)
        if handle is None:
            raise BackupCorrupt(f"'{MANIFEST_NAME}' could not be read")
        try:
            manifest = json.loads(handle.read().decode("utf-8"))
            recorded = {entry["path"]: entry for entry in manifest["files"]}
        except (ValueError, KeyError, TypeError) as error:
            raise BackupCorrupt(f"'{MANIFEST_NAME}' is unreadable: {error}") from None

        target.mkdir(parents=True, exist_ok=True)
        for member in members:
            if member.name == MANIFEST_NAME:
                continue
            if member.isdir():
                _resolve_inside(target, member.name).mkdir(parents=True, exist_ok=True)
                continue
            if not member.isfile():
                raise BackupCorrupt(
                    f"'{member.name}' is not a regular file; a restore never recreates "
                    "links or devices"
                )
            path = _resolve_inside(target, member.name)
            entry = recorded.get(member.name)
            if entry is None:
                raise BackupCorrupt(f"'{member.name}' is in the archive but not in the manifest")
            payload = archive.extractfile(member)
            if payload is None:
                raise BackupCorrupt(f"'{member.name}' could not be read from the archive")
            digest = hashlib.sha256()
            written = 0
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("wb") as out:
                while True:
                    chunk = payload.read(READ_CHUNK)
                    if not chunk:
                        break
                    out.write(chunk)
                    digest.update(chunk)
                    written += len(chunk)
            if verify:
                if written != entry.get("size") or digest.hexdigest() != entry.get("sha256"):
                    failures.append(
                        f"{member.name}: recorded {entry.get('size')} bytes "
                        f"{str(entry.get('sha256'))[:12]}…, found {written} bytes "
                        f"{digest.hexdigest()[:12]}…"
                    )
                    continue
            os.chmod(path, int(entry.get("mode", 0o600)))
            restored += 1
            total += written

        missing = sorted(set(recorded) - {member.name for member in members})
        if missing:
            failures.append("missing from the archive: " + ", ".join(missing))

    if failures:
        raise BackupCorrupt(
            f"{len(failures)} file(s) did not match the manifest", tuple(failures)
        )

    return RestoreSummary(
        path=target,
        files=restored,
        bytes=total,
        verified=restored if verify else 0,
        duration_ms=int((time.monotonic() - started) * 1000),
    )
