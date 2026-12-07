# Development roadmap

One phase at a time. A phase is closed only when its acceptance criteria are met
and the commands proving it were actually run. The schedule is a target, not a
promise; the exit criteria decide progression.

| Phase | Name | Exit criteria (short) | Target |
|---|---|---|---|
| 0 | Discovery and specification | Environment measured; eight documents written; owner has seen them | now |
| 1 | Foundation | `pip install -e .` works; server starts; `/api/v1/health` answers; pytest green | Month 1 |
| 2 | Local AI foundation | A real local model answers a streamed request; no external AI API | Month 3 |
| 3 | Central intelligence | Intent → plan → steps → result, with verification | Month 4 |
| 4 | Memory and knowledge | Retrieval from the local store with citations; export and delete work | Month 5 |
| 5 | Tool infrastructure | Registry, contract validation, sandbox, permissions, 3–5 safe tools | Month 6 |
| 6 | Task automation | Multi-step task runs with progress, retry, cancel, approval gates | Month 7 |
| 7 | User experience | Twelve sections usable from the browser | Month 8 |
| 8 | Security and reliability | Permission, sandbox, isolation, resource, recovery and backup tests pass | Month 9 |
| 9 | Expansion framework | A new tool can be added without touching core | Month 10 |
| 10 | Release readiness | Reproducible build, install, backup, known limitations, release notes | Month 12 |

## Phase 0 — what is being produced

Environment audit (measured), `MASTER_ARCHITECTURE`, this roadmap,
`HARDWARE_REQUIREMENTS`, `TECHNOLOGY_DECISIONS`, `SECURITY_ARCHITECTURE`,
`MODEL_STRATEGY`, `TOOL_SYSTEM_SPECIFICATION`, `ACCEPTANCE_CRITERIA`.

Open question to the owner: the machine PENGUIN AI will actually run on. Its RAM
and GPU decide the default model class. Without an answer the default is a 3–4B
model at 4-bit.

## Phase 1 — foundation, in order

1. `pyproject.toml` with the pinned dependencies and a single entry point.
2. `penguin/config` — settings from environment and a local file, no secrets in
   code, sensible defaults so the server starts with nothing configured.
3. `penguin/storage` — SQLite connection, WAL, migrations, repositories.
4. `penguin/api` — `/api/v1/health`, `/api/v1/settings`, token auth.
5. `penguin/observability` — structured logging, no secret values in logs.
6. `tests/` — unit tests for config, storage and the health endpoint.
7. `docs/` — installation notes that match what actually worked.

Not in Phase 1: model inference, chat, tools. Those are Phase 2 and 5, and
inventing them early would mean untestable code.

## Phase 2 — local AI foundation, in order

1. `ModelAdapter` protocol plus `StubModelAdapter` (tests pass with no model).
2. llama.cpp server discovery: configured path, then `PATH`, then a documented
   error that says what to install.
3. Hardware probe: RAM, cores, GPU; a table deciding which model class fits.
4. `POST /api/v1/chat` with server-sent-event streaming.
5. One conversation stored and replayed with context.
6. Opt-in slow test that runs the real runtime when present.

Acceptance: with the runtime installed and a model present, PENGUIN answers with
no external AI API, and the same test suite passes on a machine with neither.

## Rules for every phase

- Inspect before modifying; never invent file contents.
- No test is reported as passing unless it was run, in this environment, with the
  command quoted.
- The system stays usable after each phase; a phase that breaks the previous one
  is not closed.
- Report files, commands, results, defects, security concerns and next step at
  the end of each phase.
- No deploy, no publish, no destructive migration without the owner's approval.
