# Project decisions

The owner is the final authority on features and priorities. This file records what
the owner decided, what was deferred, and what was only an idea — so no idea
becomes code just because it was mentioned.

Rules for this file:

- a decision is recorded with its reason, its date, and what it changed;
- an idea is recorded as **proposed**, not implemented, and stays that way until the
  owner sets its scope or approves it;
- nothing here overrides the hard limits: no migration, no destructive change, no
  publishing, no new provider, without the owner's explicit approval.

## Decisions

### D-001 — Local-first, no mandatory provider

Decided at project start. PENGUIN AI runs on the owner's machine, needs no external
AI API, no subscription and no credit, and no commercial provider is required.
Optional integrations must be removable without stopping the system.

### D-002 — Its own repository, private, MIT for our own code

Decided at project start as an independent repository; **amended 2026-12-08 by the
owner**: `penguin-ai` is private. The code we write is MIT (`LICENSE`), but it is not
published: the repository is the owner's, and publishing it — or making it public
again — needs his explicit approval, like every other reserved decision. It is not an
extension of any other application, and third-party components inside it keep their
own licences (`docs/THIRD_PARTY.md`).

Changing visibility has one consequence to remember: GitHub turns off secret scanning
and push protection on a private repository without Advanced Security, so those checks
no longer guard the commits. The protection is ours instead — no secret is written to
a file, `.env` files are never searched or committed, and `tests/test_privacy.py` and
`tests/test_custody.py` are the tests that fail when that changes.

### D-003 — Schema v2 is frozen: no migration without approval

`penguin/storage/db.py` and `SCHEMA_VERSION` are not edited, and no migration runs,
without the owner's explicit approval. New modules create their own tables with
`CREATE TABLE IF NOT EXISTS`, which never alters an existing table.

### D-004 — The task worker stays manual

Decided 2026-12-07. `TaskWorker` is not started by the API, there is no timer and no
background loop. A task runs only when it is called, and recovery is the manual
`POST /api/v1/tasks/recover` route plus the requeue of interrupted tasks at startup.
This is a decision, not an unfinished feature.

### D-005 — Granting an approval needs the owner's local key

Decided 2026-12-07. A bearer token proves a client, not a present owner. Granting or
cancelling an approval needs the key in `~/.penguin/owner.key` (mode 0600, sent as
`x-penguin-owner`) as well as the token. It is a file permission, not biometrics, and
is described as nothing more.

### D-006 — A model endpoint off the machine is refused by default

Decided 2026-12-07. `PENGUIN_MODEL_URL` must be loopback. A non-local host falls back
to the stub adapter and the refusal is reported, unless the owner sets
`PENGUIN_ALLOW_REMOTE_MODEL=1` explicitly.

### D-007 — A tool handler runs in a killable child process

Decided 2026-12-07. A timeout must stop the work, not just stop the waiting, so a
handler runs in a child process killed with SIGKILL when it overruns. On a platform
without `fork()` the call is refused rather than misreported as timed out.

### D-008 — Errors do not stop development, and are never dropped

Decided 2026-12-07. Discover, record, classify, carry on: only a P0 stops the
affected part at once. Everything else goes to `docs/DEVELOPMENT_BACKLOG.md` and is
fixed in a review round the owner approves. See that file for the priority levels
and the fields of an entry.

### D-009 — No self-directed scope

Decided 2026-12-07. No feature is added because it looks useful, no existing feature
is removed, and no system design changes without the owner's reason-and-approval. An
idea is recorded as proposed and waits.

### D-010 — Internal first: our functions are built in this repository

Decided 2026-12-08 by the owner. Every basic function of PENGUIN AI is written,
tested and documented inside this repository, and no external tool or service is
called to do a job that could be built here without the owner's explicit approval.
Open-source libraries remain allowed when building the same thing here would be
worse engineering, on four conditions: the licence is reviewed, it is recorded in
`docs/THIRD_PARTY.md`, it stays removable, and it never becomes a mandatory
external runtime. A component built on someone else's code is never described as
exclusively ours. The seven steps for adding a tool, and the test to apply before
accepting a dependency, are in `docs/INTERNAL_FIRST.md`.

### D-011 — The model runner is vendored llama.cpp behind a wrapper of ours

Decided 2026-12-08 by the owner, choosing option (a) of three offered. `llama.cpp`
(MIT) is vendored under `vendor/llama.cpp/` with its licence and the exact commit
recorded, and is reached only through our own wrapper in `penguin/runtime/`, which
is the interface PENGUIN's model layer already speaks. The alternative — a pure
Python engine — was rejected because it makes inference seconds per token on the
target phone, and keeping PocketPal as the runtime was rejected because it makes a
third-party application a mandatory part of our core function. This is not
implemented yet: the vendoring, the wrapper and their tests are the next round.

## Proposed — recorded, not approved, not implemented

- **P-001** A scheduler that runs the task worker on a timer (explicitly declined for
  now by D-004; kept here so it is not lost).
- **P-002** A built-in local model runner, one command, for the target machine
  (**decided**: see D-011; not implemented yet, tracked as B-005).
- **P-003** Encryption at rest with the owner's key (see B-003).
- **P-004** Backup and restore proven by a test (see B-004)
  (**implemented in 0.3.0** as `penguin/backup/` with 15 tests; scheduling and API
  access are still open, see B-011).
- **P-005** A semantic embedding behind the existing interface (see B-002).
- **P-006** OCR for scanned documents, optional and off by default (see B-001).
