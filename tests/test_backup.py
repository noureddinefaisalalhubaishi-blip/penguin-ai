"""The backup module: what it copies, what it refuses, and how much it holds.

Each test here is about a property the module claims in its own docstring: one
pass, flat memory, a verified restore, and refusals that hold when the data is
wrong or the request is unsafe.
"""

import hashlib
import io
import json
import tarfile
import tracemalloc

import pytest

from penguin.backup import (
    MANIFEST_NAME,
    BackupCorrupt,
    BackupRefused,
    create_backup,
    restore_backup,
)


def a_folder(tmp_path):
    root = tmp_path / "home"
    (root / "knowledge").mkdir(parents=True)
    (root / "penguin.db").write_bytes(b"sqlite bytes")
    (root / "knowledge" / "notes.md").write_text("ملاحظات داخلية\n", encoding="utf-8")
    (root / "knowledge" / "empty.txt").write_bytes(b"")
    return root


def digests(root):
    return {
        path.relative_to(root).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
        for path in sorted(root.rglob("*"))
        if path.is_file()
    }


def test_a_backup_and_its_restore_hold_the_same_bytes(tmp_path):
    root = a_folder(tmp_path)
    summary = create_backup(root, tmp_path / "backup.tar.gz")
    assert summary.files == 3
    assert summary.bytes == len(b"sqlite bytes") + len("ملاحظات داخلية\n".encode())
    assert (tmp_path / "backup.tar.gz").is_file()
    assert len(summary.manifest_digest) == 64

    restored = restore_backup(tmp_path / "backup.tar.gz", tmp_path / "restored")
    assert restored.files == 3
    assert restored.verified == 3
    assert digests(tmp_path / "restored") == digests(root)


def test_the_archive_carries_a_manifest_with_a_digest_per_file(tmp_path):
    root = a_folder(tmp_path)
    create_backup(root, tmp_path / "backup.tar.gz")
    with tarfile.open(tmp_path / "backup.tar.gz", "r:gz") as archive:
        names = archive.getnames()
        handle = archive.extractfile(MANIFEST_NAME)
        manifest = json.loads(handle.read().decode("utf-8"))
    assert MANIFEST_NAME in names
    assert manifest["format"] == 1
    assert manifest["engine"] == "penguin.backup/1"
    assert {entry["path"] for entry in manifest["files"]} == {
        "penguin.db",
        "knowledge/notes.md",
        "knowledge/empty.txt",
    }
    assert all(len(entry["sha256"]) == 64 for entry in manifest["files"])


def test_a_backup_is_not_written_over_an_existing_archive(tmp_path):
    root = a_folder(tmp_path)
    create_backup(root, tmp_path / "backup.tar.gz")
    with pytest.raises(BackupRefused, match="already exists"):
        create_backup(root, tmp_path / "backup.tar.gz")


def test_a_backup_inside_the_folder_it_copies_is_refused(tmp_path):
    root = a_folder(tmp_path)
    with pytest.raises(BackupRefused, match="inside"):
        create_backup(root, root / "self.tar.gz")


def test_a_missing_folder_is_refused(tmp_path):
    with pytest.raises(BackupRefused, match="not a folder"):
        create_backup(tmp_path / "nothing", tmp_path / "backup.tar.gz")


def test_caches_and_database_sidecars_are_skipped_and_counted(tmp_path):
    root = a_folder(tmp_path)
    (root / "__pycache__").mkdir()
    (root / "__pycache__" / "junk.pyc").write_bytes(b"junk")
    (root / "penguin.db-wal").write_bytes(b"wal")
    (root / "penguin.db-shm").write_bytes(b"shm")
    summary = create_backup(root, tmp_path / "backup.tar.gz")
    assert summary.files == 3
    assert summary.skipped == 3
    with tarfile.open(tmp_path / "backup.tar.gz", "r:gz") as archive:
        assert not [name for name in archive.getnames() if "__pycache__" in name]
        assert not [name for name in archive.getnames() if name.endswith(("-wal", "-shm"))]


def test_a_restore_never_writes_over_existing_data(tmp_path):
    root = a_folder(tmp_path)
    create_backup(root, tmp_path / "backup.tar.gz")
    busy = tmp_path / "busy"
    busy.mkdir()
    (busy / "keep.txt").write_text("mine", encoding="utf-8")
    with pytest.raises(BackupRefused, match="not empty"):
        restore_backup(tmp_path / "backup.tar.gz", busy)
    assert (busy / "keep.txt").read_text(encoding="utf-8") == "mine"


def test_an_empty_destination_folder_is_accepted(tmp_path):
    root = a_folder(tmp_path)
    create_backup(root, tmp_path / "backup.tar.gz")
    empty = tmp_path / "empty"
    empty.mkdir()
    assert restore_backup(tmp_path / "backup.tar.gz", empty).files == 3


def test_a_tampered_file_is_refused_and_named(tmp_path):
    root = a_folder(tmp_path)
    create_backup(root, tmp_path / "backup.tar.gz")

    # Rewrite the archive with one file's bytes changed and the manifest untouched.
    with tarfile.open(tmp_path / "backup.tar.gz", "r:gz") as archive:
        members = [(member, archive.extractfile(member).read()) for member in archive.getmembers()]
    with tarfile.open(tmp_path / "tampered.tar.gz", "w:gz") as archive:
        for member, payload in members:
            if member.name == "penguin.db":
                payload = b"sqlite bytez"
                member.size = len(payload)
            archive.addfile(member, io.BytesIO(payload))

    with pytest.raises(BackupCorrupt) as raised:
        restore_backup(tmp_path / "tampered.tar.gz", tmp_path / "restored")
    assert raised.value.failures
    assert "penguin.db" in raised.value.failures[0]


def test_a_path_that_escapes_the_destination_is_refused(tmp_path):
    payload = b"escaped"
    manifest = json.dumps(
        {
            "format": 1,
            "engine": "penguin.backup/1",
            "total_bytes": len(payload),
            "files": [
                {
                    "path": "../escaped.txt",
                    "size": len(payload),
                    "sha256": hashlib.sha256(payload).hexdigest(),
                    "mode": 0o600,
                }
            ],
        }
    ).encode()
    crafted = tmp_path / "crafted.tar.gz"
    with tarfile.open(crafted, "w:gz") as archive:
        member = tarfile.TarInfo("../escaped.txt")
        member.size = len(payload)
        archive.addfile(member, io.BytesIO(payload))
        manifest_member = tarfile.TarInfo(MANIFEST_NAME)
        manifest_member.size = len(manifest)
        archive.addfile(manifest_member, io.BytesIO(manifest))

    with pytest.raises(BackupCorrupt, match="escapes"):
        restore_backup(crafted, tmp_path / "restored")
    assert not (tmp_path / "escaped.txt").exists()


def test_a_symlink_member_is_refused(tmp_path):
    manifest = json.dumps({"format": 1, "engine": "penguin.backup/1", "total_bytes": 0, "files": []}).encode()
    crafted = tmp_path / "link.tar.gz"
    with tarfile.open(crafted, "w:gz") as archive:
        member = tarfile.TarInfo("link")
        member.type = tarfile.SYMTYPE
        member.linkname = "/etc/passwd"
        archive.addfile(member)
        manifest_member = tarfile.TarInfo(MANIFEST_NAME)
        manifest_member.size = len(manifest)
        archive.addfile(manifest_member, io.BytesIO(manifest))

    with pytest.raises(BackupCorrupt, match="not a regular file"):
        restore_backup(crafted, tmp_path / "restored")


def test_an_archive_without_a_manifest_is_not_a_penguin_backup(tmp_path):
    plain = tmp_path / "plain.tar.gz"
    with tarfile.open(plain, "w:gz") as archive:
        member = tarfile.TarInfo("a.txt")
        member.size = 1
        archive.addfile(member, io.BytesIO(b"a"))
    with pytest.raises(BackupCorrupt, match="not a PENGUIN backup"):
        restore_backup(plain, tmp_path / "restored")


def test_a_missing_archive_is_refused(tmp_path):
    with pytest.raises(BackupRefused, match="not a file"):
        restore_backup(tmp_path / "nope.tar.gz", tmp_path / "restored")


def test_memory_does_not_grow_with_the_file_being_backed_up(tmp_path):
    root = tmp_path / "home"
    root.mkdir()
    block = bytes(range(256)) * 4096  # 1 MiB, varied so gzip does real work
    with (root / "big.bin").open("wb") as handle:
        for _ in range(8):
            handle.write(block)

    tracemalloc.start()
    summary = create_backup(root, tmp_path / "backup.tar.gz")
    _, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()

    assert summary.bytes == 8 * 1024 * 1024
    assert peak < 2 * 1024 * 1024, f"peak was {peak} bytes for an 8 MiB file"


def test_an_empty_folder_backs_up_and_restores(tmp_path):
    root = tmp_path / "home"
    root.mkdir()
    summary = create_backup(root, tmp_path / "backup.tar.gz")
    assert summary.files == 0
    assert restore_backup(tmp_path / "backup.tar.gz", tmp_path / "restored").files == 0
