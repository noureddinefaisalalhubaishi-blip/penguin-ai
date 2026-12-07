# Acceptance criteria

A phase is done when every criterion below is met **and was demonstrated by a
command that was actually run**. "It looks right" closes nothing.

## Global rules (every phase)

1. `python3 -m pytest` passes, with the exact count reported.
2. No test needs the network, a model, or a running server.
3. The system still answers `/api/v1/health` after the phase, and no earlier test
   was weakened to make a new one pass.
4. No secrets in code, logs or fixtures; `GET /api/v1/privacy` still reports the
   truth about what is stored and where it goes.
5. Every new route requires the bearer token and appears in the documentation.
6. Every removal or destructive action is either gated by an explicit
   confirmation or absent.

## Phase 0 — documents

- The eight Phase 0 documents exist in `docs/`: `MASTER_ARCHITECTURE`,
  `DEVELOPMENT_ROADMAP`, `HARDWARE_REQUIREMENTS`, `TECHNOLOGY_DECISIONS`,
  `SECURITY_ARCHITECTURE`, `MODEL_STRATEGY`, `TOOL_SYSTEM_SPECIFICATION`,
  `ACCEPTANCE_CRITERIA`.
- No document promises a capability the code lacks; each gap is marked.

## Phase 1 — foundation

- `python3 -m penguin.cli status` (or `penguin status`) prints the home, the
  database and the schema version without a traceback.
- Token file exists with mode `0600`; a request without it is refused `401`.
- Database migrations are idempotent: starting twice leaves one schema version.

## Phase 2 — local AI

- With no model configured, `/api/v1/chat` streams a stub answer end to end.
- With `PENGUIN_MODEL=local` and a reachable local server, the same route streams a
  real answer; `/api/v1/models` reports the adapter as available.
- Nothing outside `PENGUIN_MODEL_URL` is contacted (verified by inspection: no
  other module imports an HTTP client).
- A `PENGUIN_MODEL_URL` that is not on this machine is refused unless
  `PENGUIN_ALLOW_REMOTE_MODEL=1` is set, and a refused endpoint sends nothing.

## Phase 3 — central intelligence

- `POST /api/v1/plan` returns intent, numbered steps, a verification result and
  whether it can run.
- A plan naming an unregistered tool is invalid and says which tool.
- A plan with a destructive step contains an approval step and is refused for
  execution.
- `/api/v1/chat` goes through the orchestrator: the plan is computed for the turn,
  a tool plan is refused with a stated reason instead of a fabricated answer, and
  the answer is verified before it is stored.
- Multi-turn context: the second turn sees the first, and the stored conversation
  contains every turn in order.

## Phase 4 — memory and knowledge

- Importing a text file stores it with its chunks; importing the same path twice
  leaves one document, not two.
- Search returns the exact file and chunk (`path#chunk-n`) and its text.
- A query with no match returns `found: false` and an explicit statement that the
  answer has no source.
- A path outside the documents folder is refused and the refusal is audited.
- Export contains documents; erase removes them; the audit log survives an erase.

## Phase 5 — tools

- The registry lists each tool with name, risk, scope and approval requirement.
- A tool cannot be called outside its declared scope.
- Every call is audited with its approval state, duration and outcome, never its
  content and never an argument value.
- A destructive tool call is refused without an approval step that names it.
- Two callers racing for one approval: exactly one call runs.
- Granting an approval needs the owner's local key, not only the API token.

## Phase 6 — tasks

- A multi-step task survives a restart and resumes at the first step that did not
  complete: the worker marks each step in the database and starts from there.
- Cancelling stops further steps; the audit trail shows where it stopped.
- No task performs an external action without an approval entry.

## Phase 7 — interface

- Twelve sections exist and each reads from the local API.
- The privacy panel's counts equal `/api/v1/privacy`.
- Every API capability has a control; no control exists without an API call.

## Phase 8 — security

- Encryption at rest is either implemented and tested, or listed as a gap.
- Backups restore to a working database, proven by a test.
- Rate limiting and token rotation are tested, or listed as gaps.

## Phases 9–10

- A new tool pack can be added and enabled without touching core code, and is
  refused when it asks beyond its scope.
- A reproducible build produces byte-identical artefacts, and nothing is published
  without the owner's explicit approval.
