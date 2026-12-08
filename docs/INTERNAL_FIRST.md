# Internal first

PENGUIN AI is built by us, inside this repository, and it must keep working when
the network, the app stores and every third party are gone. This file records the
rule (decision **D-010**), how it is applied, and how a new capability gets added
without quietly becoming somebody else's service.

## The rule

> Every basic function of PENGUIN AI is written, tested and documented inside this
> repository. An external tool or service is not called to do a job that could be
> built here, except with the owner's explicit approval.

Three things follow from it:

- **no mandatory external runtime.** Nothing in the shipped configuration needs a
  hosted API, a SaaS account, a subscription or a credit balance to answer a request;
- **libraries, not providers.** An open-source library is allowed when building the
  same thing here would be worse engineering; a provider that runs our functions on
  its own machines is not;
- **no borrowed ownership.** Code built on other people's components is not
  described as exclusively ours. `docs/THIRD_PARTY.md` is the record.

## The test before any dependency

Answer these in the pull request or the report. A "no" anywhere stops the
dependency and the function gets built here instead.

1. Can this be written with the standard library, and how much slower or weaker is
   that version?
2. Does it run on the owner's machine with no network, at the moment of use?
3. Is the licence reviewed, compatible with MIT, and recorded in
   `docs/THIRD_PARTY.md`?
4. Is it removable — does the system still start and answer if it is uninstalled?
5. Does it move the owner's data, or a request, to a machine we do not control?

A dependency that passes 1–4 and fails 5 needs the owner's explicit approval, every
time. `shell.run` and network tools stay disabled by default for the same reason
(D-007, `docs/SECURITY_ARCHITECTURE.md`).

## Adding a tool, in seven steps

The owner's list, mapped to this repository:

| Step | Where it happens |
|---|---|
| 1. Create its folder and place | `penguin/tools/builtin/<namespace>_<verb>.py`, one tool per file |
| 2. Design its structure and interface | `NAME`, `spec(documents_root)` in that module; contract from `docs/TOOL_SYSTEM_SPECIFICATION.md` |
| 3. Write the code here | `run(arguments)` in the same module — the declaration and the action live together |
| 4. Add real tests | `tests/test_builtin_tools.py` for the shape, plus a test file for the behaviour |
| 5. Run the tests and fix the failures | `python -m pytest`; the whole suite, not the new file alone |
| 6. Document how it works, its requirements and its limits | the module docstring, and a row in `docs/TOOL_SYSTEM_SPECIFICATION.md` |
| 7. Do not merge or enable it before it is safe and passing | `enabled=False` until the tests exist and pass; the engine refuses a tool with no handler |

Registering a tool grants nothing. Risk, scope, required arguments and approval are
declared in the module and enforced on every call by `penguin/tools/engine.py`:
a write, a delete or an external call needs an approval for *that exact call*,
consumed atomically and expiring.

## Where a new capability goes

| Kind of work | Folder | Rule |
|---|---|---|
| A tool the assistant can call | `penguin/tools/builtin/` | one module, one tool, one test |
| A capability that is not a tool (backup, export, indexing) | its own package, e.g. `penguin/backup/` | public functions, its own tests, not wired into the API without a decision |
| A model engine or runner | `penguin/runtime/` wrapper, `vendor/` for vendored third-party code | wrapper is ours, vendored code keeps its licence and its notice |
| Storage | `penguin/storage/` | `db.py` and `SCHEMA_VERSION` are frozen (D-003) |
| A document describing a decision | `docs/` | record the decision, not only the code |

## What is never done without the owner

- deleting or replacing an existing file or data;
- a destructive change or a database migration;
- publishing, or sending project data anywhere;
- adding a mandatory cloud service or API;
- enabling a tool that can act on the machine;
- describing third-party code as exclusively ours.

## Standing state of the repository

As of `0.3.0`: the runtime dependencies are four open-source Python libraries
(`docs/THIRD_PARTY.md`), every capability in the table above is written here, and
the one gap that remains is the model runner (B-005), whose path the owner chose —
vendored `llama.cpp` behind a wrapper of ours (D-011).
