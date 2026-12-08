# Upload log — 0.3.0

One line per file placed on `main` by hand (the repository has no CI, so the record
lives here): the commit, the blob SHA GitHub reports, the local SHA-256, and whether
the two agree.

| File | Commit | Blob SHA | Local SHA-256 | Verified |
|---|---|---|---|---|
| `tests/test_backup_database.py` | `0910bd5` | `a8ec2008` | `f0d0706c…d06046` | yes |
| `docs/THIRD_PARTY.md` | `2a0e8bb` | `0441e192` | `48a51904…65ece16` | yes |

The blob SHA is the SHA-1 GitHub stores for the file's exact bytes; with the size it
identifies the content. The SHA-256 is computed here with `sha256sum` and compared
with the local copy, because a truncated or re-encoded upload changes it.
