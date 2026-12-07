# PENGUIN AI — Implementation Plan to Completion

Goal: an independent, local-first personal AI platform that the owner controls
end to end: its own identity, memory, tools, tasks and interface, needing no
external AI service, and never acting on the world without approval.

This is the working plan. Phases 0–3 are built and tested. Each later phase has
what "done" means, and every phase ends with tests green on a machine with no
network and no model.

---

## Phase 0 — Documents and rules ✅ (mostly)

`README.md`, `ARCHITECTURE.md`, `SECURITY.md`, `API.md`, `ROADMAP.md` and
`docs/PRIVACY.md`. Missing: `MODEL_STRATEGY.md`, `TOOL_SYSTEM_SPECIFICATION.md`,
`ACCEPTANCE_CRITERIA.md` (folded into this plan for now).

**Done when:** no document promises a capability the code does not have.

## Phase 1 — Foundation ✅

Config, CLI (`penguin init/start/token/status`), logging with redaction,
SQLite with WAL and versioned migrations, API with constant-time token auth.

**Done:** 53 tests green.

## Phase 2 — Model layer ✅ stub / ◐ local runner

`ModelAdapter` interface, `StubModelAdapter` (deterministic, no network),
OpenAI-compatible adapter, hardware probe, SSE streaming.

**Done when:** a local GGUF/llama.cpp runner is wired behind the same interface,
picked by `PENGUIN_MODEL`, with memory-aware model selection (3–4B 4-bit default
on 3 GB). **Remaining:** the runner itself.

## Phase 3 — Planning, verification, orchestration ◐

`build_plan` (intent, steps, approval gates), `verify_plan`, `verify_answer`,
`Orchestrator.run`, `POST /api/v1/plan`.

**Done when:** `/api/v1/chat` goes through the orchestrator rather than the
adapter directly (so a tool plan is refused with a reason on the chat path too).
**Remaining:** that wiring; a model-assisted planner behind the deterministic one.

## Phase 4 — Memory and knowledge

Import documents (PDF/MD/TXT), split into chunks, embed with a **local**
embedding model or a deterministic hashing embedder, store vectors in SQLite,
retrieve with citations, and show the source of every claim.

**Done when:** a question over the owner's own files is answered with the exact
file and chunk it came from, and the answer says "no source" instead of guessing
when nothing matches.

## Phase 5 — Tool engine

A registry (`name`, `schema`, `risk`, `scope`), a files tool (read/list/write
inside one configured folder), a search tool, a shell tool (refused by default),
each with timeouts and size caps. Every destructive call yields an approval step
and is audited. `/api/v1/tools` lists what exists and what each may touch.

**Done when:** the orchestrator executes a plan with a registered tool end to end,
and an unregistered one is still refused.

## Phase 6 — Tasks and autonomy

A durable task queue (SQLite) with steps, retries, a budget of time and tokens,
pause/resume, and a full audit trail. Autonomy is bounded: nothing external, no
messages sent, no money, no deletion without approval.

**Done when:** a multi-step task survives a restart and resumes exactly where it
stopped.

## Phase 7 — Interface

A 12-section local interface (chat, conversations, memory, knowledge, tools,
tasks, models, privacy, audit, settings, health, about): tray icon, keyboard
shortcuts, no frameworks that need a cloud, and every privacy screen reading from
`/api/v1/privacy`.

**Done when:** every feature in the API has a control in the interface, and the
privacy panel shows the same counts the API reports.

## Phase 8 — Security hardening

Encryption at rest (SQLCipher or an encrypted volume), rate limiting, per-device
sessions, token rotation, verified backups and restore, and a threat model with
tests for each claim.

**Done when:** each item is either implemented and tested or written down as a
known gap in `docs/PRIVACY.md` §6.

## Phase 9 — Extension

Tool packs installed from a folder, each declaring its permissions, reviewed by
the owner before it is enabled, and refused if it asks for more than its scope.

## Phase 10 — Release

Signed local installers (Linux first), versioned upgrades and migrations, a
changelog, and a reproducible build. Nothing is published without the owner's
explicit approval.

---

## Order of work (next)

1. Phase 4: memory and knowledge over local files (with citations).
2. Phase 3 remainder: chat through the orchestrator.
3. Phase 5: tool engine with approval gates.
4. Phase 7: the interface, starting with chat, privacy and audit.
5. Phase 8: encryption at rest and backups.

## Rules for every phase

- No claim without a test that proves it.
- No network in tests; the stub adapter is the default.
- No destructive change and no external action without the owner's approval.
- Every phase updates `docs/PRIVACY.md` with what is built and what is still a gap.
