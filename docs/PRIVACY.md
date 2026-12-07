# PENGUIN AI — Ownership, Privacy & Independence

This file is the honest answer to the ownership directive. Each requirement is
followed by **what exists in the code today** and **what is not done yet**. Where
something still depends on an outside service, it says so (requirement 9).

Owner: نور الدين فيصل الحبيشي · Repository: `penguin-ai` (owner's own GitHub).

---

## 1. Ownership

The code, architecture, configuration and documentation live in one repository
under the owner's account. Nothing is generated inside another application, and no
part of the system is a module of one. `penguin/` holds the platform; the owner
replaces any layer without touching the others.

**Today:** single repo, MIT licence, no dependency on any other project of the
owner's. **Not done:** the desktop and mobile interfaces (Phase 7) do not exist yet.

## 2. Privacy

Conversations, messages and memory are rows in a SQLite file on the same machine
(`~/.penguin`). No message is sent anywhere unless a model server is configured
in the environment — and that server is the owner's, not a vendor's.

**Today:** every read and write goes through `ConversationRepository`; logs
redact secrets (`penguin/observability`). **Not done:** encryption at rest (see 6).

## 3. No external AI dependency

The core runs with **no model at all**: the default adapter is a deterministic
stub, so every path — chat, planning, verification — is provable on a machine with
no network. A model is optional, and is selected only by the owner's own
environment variables (`PENGUIN_MODEL`, `PENGUIN_MODEL_URL`, `PENGUIN_MODEL_NAME`),
which point at a local server such as Ollama or llama.cpp.

**Today:** `StubModelAdapter` default; the compatible adapter speaks the plain
OpenAI-compatible protocol, so it works with any local server and is not tied to a
vendor. **Not done:** the built-in local model runner (Phase 2 remainder).

## 4. Independent identity

PENGUIN AI has its own name, package, version (`penguin-ai 0.2.0`), CLI (`penguin`),
database schema, home directory, token, log format and API prefix
(`/api/v1`). It is not a plugin, extension or sub-module of anything.

## 5. Data control

Data is local by default. `GET /api/v1/privacy` reports exactly what is stored,
where, and which adapter is in use, and states that the only outbound connection
is the model server the owner configured — with the stub, none at all. Export
(`GET /api/v1/data/export`) hands the data back to the owner; where it goes
afterwards is their decision.

No telemetry. No analytics. No crash reporting.

## 6. Security

**Today:** bearer token required on every route except liveness, compared in
constant time (`hmac.compare_digest`), stored with mode `0600`, never logged;
secrets redacted in logs; server binds `127.0.0.1` by default; append-only audit
log (`penguin/security/audit.py`) covering chat turns, exports, deletions,
refusals and erasures, never storing message bodies; deletion and erase gated
behind explicit calls (`penguin/privacy/data.py`), the erase requiring the exact
phrase `ERASE ALL PENGUIN DATA`.

**Not done:** encryption at rest, rate limiting, backups/restore, per-device
sessions and token rotation. These are Phase 8 and are listed as gaps, not claimed.

## 7. No unauthorised actions

Nothing here deploys, publishes, pushes or shares by itself. The tool layer that
will act on the world is gated: destructive tools (`files.delete`,
`files.write`, `shell.run`) produce an `approval` step in the plan and the
orchestrator refuses to run a plan that needs the owner's approval. History
changes are done by the owner, by hand.

## 8. Extensibility

The plan already models tool steps by name and requires every tool to be
registered; an unregistered tool makes the plan invalid rather than being guessed.
Planned tools will be declared with a schema, a risk level and a permission scope,
so thousands can be added without widening what the core may do.

**Not done:** the tool engine itself (Phase 5).

## 9. Transparency — external dependencies

| Dependency | Why | Network |
|---|---|---|
| Python 3.11, FastAPI, uvicorn, pydantic, httpx | the local server and its HTTP client | none at runtime |
| pytest | tests only, never installed on a user's machine | none |
| SQLite (stdlib `sqlite3`) | storage | none |
| GitHub | hosting the source; the owner's account | only when the owner pushes |
| A model server (optional) | generation, when the owner configures one | **only** the address in `PENGUIN_MODEL_URL` |

The system is **not** fully independent while a model is needed for good
generation: without one it is a working platform with a deterministic stub
answer. That is said plainly here rather than hidden.

## 10. Owner's authority

Every decision — a model, a port, a schema change, a deletion, a push — is the
owner's. The program does not act outside the machine, does not publish, and does
not erase without the exact confirmation phrase. `README.md` and `SECURITY.md`
hold the same rules for anyone reading the code.
