# Tool system specification

A tool is the only way PENGUIN can act on anything outside its own database. This
document is the contract every tool must satisfy, written so that thousands can be
added without widening what the core is allowed to do.

## 1. The contract

Every tool declares, and nothing more than, this:

| Field | Meaning |
|---|---|
| `name` | stable id, `namespace.verb` (`files.read`, `search.web`) |
| `description` | one sentence the owner reads in the interface |
| `input_schema` | JSON-schema-like mapping of argument name to type and limits |
| `risk` | `read`, `write`, `destructive` or `external` |
| `scope` | what it may touch: a folder, a host, nothing |
| `requires_approval` | true when the effect cannot be undone |

A tool that does not declare all six is **not registered**, and a plan that names
an unregistered tool is **invalid**: the orchestrator refuses to run it rather
than guessing an alternative.

## 2. Risk classes and what they mean

- **read**: returns data already on the owner's machine, inside `scope`. No
  approval; every call is audited.
- **write**: creates or changes a file inside `scope`. Approval required before
  the first write of a task, and the exact path is shown.
- **destructive**: deletes or overwrites. Approval required for **every** call,
  never remembered, never batched.
- **external**: anything leaving the machine (network, message, upload). Off by
  default; approval required; the destination is shown before the call.

## 3. The plan gate

`penguin/planning` turns a request into steps. A step that names a tool is
`kind=tool`; if the tool is `write`, `destructive` or `external`, an `approval`
step is inserted immediately after it. `verify_plan` rejects a plan whose tool is
unregistered, and `Orchestrator` refuses to execute a plan that contains an
approval step. The refusal names the tool and the reason.

## 4. Scope enforcement

A tool is constructed with a scope; it cannot widen it at call time. The files
tool receives one root folder and refuses any resolved path outside it, the same
rule already enforced by the knowledge library, which refuses `/etc/hostname`. Path
checks compare resolved paths, not strings, so `..` and symlinks cannot escape.

## 5. Limits

Every call carries a timeout and a size cap declared by the tool, so one tool
cannot hang the platform or fill the disk:

- default timeout: 10 s for local reads, 30 s for external calls;
- default output cap: 200 KB per call, truncated with a stated marker;
- concurrency: one tool call at a time per task; no parallel writes.

## 6. Audit

Every call writes one entry to the append-only audit log: action `tool.call`,
subject `name`, outcome `ok`, `refused` or `error`, and a detail that names the
approval and the duration, never file contents, never message text, never a
token.

## 7. What a tool may never do

- read or write outside its declared scope;
- run a shell command unless the tool *is* the shell tool, which is destructive
  by default and disabled in the shipped configuration;
- send data to a network address the owner did not configure;
- install a package, start a service, or change a system setting;
- call another tool directly (composition is the task engine's job, so every step
  is visible and auditable).

## 8. Adding thousands of tools

A tool pack is a folder with a manifest declaring each tool's six fields. Packs are
**reviewed and enabled by the owner** (Phase 9); a pack that asks for more scope
than it declares is rejected. The core is untouched by an addition: registration is
data, and the permission system is the same for every pack as for the built-in
tools.

## 9. Status today (Phase 5, built and tested)

The engine is implemented in `penguin/tools/engine.py`, the approval store in
`penguin/tools/approvals.py`, and the queue in `penguin/tasks/queue.py`.

**What is enforced, in this order, on every call:**

1. the name is registered, and the tool is enabled;
2. the per-minute call quota is not spent (60 calls by default in the API);
3. the arguments match the declared schema and its required keys;
4. every `path` argument resolves inside the declared scope;
5. for a write, destructive or external tool, a granted approval exists for
   *this exact call*, and is consumed by it;
6. the handler runs under a timeout (10 s) and its output is capped (200 KB);
7. exactly one audit entry records the name, status, approval and duration.

**The approval workflow.** `POST /api/v1/tools/approvals` asks for a yes and
creates a `pending` record; nothing runs. The owner grants it with
`POST /api/v1/tools/approvals/{id}/approve`, or cancels it. The engine then
consumes it once, on `POST /api/v1/tools/call`, or from the orchestrator.

An approval is bound to a fingerprint: SHA-256 of the tool name, the declared
scope, and every argument (sorted, stringified). That is what makes the
following refusals true rather than hoped for:

- a different argument, a different path or a different tool does not match;
- a second call with the same approval is refused as already used;
- an approval expires (300 s by default) and is refused afterwards;
- a pending or cancelled approval is not an approval at all;
- an approval for another scope does not match;
- an approval cannot be smuggled in the arguments: unknown keys are refused.

There is no silent path: no function approves anything, and the engine has no
`approved=True` shortcut.

**The task queue.** A task is a goal plus the steps the planner produced, stored
in the database, so a restart does not lose it. States: `queued`, `running`,
`waiting_approval`, `done`, `failed`, `cancelled`. On startup `recover()` puts an
interrupted `running` task back to `queued` with its attempt counted, and turns a
task that used its last attempt into `failed` with the reason kept, so a crash
loop ends visibly. A task waiting on an approval keeps waiting — and the approval
it was waiting for has expired, so a restart grants nothing.

**Quotas.** Waiting tasks (50), steps per task (12), attempts per task (3), calls
per minute (60), handler timeout (10 s), output size (200 KB).

**Custody.** Tasks, their steps and approvals are part of the owner's data: they
appear in `/api/v1/privacy`, in `/api/v1/data/export`, and they are erased by
`/api/v1/data/erase` with the confirmation phrase. The audit log keeps the record
that an erase happened and holds no content.

**Remaining limitations, stated rather than hidden:**

- approval is granted by the API with the same bearer token; there is no separate
  owner-presence check (a passkey, a local prompt) behind the grant;
- the timeout stops the caller from waiting, but a Python thread cannot be killed:
  a handler that ignores the deadline keeps running in the background;
- the call quota is per process, not per task, and resets on restart;
- the queue has no worker of its own yet: tasks are claimed and finished by the
  caller, so nothing runs a task automatically;
- the `write` risk class still asks for approval on every call, not only the
  first write of a task as section 2 describes;
- `shell.run` is not registered at all; `search.web` is declared and disabled;
- no external tool exists yet, so the `external` risk class has no live sample;
- resource limits are counts and sizes, not memory or CPU accounting.
