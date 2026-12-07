# Development backlog

The single record of every problem found in PENGUIN AI. Nothing is fixed silently
and nothing is dropped silently: an issue is written here the moment it is found,
and it leaves this list only when it is fixed **and** verified by a test.

This file holds no secrets, no conversation content, no API keys, no tokens and no
personal data. Describe the place and the effect, never the value.

## The rule

Discover → record → classify → carry on → fix at the right moment.

- A non-critical problem never stops the current task by itself, and never goes
  unrecorded.
- Record where it is, the likely cause, and what it affects (the fields below).
- Finish the current task when it is safe to do so.
- Add the issue to this backlog and return to it at a review point, or when the
  owner asks for it.
- Only a P0 stops work immediately: the affected part stops, and the owner is told
  before any work that could add damage continues.

## Priority levels

| Level | Meaning | What happens |
|---|---|---|
| **P0** | Critical: user data loss, privacy or secret leak, an approval or permission bypass, unauthorised execution, database corruption | the affected part stops at once, the owner is told before anything else runs |
| **P1** | High: a core function broken, a main feature failing, task execution integrity affected | recorded; work continues only if the result of the current task stays trustworthy |
| **P2** | Medium: a non-core defect, a side function incomplete, a limited compatibility or performance problem | recorded; the current task continues |
| **P3** | Improvement: interface, speed, ergonomics, code or document tidying, future ideas | kept as an improvement, never interrupts work |

## Issue fields

Every entry carries: id, clear description, affected file or part, priority,
likely cause (when known), impact, how to reproduce (when possible), proposed fix,
status, and the tests the fix needs.

Status is one of: **new**, **investigating**, **deferred**, **fixing**, **fixed**,
**verified** (a test proves it).

## Review points

The backlog is worked in rounds, not between every step:

- after a main phase is finished;
- when several medium issues have gathered;
- before a stable release;
- when the owner asks for a specific issue;
- immediately, for anything critical.

Before a fixing round the issues and their priorities are shown to the owner, and
only the approved scope is implemented.

## Entries

### B-001 — No OCR: a scanned PDF is refused, not read

- Part: `penguin/knowledge/pdf.py`
- Priority: P2
- Cause: no OCR engine is bundled, and none is a dependency on purpose.
- Impact: a scanned document cannot be searched or cited.
- Reproduce: import a PDF whose pages are images.
- Proposed fix: an optional local OCR step, off by default, enabled by the owner.
- Status: deferred
- Tests needed: an image-only PDF is refused with a stated reason; with OCR
  enabled, its text is indexed and cited.

### B-002 — Retrieval matches words, not meaning

- Part: `penguin/knowledge/embeddings.py`
- Priority: P2
- Cause: the local embedding is a deterministic bag-of-words vector, chosen so the
  system works with no model and no download.
- Impact: a paraphrase that shares no words is not retrieved.
- Proposed fix: keep the current one as the default and add a model-backed
  embedding behind the same interface, selected by the owner.
- Status: deferred
- Tests needed: a paraphrased question finds its source with the model embedding,
  and the no-model path keeps passing unchanged.

### B-003 — No encryption at rest

- Part: `penguin/storage/db.py`, `~/.penguin/`
- Priority: P2
- Cause: plain SQLite was chosen for a first working system; encryption needs a key
  story and a migration.
- Impact: anyone with read access to the files reads the database.
- Proposed fix: an encrypted store with the key held by the owner's local key, as an
  approved design with an approved migration.
- Status: deferred
- Tests needed: the file is unreadable without the key, and the key is never logged.

### B-004 — No backup or restore

- Part: custody, `penguin/privacy/data.py`
- Priority: P2
- Cause: export exists; a restorable backup does not.
- Impact: a lost database is a lost history.
- Proposed fix: a backup file the owner writes, plus a restore that is proven by a
  test on a copy.
- Status: deferred
- Tests needed: backup, wipe, restore, and the restored database answers health.

### B-005 — No bundled local model runner

- Part: `penguin/model/`
- Priority: P2
- Cause: the adapter speaks the local OpenAI-compatible dialect; the server itself
  is the owner's to run.
- Impact: a fresh install answers with the stub until a server is started.
- Proposed fix: a documented one-command runner, chosen once the target machine is
  known.
- Status: deferred — waits on the owner's hardware decision
- Tests needed: the documented command starts a model and `/api/v1/models` reports
  it available.

### B-006 — Call quota and write lock are per process

- Part: `penguin/tools/engine.py`, `penguin/concurrency.py`
- Priority: P3
- Cause: the quota is kept in memory and the lock belongs to one process.
- Impact: two API processes each get their own quota; the write lock does not span
  processes (the conditional approval UPDATE still does).
- Proposed fix: move the quota into the database if a second process is ever run.
- Status: deferred
- Tests needed: two processes share one quota.

### B-007 — Resource limits are counts, not memory or CPU

- Part: `penguin/tools/isolation.py`
- Priority: P3
- Cause: a killed handler is stopped by its deadline; nothing measures what it used
  before that.
- Impact: a handler that eats memory is stopped late, not early.
- Proposed fix: an address-space limit in the child, where the platform supports it.
- Status: new
- Tests needed: a handler that allocates past the limit is stopped with a reason.

### B-008 — No fork-less platform support

- Part: `penguin/tools/isolation.py`
- Priority: P3
- Cause: stopping a handler needs a child process; some platforms do not provide
  `fork()`.
- Impact: on such a platform the engine refuses the call instead of pretending a
  thread timeout is a stop.
- Proposed fix: a documented, honest refusal until a platform-specific mechanism is
  approved.
- Status: deferred
- Tests needed: a simulated platform without `fork()` refuses the call and says so.

### B-009 — The hardware probe reports too little to choose a model

- Part: `penguin/model/` (`probe_hardware`)
- Priority: P3
- Cause: it reports CPU count, total and available RAM, whether a GPU exists and the
  platform name — nothing else.
- Impact: choosing a model needs the OS version, the architecture, the GPU model,
  its VRAM and the free disk space; today those are read by hand.
- Reproduce: start the API on any machine and read `/api/v1/models`.
- Proposed fix: add OS version, architecture, GPU name, VRAM and free disk to the
  probe, read-only, with no new dependency and no command outside the standard
  library; state "unknown" rather than guessing.
- Status: new
- Tests needed: the probe returns those fields on Linux, and reports "unknown" for
  VRAM when no GPU is present.
