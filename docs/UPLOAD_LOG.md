# Upload log — 0.3.0

One line per file placed on `main` by hand (the repository has no CI, so the record
lives here): the commit, the blob SHA GitHub reports, the local SHA-256, and whether
the two agree.

| File | Commit | Blob SHA | Size | Local SHA-256 | Verified |
|---|---|---|---|---|---|
| `tests/test_backup_database.py` | `0910bd5` | `a8ec2008` | 1873 | `f0d0706c…d06046` | yes |
| `docs/THIRD_PARTY.md` | `2a0e8bb` | `0441e192` | 3714 | `48a51904…65ece16` | yes |
| `tests/test_no_secrets.py` | `c35c308` | `da0b6622` | 4274 | `38a761d2…fc551e9` | yes |
| `docs/UPLOAD_LOG.md` | this commit | — | — | — | log itself |

The blob SHA is the SHA-1 GitHub stores for the file's exact bytes; with the size it
identifies the content byte for byte. The SHA-256 is computed here with `sha256sum`
and compared with the local copy, because a truncated or re-encoded upload changes it.
A file is called uploaded only when both agree.

## Why the gaps

Switching the repository to private removed secret scanning and push protection; the
upload path also started refusing writes (403) for long stretches and accepting one
or two in a short window. Nothing was lost: every file waits in the local clone and
is re-uploaded with its digest checked.
