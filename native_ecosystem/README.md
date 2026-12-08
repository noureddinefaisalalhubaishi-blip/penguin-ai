# PENGUIN NATIVE ECOSYSTEM

Four native tools that will one day run beside PENGUIN AI without borrowing any
of its machinery, or anyone else's. This directory is the **foundation only**:
the folders, the package skeletons, the tests folders and the documents that
define what each tool is allowed to do.

Nothing here runs yet. There is deliberately no implementation, no fake module
that returns canned answers, and no placeholder that pretends to work. What
exists is a shape, a set of boundaries, and the documents that make those
boundaries checkable.

## The four tools

| Tool | Responsibility | Status |
|---|---|---|
| `penguin_api` | Native API interfaces and services | skeleton |
| `penguin_server` | Native run and connection server | skeleton |
| `penguin_validator` | Native data validation | skeleton |
| `penguin_network` | Native HTTP communication layer | skeleton |

## The rules this structure is built on

1. **Python standard library only.** No FastAPI, no Uvicorn, no Pydantic, no
   HTTPX, no third-party package of any kind, in these four tools.
2. **Nothing copied and renamed.** Any code here is written for PENGUIN or it is
   not here.
3. **Independent folders.** Each tool carries its own `src/`, its own `tests/`,
   and its own `README.md`. One tool never imports another.
4. **Not wired to PENGUIN AI yet.** `integration/` holds the future seam, and
   only the future seam.
5. **No claims.** A document may describe a plan; it may not describe a feature
   as finished when it is not.

## Layout

```
native_ecosystem/
├── penguin_api/        src/penguin_api/  tests/  README.md
├── penguin_server/     src/penguin_server/  tests/  README.md
├── penguin_validator/  src/penguin_validator/  tests/  README.md
├── penguin_network/    src/penguin_network/  tests/  README.md
├── shared/             interfaces/  contracts/
├── integration/        README.md (the future seam, nothing else)
├── docs/               ARCHITECTURE.md  SECURITY.md  COMPATIBILITY.md
└── README.md
```

## Where to read next

- `docs/ARCHITECTURE.md` — how the four tools relate, and what they must not share.
- `docs/SECURITY.md` — the threat model of a system that must assume a hostile
  network and a curious local process.
- `docs/COMPATIBILITY.md` — what may change, what may not, and how a version is
  declared.

## What is not here, on purpose

- No `pyproject.toml` per tool yet: packaging is a decision for the round in
  which a tool gets its first real module.
- No CI: there is no runner in this repository, and adding one is not a decision
  this directory may make on its own.
- No implementation: the owner asked for the structure first, and the structure
  is what this is.
