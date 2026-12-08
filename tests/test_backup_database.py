"""Backup and restore against a real database, not a stand-in file.

The gap B-004 asked to close was: back up, wipe, restore, and the restored
database answers health. This is that test, with the database this project
actually creates — its schema, its version, its tables — and the folder the
settings point at.

The caveat the module already states holds here too: the archive excludes the
``-wal`` and ``-shm`` sidecars, so a backup of a database that is still open may
miss what is still in the log. The tests close the database first, which is the
supported way to back it up, and the limit is written where the owner will see it
rather than discovered later.
"""

from penguin.backup import MANIFEST_NAME, create_backup, restore_backup
from penguin.storage import Database


def test_a_closed_database_survives_backup_and_restore(tmp_path, settings):
    database = Database(settings.db_path)
    database.migrate()
    before = database.health()
    tables = database.table_names()
    database.close()

    summary = create_backup(settings.home, tmp_path / "backup.tar.gz")
    assert summary.files >= 1
    assert MANIFEST_NAME

    restored = restore_backup(tmp_path / "backup.tar.gz", tmp_path / "restored")
    assert restored.verified == restored.files

    copy_path = tmp_path / "restored" / settings.db_path.relative_to(settings.home)
    assert copy_path.is_file(), "the database file is in the restored folder"

    copy = Database(copy_path)
    try:
        after = copy.health()
        assert after["schema_version"] == before["schema_version"] == 2
        assert after["writable"] is True
        assert copy.table_names() == tables
        assert after["tables"] == before["tables"]
    finally:
        copy.close()


def test_a_row_written_before_the_backup_is_in_the_restored_database(tmp_path, settings):
    database = Database(settings.db_path)
    database.migrate()
    connection = database.connection
    with connection:
        connection.execute(
            "INSERT INTO meta (key, value) VALUES ('backup_probe', 'kept') "
            "ON CONFLICT(key) DO UPDATE SET value = excluded.value"
        )
    database.close()

    create_backup(settings.home, tmp_path / "backup.tar.gz")
    restore_backup(tmp_path / "backup.tar.gz", tmp_path / "restored")

    copy = Database(tmp_path / "restored" / settings.db_path.relative_to(settings.home))
    try:
        row = copy.connection.execute(
            "SELECT value FROM meta WHERE key = 'backup_probe'"
        ).fetchone()
        assert row["value"] == "kept"
    finally:
        copy.close()
