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
argument summary (a path, a query length), never file contents, never message
text, never a token.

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

## 9. Status today

| Piece | State |
|---|---|
| `ToolSpec` / registry with risk, scope, approval | implemented (Phase 5 start) |
| plan gate, approval step, refusal | Phase 3 |
| audit of calls | log ready; calls audited when execution lands |
| files tool, search tool, shell tool | not implemented |
| tool packs and review flow | Phase 9 |
