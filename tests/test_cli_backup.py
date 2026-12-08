"""The CLI reaches the tested backup module (B-011).

The module existed and was tested; the owner could not use it without writing
Python. These tests are the ones B-011 asked for: the command writes a real archive
of a temporary data folder, the restore is verified as it writes, and a refusal
comes back as an exit code and a line on stderr rather than a traceback.
"""

from __future__ import annotations

import tarfile
from pathlib import Path

import pytest

from penguin import cli


@pytest.fixture()
def home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    data = tmp_path / "home"
    (data / "documents").mkdir(parents=True)
    (data / "penguin.db").write_bytes(b"database bytes")
    (data / "documents" / "note.md").write_text("hello\n", encoding="utf-8")
    monkeypatch.setenv("PENGUIN_HOME", str(data))
    return data


def test_backup_writes_an_archive_of_the_data_folder(home: Path, tmp_path: Path, capsys) -> None:
    archive = tmp_path / "backup.tar.gz"

    assert cli.main(["backup", "--to", str(archive)]) == 0

    assert archive.is_file()
    with tarfile.open(archive, "r:gz") as tar:
        names = set(tar.getnames())
    assert any(name.endswith("penguin.db") for name in names)
    assert any(name.endswith("note.md") for name in names)
    out = capsys.readouterr().out
    assert "manifest_digest" in out


def test_backup_refuses_an_existing_archive(home: Path, tmp_path: Path, capsys) -> None:
    archive = tmp_path / "backup.tar.gz"
    archive.write_bytes(b"already here")

    assert cli.main(["backup", "--to", str(archive)]) == 1

    assert archive.read_bytes() == b"already here"
    assert "backup refused" in capsys.readouterr().err


def test_restore_writes_into_an_empty_folder(home: Path, tmp_path: Path) -> None:
    archive = tmp_path / "backup.tar.gz"
    target = tmp_path / "restored"
    assert cli.main(["backup", "--to", str(archive)]) == 0

    assert cli.main(["restore", "--from", str(archive), "--into", str(target)]) == 0

    restored = target / "penguin.db"
    assert restored.is_file()
    assert restored.read_bytes() == b"database bytes"


def test_restore_refuses_a_non_empty_folder(home: Path, tmp_path: Path, capsys) -> None:
    archive = tmp_path / "backup.tar.gz"
    target = tmp_path / "restored"
    target.mkdir()
    (target / "already.txt").write_text("keep me", encoding="utf-8")
    assert cli.main(["backup", "--to", str(archive)]) == 0

    assert cli.main(["restore", "--from", str(archive), "--into", str(target)]) == 1

    assert (target / "already.txt").read_text(encoding="utf-8") == "keep me"
    assert "restore refused" in capsys.readouterr().err


def test_restore_refuses_a_missing_archive(tmp_path: Path, capsys) -> None:
    assert cli.main(["restore", "--from", str(tmp_path / "nope.tar.gz"), "--into", str(tmp_path)]) == 1
    assert "restore refused" in capsys.readouterr().err
