# PENGUIN AI

An independent, local-first personal AI platform.
Owner: نور الدين فيصل الحبيشي.

PENGUIN AI is its own system: its own repository, model runtime, memory,
knowledge store, tool engine, task engine, API and interface. It is **not** an
extension of Freebuff, Claude, ChatGPT or any other application, and none of
them is a required component.

## Independence principles

1. Local-first. It runs on the owner's machine, and keeps working when the
   network does not.
2. No mandatory external AI API. A locally stored open-weight model is the
   default route.
3. No mandatory subscription, credit or commercial provider.
4. Optional integrations are optional: they can be removed and the system still
   starts and answers.
5. Third-party models keep their own licenses and limits. PENGUIN never claims
   to have made a model it did not train, and never works around a provider's
   access controls.

## Status

**Phases 0-5 built, in code and tested.** Phase 0 documents are complete.
Phase 1 (foundation): configuration, CLI, redacted logging, SQLite with versioned
migrations (schema v2; Phase 5 tables are created by their own modules), and a versioned API with constant-time token auth. Phase
2: a deterministic stub adapter and a local OpenAI-compatible adapter, hardware
probe, SSE streaming; the built-in local runner is still missing. Phase 3: a
deterministic planner, mechanical verification, a central orchestrator, and
`/api/v1/chat` answering through it. Phase 4: text files and PDFs inside one
folder are imported (a scan or an encrypted PDF is refused with its reason),
chunked, embedded locally and retrieved with `path#chunk-n` citations; every
chat turn streams its sources, an answer that uses documents without citing
them fails verification, and so does an answer that claims the documents said
something when nothing was retrieved.

Phase 5: a tool engine with six gates — registered and enabled, schema-validated
with required arguments, paths resolved inside the declared scope, a per-minute
call quota, a timeout and an output cap — and an approval granted for one exact
call: bound to a fingerprint of the tool, the scope and the arguments,
single-use, expired after five minutes, with no `approved=True` shortcut
anywhere. A write, destructive or external tool cannot run without it. Phase 5
also adds a persistent task queue with explicit states (`queued`, `running`,
`waiting_approval`, `done`, `failed`, `cancelled`), recovery after a restart that
requeues interrupted work and fails what is out of attempts, and quotas on
waiting tasks, steps and attempts. `shell.run` is not registered, and
`search.web` is disabled.

Phase 5 was then hardened after an audit of the repository: an approval is spent by
a conditional UPDATE whose changed-row count is checked (so two callers cannot
spend one approval), granting one needs the owner's local key from a `0600` file
in their home — not just the API token — a model endpoint off the machine is
refused unless the owner sets `PENGUIN_ALLOW_REMOTE_MODEL=1`, tool handlers run in
a child process that is killed when it overruns its deadline, every database
write goes through one lock because `check_same_thread=False` does not make a
connection thread-safe, and a worker resumes a task at its first unfinished step.
The worker stays manual by the owner's decision: the API never starts it, there is
no timer, and a task runs or is recovered only when it is called.

Work follows `docs/PROJECT_DECISIONS.md` (D-008): a problem that is not critical is
recorded in `docs/DEVELOPMENT_BACKLOG.md` and does not stop the current task; only a
critical one stops the affected part at once.

Tests: `python3 -m pytest` -> 194 passed. Remaining gaps are listed in
`docs/TOOL_SYSTEM_SPECIFICATION.md`, `docs/PRIVACY.md`,
`docs/ACCEPTANCE_CRITERIA.md` and `docs/KNOWLEDGE.md` rather than hidden.

## Documents

| Document | What it settles |
|---|---|
| `docs/MASTER_ARCHITECTURE.md` | the subsystems, their boundaries, and the request path |
| `docs/DEVELOPMENT_ROADMAP.md` | phases 0-10, one at a time, with exit criteria |
| `docs/HARDWARE_REQUIREMENTS.md` | what the machine must run on |
| `docs/TECHNOLOGY_DECISIONS.md` | the stack, and why, as decision records |
| `docs/SECURITY_ARCHITECTURE.md` | auth, permissions, sandboxing, audit, secrets |
| `docs/MODEL_STRATEGY.md` | platform vs model vs future training programme |
| `docs/TOOL_SYSTEM_SPECIFICATION.md` | the contract every tool must satisfy, and what is built |
| `docs/ACCEPTANCE_CRITERIA.md` | what "done" means for each phase, testably |
| `docs/KNOWLEDGE.md` | ingestion, chunking, retrieval, citations and their limits |
| `docs/PRIVACY.md` | the owner's ten requirements, what exists and what is a gap |
| `docs/IMPLEMENTATION_PLAN.md` | phases to completion, and the order of work |
| `docs/DEVELOPMENT_BACKLOG.md` | every issue found: priority, status, and the test its fix needs |
| `docs/PROJECT_DECISIONS.md` | the owner's decisions, and ideas recorded but not approved |
| `docs/INTERNAL_FIRST.md` | the internal-first rule (D-010), and the seven steps for a new tool |
| `docs/THIRD_PARTY.md` | every third-party component, its licence and where it is used |
| `docs/CHANGELOG.md` | one entry per round: what changed, what was tested, what is open |

## License

MIT. Third-party notices are preserved as they are added.
