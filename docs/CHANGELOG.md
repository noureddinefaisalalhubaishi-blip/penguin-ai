# Changelog

One entry per round of work: what changed, what was tested, and what is still open.
Versions are the `pyproject.toml` version, not a release promise.

## 0.3.0 — 2026-12-08

Wave 1 of the internal-first principle (D-010): the four tasks the owner approved,
with no deletion, no migration, no schema change, and no new dependency.

### Added

- `penguin/tools/builtin/` — the built-in tools split into one module per tool
  (`files_read.py`, `files_list.py`, `files_write.py`, `files_delete.py`,
  `search_web.py`). Each module owns its name, its declaration and its handler.
  `penguin/tools/registry.py:default_registry` and
  `penguin/tools/engine.py:default_handlers` now delegate to that package, so every
  existing caller and every existing test is unchanged.
- `penguin/backup/` — backup and restore written here with the standard library
  only: one pass per file, chunked I/O with a flat working set, a SHA-256 digest per
  file in a manifest, a restore that verifies as it writes, and refusals that hold
  (no overwriting an archive, no restoring into a non-empty folder, no absolute or
  `..` member, no links or devices recreated).
- `tests/test_backup.py` (15 tests), `tests/test_builtin_tools.py` (8 tests),
  `tests/test_hardware.py` (13 tests), `tests/test_backup_database.py` (2 tests:
  a real database backed up, restored into an empty folder, and answering health
  with its schema version and tables intact).
- `docs/CAPABILITIES.md` — the register that maps every capability to its files,
  its tests and its real state, so no report is taken as proof by itself.
- `tests/test_no_secrets.py` (3 tests) — our own secret scan, because a private
  repository without Advanced Security has none upstream: a token shape, a private
  key block, a credential-shaped assignment or a real `.env`/key file fails the
  build. `docs/SECURITY_ARCHITECTURE.md` §10 records the loss and the substitute.
- `docs/INTERNAL_FIRST.md`, `docs/THIRD_PARTY.md`, `docs/CHANGELOG.md`.

### Changed

- `penguin/model/hardware.py` — the probe now measures what a phone decision needs:
  big and small cores from the kernel's CPU part numbers, virtual RAM (reported and
  never counted as RAM), GPU node and name, GPU memory when a driver reports one,
  battery temperature, thermal state, architecture, OS version (the Android release
  when readable, the kernel release otherwise) and free disk space on a chosen
  path. Every failed read becomes a note instead of a comfortable zero.
  `HardwareProfile` keeps its original five fields, so existing callers are
  unaffected.
- `docs/PROJECT_DECISIONS.md` — **D-002 amended**: the repository is private, and
  publishing it needs the owner's explicit approval.

### Decisions

- **D-010** internal-first, recorded in `docs/PROJECT_DECISIONS.md`.
- **D-011** the model runner is vendored `llama.cpp` behind a wrapper of ours.
- **D-002 amended** — `penguin-ai` is private; our code stays MIT, unpublished.

### Verified

- `python -m pytest` — **235 passed, 0 failed** (194 before this round, unchanged).
- Backup: 8 MiB file backed up with a traced peak under 2 MiB, so memory does not
  grow with the data; tampered archive, `..` member, symlink member, missing
  manifest and non-empty destination all refused, each named by a test.
- Hardware: a fake `/proc` and `/sys` shaped like the target phone (SM6450, 4×A78 +
  4×A55, 3.9 GB total, 1.2 GB available, 1 GB swap) parses to 4 big cores, 4 small
  cores, virtual RAM reported and excluded from the fit question.

### Still open

- B-005 — the local model runner: path chosen (D-011), not implemented.
- B-011 — backup is a tested module but is not reachable from the API and is not
  scheduled; wiring it is the owner's decision.
- B-001, B-002, B-003, B-006, B-007, B-008 — unchanged, see
  `docs/DEVELOPMENT_BACKLOG.md`.
