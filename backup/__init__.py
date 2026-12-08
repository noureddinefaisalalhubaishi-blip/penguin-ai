"""Backup and restore, built inside PENGUIN with the standard library only.

Why it exists: the data folder (the database, the knowledge index, the owner's
documents) had no way to be copied safely, and B-004 recorded that gap. A backup
that half-copies a database, or a restore that writes over the folder it is
supposed to protect, is worse than no backup — so this module is built around
three refusals:

- it refuses to write an archive where one already exists;
- it refuses to restore into a folder that already holds anything;
- it refuses to restore an archive whose files do not match their recorded
  SHA-256 digests, and says which ones.

Nothing here is scheduled, enabled or reachable from the API: it is a tested
module, and wiring it into the server is the owner's decision (see
``docs/INTERNAL_FIRST.md``).
"""

from .archive import (
    MANIFEST_NAME,
    BackupCorrupt,
    BackupError,
    BackupRefused,
    BackupSummary,
    RestoreSummary,
    create_backup,
    restore_backup,
)

__all__ = [
    "MANIFEST_NAME",
    "BackupCorrupt",
    "BackupError",
    "BackupRefused",
    "BackupSummary",
    "RestoreSummary",
    "create_backup",
    "restore_backup",
]
