# Capabilities register

Every capability the project claims, with the files that carry it, the tests that
prove it, and its real state. This file exists because a capability is not
"available" because a module exists, and not "tested" because a previous report
said so: it is available when the code is in the repository and a test runs green
on it, and it is not available when a piece it needs is still missing.

**Read the state words literally.** `IMPLEMENTED` means the code exists and is
reachable. `TESTED` means named tests pass on it. `PLANNED` means nothing exists
yet. `BLOCKED` means something outside the code stops it. `AWAITING_OWNER_APPROVAL`
and `AWAITING_HARDWARE` mean what they say. Nothing here is called finished
without a test that would fail if it broke.

*Last checked: 2026-12-08, commit `754cd56` plus the local wave-1 documents, with
**232 tests passing** in a fresh clone.*

## The register

| # | Capability | Files | Tests | State |
|---|---|---|---|---|
| 1 | Natural conversation in Arabic and other languages | `api/app.py`, `core/orchestrator.py`, `planning/planner.py`, `model/*` | `test_chat.py` (16), `test_orchestrator.py` (9), `test_planner.py` (7) | **TESTED with the stub model**, `BLOCKED` on a real model (B-005) |
| 2 | Run models locally, offline | — | — | `PLANNED` — path chosen (D-011), not built (B-005) |
| 3 | Multiple conversations, separate contexts | `memory/conversations.py`, `storage/db.py` | `test_chat.py` (16) | `TESTED` |
| 4 | Short and long-term memory | `memory/`, `knowledge/library.py` | `test_knowledge.py` (18) | `IMPLEMENTED`, long-term semantics weak (B-002) |
| 5 | Search files and retrieve information, with sources | `knowledge/{pdf,library,embeddings}.py` | `test_knowledge.py` (18), `test_citations.py` (10) | `TESTED` for text PDFs; no OCR (B-001) |
| 6 | Analyse software projects | — | — | `PLANNED` (phase 8) |
| 7 | Create files and folders | `tools/builtin/files_write.py`, `tools/engine.py` | `test_engine.py` (21), `test_tools.py` (11) | `TESTED` (approval required) |
| 8 | Write and modify code | — | — | `PLANNED` (phase 8) |
| 9 | Run tests and read their results | — | — | `PLANNED` (phase 8) |
| 10 | Detect and fix defects | — | — | `PLANNED` (phase 8) |
| 11 | Build and manage internal tools | `tools/registry.py`, `tools/builtin/`, `tools/engine.py`, `tools/approvals.py` | `test_tools.py` (11), `test_builtin_tools.py` (8), `test_approvals.py` (32), `test_engine.py` (21) | `TESTED`; creating a tool by itself: `PLANNED` (phase 7, item 10) |
| 12 | Analyse applications and programs | — | — | `PLANNED` |
| 13 | Defensive cybersecurity checks | — | — | `PLANNED` (phase 9) |
| 14 | Document and file management | `knowledge/pdf.py`, `privacy/data.py`, `backup/` | `test_knowledge.py` (18), `test_privacy.py` (9), `test_backup.py` (15), `test_backup_database.py` (2) | `TESTED`; the backup module is not yet reachable from the CLI (B-011) |
| 15 | Images and media | — | — | `PLANNED` (phase 11) |
| 16 | Voice | — | — | `PLANNED` (phase 11) |
| 17 | Tasks and processes | `tasks/queue.py`, `tasks/worker.py` | `test_tasks.py` (19), `test_worker.py` (11) | `TESTED`; worker is manual by decision (D-004) |
| 18 | Control devices and authorised interfaces | `tools/engine.py` (disabled by default) | `test_engine.py` (21) | `PLANNED` — no device tool is enabled (D-007) |
| 19 | Multi-platform interfaces | `api/app.py` (HTTP) | `test_api.py` (5) | HTTP API `TESTED`; phone and desktop apps `PLANNED` |
| 20 | Manage devices and servers | `model/hardware.py`, `model/router.py` | `test_hardware.py` (13), `test_router.py` (4) | Measured and recommended locally; real devices `AWAITING_HARDWARE` |
| 21 | Audit logs, permissions, approvals | `security/audit.py`, `security/presence.py`, `tools/approvals.py` | `test_approvals.py` (32), `test_custody.py` (2), `test_api.py` (5) | `TESTED` |
| 22 | Documents, tests and licences for every component | `docs/INTERNAL_FIRST.md`, `docs/THIRD_PARTY.md`, `docs/CHANGELOG.md`, `tests/` | whole suite (232) | `IMPLEMENTED` locally; **upload blocked** — see the note below |

## What is real, and what the reports do not prove

- **232 tests pass** on a fresh clone of `main` plus the local documents. The
  count is exact: 194 before wave 1, 38 added.
- **No model has ever run inside PENGUIN.** Everything above that says the
  conversation works, works through the stub adapter. Capability 1 and 2 are the
  same gap seen from two sides.
- **The backup module was verified against the real database** — create, migrate,
  close, back up, restore into an empty folder, reopen, schema version and health
  intact, and a row written before the backup is present after the restore. A
  database that is still open is a different case: `-wal` is excluded, so its
  backup can miss the tail of the log. Close the database first.
- **Nothing was deleted, no schema changed, no migration ran.** `db.py` and
  `SCHEMA_VERSION` are untouched, so nothing about the database is a claim here.

## Upload state (do not confuse it with completion)

Some documents of wave 1 are committed locally and pushed, others are written and
tested locally but **not in the repository**, because GitHub refused writes (403)
after the sixth commit. Until they appear in `main`, they are not deliverables:

- pushed: the tools package, the registry and engine changes, the backup module,
  the hardware probe, the tests, the version bump;
- not pushed: `docs/INTERNAL_FIRST.md`, `docs/THIRD_PARTY.md`, `docs/CHANGELOG.md`,
  this register, the updates to `docs/PROJECT_DECISIONS.md`,
  `docs/DEVELOPMENT_BACKLOG.md`, `docs/TOOL_SYSTEM_SPECIFICATION.md` and
  `README.md`, `tests/test_backup_database.py`, and two cosmetic corrections.

## Risk register (current)

| Risk | Severity | Why it matters | Mitigation |
|---|---|---|---|
| No local model runner (B-005) | P1 | the platform answers with a stub; the whole product is behind this | D-011 path chosen; next build round |
| GitHub write block | P1 | work is verified but not in the repository, so it is not shareable or durable | retried on a schedule; nothing is claimed as uploaded until it is read back |
| Backup not reachable (B-011) | P2 | a tested capability the owner cannot use | one CLI command, waiting on the owner |
| Encryption at rest (B-003) | P2 | the database is readable by anyone with file access | needs a key design and an approved migration |
| Word-based retrieval (B-002) | P2 | paraphrases are missed | needs the model runner |
| Per-process quota (B-006), count-based limits (B-007) | P3 | a second process escapes the quota; a greedy tool is stopped late | documented; fix in a later round |
| Hardware unverified | P3 | the probe has only been run against a fake `/proc` | first real run on the phone, and its notes reported honestly |
